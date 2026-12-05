from decimal import Decimal

from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework import serializers

from apps.core.models import AuditoriaLog, Persona

from . import constants as C
from .models import Apoderado, CampanaSalud, Consentimiento, Paciente, Pretriaje
from .rules import es_menor_de_edad

DNI_REGEX = r"^\d{8}$"
DNI_ERROR = {"invalid": "El DNI debe tener exactamente 8 dígitos."}


# ───────────────────────── Apoderados ─────────────────────────
class ApoderadoSerializer(serializers.ModelSerializer):
    id_apoderado = serializers.UUIDField(source="persona_id", read_only=True)
    tipo_documento = serializers.CharField(source="persona.tipo_documento", read_only=True)
    nro_documento = serializers.CharField(source="persona.nro_documento", read_only=True)
    nombres = serializers.CharField(source="persona.nombres", read_only=True)
    apellidos = serializers.CharField(source="persona.apellidos", read_only=True)
    telefono = serializers.CharField(source="persona.telefono", read_only=True)
    correo = serializers.CharField(source="persona.email", read_only=True)
    fecha_nacimiento = serializers.DateField(source="persona.fecha_nacimiento", read_only=True)

    class Meta:
        model = Apoderado
        fields = (
            "id_apoderado",
            "tipo_documento",
            "nro_documento",
            "nombres",
            "apellidos",
            "fecha_nacimiento",
            "telefono",
            "correo",
            "vinculo_parentesco",
            "ocupacion",
            "contacto_emergencia",
            "estado",
        )
        read_only_fields = fields


class ApoderadoWriteSerializer(serializers.Serializer):
    tipo_documento = serializers.ChoiceField(choices=Persona.TipoDocumento.choices, required=False)
    nro_documento = serializers.CharField(max_length=12)
    nombres = serializers.CharField(max_length=150)
    apellidos = serializers.CharField(max_length=150)
    fecha_nacimiento = serializers.DateField(required=False)
    telefono = serializers.CharField(max_length=30, required=False, allow_blank=True)
    correo = serializers.EmailField(required=False, allow_blank=True)
    direccion = serializers.CharField(required=False, allow_blank=True)
    vinculo_parentesco = serializers.ChoiceField(choices=Apoderado.Vinculo.choices)
    ocupacion = serializers.CharField(max_length=150, required=False, allow_blank=True)
    contacto_emergencia = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate(self, attrs):
        tipo = attrs.get("tipo_documento", Persona.TipoDocumento.DNI)
        nro = attrs.get("nro_documento")
        if nro is not None and tipo == Persona.TipoDocumento.DNI and not (nro.isdigit() and len(nro) == 8):
            raise serializers.ValidationError({"nro_documento": DNI_ERROR["invalid"]})
        return attrs

    def validate_fecha_nacimiento(self, valor):
        if valor > timezone.localdate():
            raise serializers.ValidationError("La fecha de nacimiento no puede ser futura.")
        if es_menor_de_edad(valor):
            raise serializers.ValidationError("El apoderado debe ser mayor de edad.")
        return valor


# ───────────────────────── Pacientes ─────────────────────────
class PacienteSerializer(serializers.ModelSerializer):
    id_paciente = serializers.UUIDField(source="persona_id", read_only=True)
    nombres = serializers.CharField(source="persona.nombres", read_only=True)
    apellidos = serializers.CharField(source="persona.apellidos", read_only=True)
    nro_documento = serializers.CharField(source="persona.nro_documento", read_only=True)
    genero = serializers.SerializerMethodField()
    fecha_nacimiento = serializers.DateField(source="persona.fecha_nacimiento", read_only=True)
    edad_anios = serializers.IntegerField(read_only=True)
    edad_meses = serializers.IntegerField(read_only=True)
    edad_calculada = serializers.CharField(read_only=True)
    telefono_principal = serializers.CharField(source="persona.telefono", read_only=True)
    correo = serializers.CharField(source="persona.email", read_only=True)
    direccion = serializers.CharField(source="persona.direccion", read_only=True)
    apoderado = ApoderadoSerializer(read_only=True)
    alerta_roja = serializers.SerializerMethodField()

    class Meta:
        model = Paciente
        fields = (
            "id_paciente",
            "codigo_paciente",
            "nombres",
            "apellidos",
            "nro_documento",
            "genero",
            "fecha_nacimiento",
            "edad_anios",
            "edad_meses",
            "edad_calculada",
            "telefono_principal",
            "telefono_secundario",
            "correo",
            "direccion",
            "es_tea",
            "es_tdah",
            "caso_psicologico_complejo",
            "estado_operativo",
            "comorbilidades",
            "tipo_sangre",
            "alergias_cronicas",
            "antecedentes_perinatales",
            "colegio_grado",
            "apoderado",
            "alerta_roja",
        )
        read_only_fields = fields

    def get_genero(self, obj):
        return C.SEXO_A_GENERO.get(obj.persona.sexo, "")

    def get_alerta_roja(self, obj):
        valor = getattr(obj, "alerta_roja_vigente", None)
        if valor is None:
            valor = (
                Pretriaje.objects.filter(paciente=obj)
                .order_by("-fecha_registro")
                .values_list("alerta_roja", flat=True)
                .first()
            )
        return bool(valor)


