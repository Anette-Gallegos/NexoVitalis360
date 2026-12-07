from rest_framework import serializers

from . import constants as C
from .exceptions import invalido
from .models import (
    DerivacionClinica,
    DiagnosticoCIE10,
    DocumentoComplementario,
    EvolucionSesion,
    RecetaMedica,
)
from .permissions import COMPLETO, DENEGADO, METADATA, RESUMEN, modo_evolucion

CAMPOS_NARRATIVOS = (
    "anamnesis", "examen_fisico_mental", "plan_terapeutico", "datos_estructurados", "notas_libres",
)


def _nombre(persona) -> str:
    return f"{persona.nombres} {persona.apellidos}"


# ═════════════════════════ Lectura ═════════════════════════
class DiagnosticoSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiagnosticoCIE10
        fields = ["id_diagnostico", "codigo_cie10", "descripcion_cie10", "tipo_diagnostico", "sistema_codificacion"]


class EvolucionSerializer(serializers.ModelSerializer):
    """Aplica el aislamiento clínico: el contenido narrativo depende del modo del actor."""

    id_historia = serializers.UUIDField(source="historia_id", read_only=True)
    id_paciente = serializers.UUIDField(source="historia.paciente_id", read_only=True)
    id_cita = serializers.UUIDField(source="cita_id", read_only=True)
    codigo_cita = serializers.CharField(source="cita.codigo_cita", read_only=True)
    fecha_atencion = serializers.DateField(source="cita.horario.fecha", read_only=True)
    id_especialista = serializers.UUIDField(source="especialista_id", read_only=True)
    id_evolucion_origen = serializers.UUIDField(source="evolucion_origen_id", read_only=True)
    especialista = serializers.SerializerMethodField()
    especialidad = serializers.SerializerMethodField()
    estado = serializers.SerializerMethodField()
    editable = serializers.BooleanField(read_only=True)
    ventana_edicion_vence = serializers.DateTimeField(read_only=True)
    diagnosticos = serializers.SerializerMethodField()

    class Meta:
        model = EvolucionSesion
        fields = [
            "id_evolucion", "id_historia", "id_paciente", "id_cita", "codigo_cita", "fecha_atencion",
            "id_especialista", "especialista", "especialidad", "id_evolucion_origen",
            "nro_sesion_consecutivo", "estado", "firmado_cerrado", "fecha_cierre", "fecha_registro",
            "editable", "ventana_edicion_vence",
            *CAMPOS_NARRATIVOS, "diagnosticos",
        ]

    def get_especialista(self, obj):
        return _nombre(obj.especialista.persona)

    def get_especialidad(self, obj):
        e = obj.especialidad
        return {"id_especialidad": e.pk, "nombre": e.nombre, "area_clinica": e.area_clinica}

    def get_estado(self, obj):
        return "CERRADA" if obj.firmado_cerrado else "BORRADOR"

    def get_diagnosticos(self, obj):
        return DiagnosticoSerializer(obj.diagnosticos.all(), many=True).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        actor = self.context.get("actor")
        modo = modo_evolucion(actor, instance) if actor else METADATA
        data["contenido"] = modo
        if modo in (RESUMEN, METADATA):
            for campo in CAMPOS_NARRATIVOS:
                data.pop(campo, None)
        if modo == METADATA:
            data.pop("diagnosticos", None)
        return data