class PacienteWriteSerializer(serializers.Serializer):
    nombres = serializers.CharField(max_length=150)
    apellidos = serializers.CharField(max_length=150)
    nro_documento = serializers.RegexField(DNI_REGEX, max_length=8, error_messages=DNI_ERROR)
    genero = serializers.ChoiceField(choices=list(C.GENERO_A_SEXO), required=False, allow_blank=True)
    fecha_nacimiento = serializers.DateField()
    telefono_principal = serializers.CharField(max_length=30)
    telefono_secundario = serializers.CharField(max_length=30, required=False, allow_blank=True)
    correo = serializers.EmailField(required=False, allow_blank=True)
    direccion = serializers.CharField(required=False, allow_blank=True)
    es_tea = serializers.BooleanField(required=False)
    es_tdah = serializers.BooleanField(required=False)
    caso_psicologico_complejo = serializers.BooleanField(required=False)
    estado_operativo = serializers.ChoiceField(choices=Paciente.EstadoOperativo.choices, required=False)
    comorbilidades = serializers.CharField(required=False, allow_blank=True)
    tipo_sangre = serializers.CharField(max_length=5, required=False, allow_blank=True)
    alergias_cronicas = serializers.CharField(required=False, allow_blank=True)
    antecedentes_perinatales = serializers.CharField(required=False, allow_blank=True)
    colegio_grado = serializers.CharField(max_length=150, required=False, allow_blank=True)
    apoderado_id = serializers.UUIDField(required=False)

    def validate_fecha_nacimiento(self, valor):
        if valor > timezone.localdate():
            raise serializers.ValidationError("La fecha de nacimiento no puede ser futura.")
        if not es_menor_de_edad(valor):
            raise serializers.ValidationError("El paciente debe ser menor de 18 años.")
        return valor


# ───────────────────────── Pre-triaje ─────────────────────────
class PretriajeSerializer(serializers.ModelSerializer):
    id_paciente = serializers.UUIDField(source="paciente_id", read_only=True)
    id_apoderado = serializers.UUIDField(source="apoderado_id", read_only=True)
    condiciones_criticas = serializers.SerializerMethodField()
    usuario_responsable = serializers.CharField(source="registrado_por.username", read_only=True, default=None)

    class Meta:
        model = Pretriaje
        fields = (
            "id_pretriaje",
            "id_paciente",
            "id_apoderado",
            "peso_kg",
            "talla_cm",
            "imc",
            "temperatura_c",
            "presion_arterial",
            "frecuencia_cardiaca",
            "saturacion_o2",
            "clasificacion_urgencia",
            "alerta_roja",
            "condiciones_riesgo",
            "condiciones_criticas",
            "antecedentes",
            "observaciones",
            "fecha_registro",
            "usuario_responsable",
        )
        read_only_fields = fields

    def get_condiciones_criticas(self, obj):
        return [c for c in obj.condiciones_riesgo if c in C.CONDICIONES_CRITICAS]


class PretriajeAuditadoSerializer(PretriajeSerializer):
    """MDL_TRIAJE_002: solo lectura + bloque de auditoría."""

    auditoria = serializers.SerializerMethodField()

    class Meta(PretriajeSerializer.Meta):
        fields = PretriajeSerializer.Meta.fields + ("auditoria",)
        read_only_fields = fields

    def get_auditoria(self, obj):
        logs = list(
            AuditoriaLog.objects.filter(id_registro_afectado=obj.pk)
            .select_related("usuario_responsable")
            .order_by("timestamp_utc")
        )
        responsable = None
        if logs and logs[0].usuario_responsable_id:
            responsable = logs[0].usuario_responsable.username
        elif obj.registrado_por_id:
            responsable = obj.registrado_por.username
        return {
            "id_pretriaje": str(obj.pk),
            "usuario_responsable": responsable,
            "fecha_registro": obj.fecha_registro,
            "historial": [
                {
                    "operacion": log.operacion,
                    "usuario": log.usuario_responsable.username if log.usuario_responsable_id else None,
                    "timestamp_utc": log.timestamp_utc,
                }
                for log in logs
            ],
        }


class PretriajeWriteSerializer(serializers.Serializer):
    temperatura_c = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=Decimal("30"), max_value=Decimal("45"),
        required=False, allow_null=True,
    )
    presion_arterial = serializers.RegexField(
        r"^\d{2,3}/\d{2,3}$", max_length=15, required=False, allow_blank=True,
        error_messages={"invalid": 'Formato requerido: "SYS/DIA" (p. ej. 110/70).'},
    )
    frecuencia_cardiaca = serializers.IntegerField(min_value=20, max_value=300, required=False, allow_null=True)
    saturacion_o2 = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)
    peso_kg = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0.5"), max_value=Decimal("200"),
        required=False, allow_null=True,
    )
    talla_cm = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("20"), max_value=Decimal("220"),
        required=False, allow_null=True,
    )
    # Criterio manual del clínico (FLD_RISK_LEVEL_001): solo puede ELEVAR la clasificación.
    nivel_riesgo = serializers.ChoiceField(choices=Pretriaje.Clasificacion.choices, required=False)
    condiciones_riesgo = serializers.ListField(
        child=serializers.CharField(max_length=60), required=False
    )
    antecedentes = serializers.CharField(required=False, allow_blank=True)
    observaciones = serializers.CharField(required=False, allow_blank=True)


# ───────────────────────── Consentimientos ─────────────────────────
class ConsentimientoSerializer(serializers.ModelSerializer):
    id_paciente = serializers.UUIDField(source="paciente_id", read_only=True)
    id_apoderado = serializers.UUIDField(source="apoderado_id", read_only=True)
    version = serializers.CharField(read_only=True)
    url_documento = serializers.SerializerMethodField()
    usuario_responsable = serializers.CharField(source="registrado_por.username", read_only=True, default=None)

    class Meta:
        model = Consentimiento
        fields = (
            "id_consentimiento",
            "id_paciente",
            "id_apoderado",
            "tipo_consentimiento",
            "version",
            "numero_version",
            "firmado",
            "fecha_firma",
            "vigente",
            "hash_integridad",
            "mime_type",
            "tamano_bytes",
            "url_documento",
            "usuario_responsable",
        )
        read_only_fields = fields

    def get_url_documento(self, obj):
        if not obj.url_documento_s3:
            return None
        try:
            return default_storage.url(obj.url_documento_s3)
        except Exception:
            return None


class ConsentimientoSubirSerializer(serializers.Serializer):
    archivo = serializers.FileField()
    tipo_consentimiento = serializers.ChoiceField(
        choices=Consentimiento.Tipo.choices, default=Consentimiento.Tipo.GENERAL
    )


# ───────────────────────── Campañas ─────────────────────────
class CampanaSerializer(serializers.ModelSerializer):
    class Meta:
        model = CampanaSalud
        fields = (
            "id_campana",
            "nombre",
            "descripcion",
            "especialidad_objetivo",
            "fecha_inicio",
            "fecha_fin",
            "descuento_porcentaje",
            "cupos_totales",
            "activo",
        )
        read_only_fields = ("id_campana",)

    def validate_descuento_porcentaje(self, valor):
        if not (Decimal("0") <= valor <= Decimal("100")):
            raise serializers.ValidationError("El descuento debe estar entre 0 y 100.")
        return valor

    def validate(self, attrs):
        inicio = attrs.get("fecha_inicio", getattr(self.instance, "fecha_inicio", None))
        fin = attrs.get("fecha_fin", getattr(self.instance, "fecha_fin", None))
        if inicio and fin and fin < inicio:
            raise serializers.ValidationError({"fecha_fin": "No puede ser anterior a la fecha de inicio."})
        return attrs