class RecetaSerializer(serializers.ModelSerializer):
    id_evolucion = serializers.UUIDField(source="evolucion_id", read_only=True)
    id_paciente = serializers.UUIDField(source="paciente_id", read_only=True)
    anulada = serializers.BooleanField(read_only=True)

    class Meta:
        model = RecetaMedica
        fields = [
            "id_receta", "id_evolucion", "id_paciente", "fecha_emision", "anulada", "firma_digital_hash",
            "medicamentos_posologia", "indicaciones_generales", "motivo_anulacion",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        actor = self.context.get("actor")
        modo = modo_evolucion(actor, instance.evolucion) if actor else METADATA
        data["contenido"] = modo
        if modo != COMPLETO:
            for campo in ("medicamentos_posologia", "indicaciones_generales", "motivo_anulacion"):
                data.pop(campo, None)
        return data


class DocumentoSerializer(serializers.ModelSerializer):
    id_historia = serializers.UUIDField(source="historia_id", read_only=True)
    id_evolucion = serializers.UUIDField(source="evolucion_id", read_only=True)

    class Meta:
        model = DocumentoComplementario
        fields = [
            "id_documento", "id_historia", "id_evolucion", "tipo_documento", "titulo", "mime_type",
            "tamano_bytes", "hash_integridad", "fecha_subida",
        ]


class DerivacionSerializer(serializers.ModelSerializer):
    id_evolucion = serializers.UUIDField(source="evolucion_id", read_only=True)
    id_paciente = serializers.UUIDField(source="paciente_id", read_only=True)
    id_cita_atencion = serializers.UUIDField(source="cita_atencion_id", read_only=True)
    paciente = serializers.SerializerMethodField()
    especialista_origen = serializers.SerializerMethodField()
    especialidad_destino = serializers.SerializerMethodField()

    class Meta:
        model = DerivacionClinica
        fields = [
            "id_derivacion", "id_evolucion", "id_paciente", "paciente", "especialista_origen",
            "especialidad_destino", "motivo_derivacion", "urgencia", "estado_validacion",
            "fecha_derivacion", "id_cita_atencion", "motivo_rechazo", "fecha_resolucion",
        ]

    def get_paciente(self, obj):
        return _nombre(obj.paciente.persona)

    def get_especialista_origen(self, obj):
        return _nombre(obj.especialista_origen.persona)

    def get_especialidad_destino(self, obj):
        e = obj.especialidad_destino
        return {"id_especialidad": e.pk, "nombre": e.nombre, "area_clinica": e.area_clinica}

    def to_representation(self, instance):
        data = super().to_representation(instance)
        actor = self.context.get("actor")
        # Secretaria: solo metadatos para agendar; el motivo es contenido clínico.
        if actor is None or actor.es_secretaria:
            data.pop("motivo_derivacion", None)
            data.pop("motivo_rechazo", None)
        return data


# ═════════════════════════ Escritura ═════════════════════════
class _SoloCamposConocidos(serializers.Serializer):
    """Rechaza claves no declaradas (evita PATCH con firmado_cerrado, fecha_registro, etc.)."""

    def validate(self, attrs):
        desconocidos = set(getattr(self, "initial_data", {}).keys()) - set(self.fields.keys())
        if desconocidos:
            raise invalido(
                "CAMPO_NO_EDITABLE", "Se enviaron campos que no pueden modificarse.", {"campos": sorted(desconocidos)}
            )
        return attrs


class EvolucionCrearSerializer(_SoloCamposConocidos):
    id_cita = serializers.UUIDField()
    anamnesis = serializers.CharField(allow_blank=True, required=False, default="")
    examen_fisico_mental = serializers.CharField(allow_blank=True, required=False, default="")
    plan_terapeutico = serializers.CharField(allow_blank=True, required=False, default="")
    datos_estructurados = serializers.DictField(required=False, default=dict)
    notas_libres = serializers.CharField(allow_blank=True, required=False, default="")
    id_evolucion_origen = serializers.UUIDField(required=False, allow_null=True, default=None)


class EvolucionEditarSerializer(_SoloCamposConocidos):
    anamnesis = serializers.CharField(allow_blank=True, required=False)
    examen_fisico_mental = serializers.CharField(allow_blank=True, required=False)
    plan_terapeutico = serializers.CharField(allow_blank=True, required=False)
    datos_estructurados = serializers.DictField(required=False)
    notas_libres = serializers.CharField(allow_blank=True, required=False)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if not attrs:
            raise invalido("SIN_CAMBIOS", "No se envió ningún campo para actualizar.")
        return attrs


class ResumenBasalSerializer(_SoloCamposConocidos):
    resumen_basal = serializers.CharField(allow_blank=True, max_length=10000)


class DiagnosticoCrearSerializer(_SoloCamposConocidos):
    codigo_cie10 = serializers.CharField(max_length=10)
    descripcion_cie10 = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    tipo_diagnostico = serializers.ChoiceField(choices=C.TipoDiagnostico.choices)
    sistema_codificacion = serializers.ChoiceField(
        choices=C.SistemaCodificacion.choices, required=False, default=C.SistemaCodificacion.CIE10
    )


class MedicamentoSerializer(serializers.Serializer):
    nombre_generico = serializers.CharField(max_length=150)
    concentracion = serializers.CharField(max_length=50)
    forma_farmaceutica = serializers.CharField(max_length=80)
    dosis = serializers.CharField(max_length=100)
    frecuencia = serializers.CharField(max_length=100)
    duracion_dias = serializers.IntegerField(min_value=1, max_value=365)
    via_administracion = serializers.CharField(max_length=50)


class RecetaCrearSerializer(_SoloCamposConocidos):
    medicamentos_posologia = MedicamentoSerializer(many=True, required=False, allow_empty=True, default=list)
    indicaciones_generales = serializers.CharField(min_length=5)

    def validate_medicamentos_posologia(self, valor):
        return [dict(m) for m in valor]


class RecetaAnularSerializer(_SoloCamposConocidos):
    motivo = serializers.CharField(min_length=10, max_length=500)


class DocumentoCrearSerializer(serializers.Serializer):
    tipo_documento = serializers.ChoiceField(choices=C.TipoDocumento.choices)
    titulo = serializers.CharField(max_length=200)
    archivo = serializers.FileField()
    id_evolucion = serializers.UUIDField(required=False, allow_null=True, default=None)


class DerivacionCrearSerializer(_SoloCamposConocidos):
    id_evolucion = serializers.UUIDField()
    id_especialidad_destino = serializers.UUIDField()
    urgencia = serializers.ChoiceField(choices=C.Urgencia.choices, default=C.Urgencia.RUTINA)
    motivo_derivacion = serializers.CharField(min_length=10)


class DerivacionEstadoSerializer(_SoloCamposConocidos):
    estado_validacion = serializers.ChoiceField(choices=C.EstadoDerivacion.choices)
    motivo = serializers.CharField(allow_blank=True, required=False, default="")
    id_cita = serializers.UUIDField(required=False, allow_null=True, default=None)
