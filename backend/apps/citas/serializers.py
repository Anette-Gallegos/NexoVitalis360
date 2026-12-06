from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import serializers

from apps.core.models import Persona

from . import constants as C
from .models import Cita, Especialidad, Especialista, HistorialCita, Horario
from .permissions import nombre_rol

def _nombre(persona) -> str:
    return f"{persona.nombres} {persona.apellidos}".strip()


# ───────────────────────── Especialidades / Especialistas (B3) ─────────────────────────
class EspecialidadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Especialidad
        fields = ["id_especialidad", "nombre", "area_clinica", "duracion_default_min"]
        read_only_fields = ["id_especialidad"]


class EspecialistaSerializer(serializers.ModelSerializer):
    id_especialista = serializers.UUIDField(read_only=True)
    nombre_completo = serializers.SerializerMethodField()
    id_especialidad = serializers.UUIDField(source="especialidad_id", read_only=True)
    especialidad_nombre = serializers.CharField(source="especialidad.nombre", read_only=True)
    area_clinica = serializers.CharField(source="especialidad.area_clinica", read_only=True)

    class Meta:
        model = Especialista
        fields = [
            "id_especialista",
            "nombre_completo",
            "id_especialidad",
            "especialidad_nombre",
            "area_clinica",
            "nro_colegiatura_cmp",
            "rne_subespecialidad",
            "tarifa_base_consulta",
            "porcentaje_honorario",
            "activo",
        ]

    def validate_nro_colegiatura_cmp(self, valor):
        # El UniqueValidator de DRF no ve registros con baja lógica, pero el UNIQUE de BD sí.
        qs = Especialista.all_objects.filter(nro_colegiatura_cmp=valor)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("El CMP ya está registrado.")
        return valor

    def get_nombre_completo(self, obj) -> str:
        return _nombre(obj.persona)

    def _puede_ver_honorarios(self, instance) -> bool:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        return (
            nombre_rol(user) in C.ROLES_ADMINISTRATIVOS
            or getattr(user, "persona_id", None) == instance.pk
        )

    def to_representation(self, instance):
        datos = super().to_representation(instance)
        if not self._puede_ver_honorarios(instance):
            datos.pop("porcentaje_honorario", None)  # dato interno de liquidación
        return datos


class PersonaEspecialistaSerializer(serializers.Serializer):
    tipo_documento = serializers.ChoiceField(choices=Persona.TipoDocumento.choices)
    nro_documento = serializers.CharField(max_length=12)
    nombres = serializers.CharField(max_length=150)
    apellidos = serializers.CharField(max_length=150)
    fecha_nacimiento = serializers.DateField(required=False, allow_null=True)
    sexo = serializers.CharField(max_length=1, required=False, allow_blank=True)
    telefono = serializers.CharField(max_length=30, required=False, allow_blank=True)
    email = serializers.CharField(max_length=254, required=False, allow_blank=True)
    direccion = serializers.CharField(required=False, allow_blank=True)


class EspecialistaCrearSerializer(serializers.Serializer):
    id_persona = serializers.UUIDField(required=False)
    persona = PersonaEspecialistaSerializer(required=False)
    id_especialidad = serializers.UUIDField()
    nro_colegiatura_cmp = serializers.CharField(
        max_length=20, required=False, allow_blank=True, allow_null=True, default=None
    )
    rne_subespecialidad = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    tarifa_base_consulta = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0")
    )
    porcentaje_honorario = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100")
    )
    activo = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if bool(attrs.get("id_persona")) == bool(attrs.get("persona")):
            raise serializers.ValidationError("Envíe exactamente uno: id_persona o persona.")
        cmp = (attrs.get("nro_colegiatura_cmp") or "").strip() or None
        attrs["nro_colegiatura_cmp"] = cmp
        if cmp and Especialista.all_objects.filter(nro_colegiatura_cmp=cmp).exists():
            raise serializers.ValidationError({"nro_colegiatura_cmp": "El CMP ya está registrado."})
        return attrs


class EspecialistaActualizarSerializer(serializers.ModelSerializer):
    id_especialidad = serializers.PrimaryKeyRelatedField(
        source="especialidad", queryset=Especialidad.objects.all(), required=False
    )

    class Meta:
        model = Especialista
        fields = [
            "id_especialidad",
            "nro_colegiatura_cmp",
            "rne_subespecialidad",
            "tarifa_base_consulta",
            "porcentaje_honorario",
            "activo",
        ]

    def validate_nro_colegiatura_cmp(self, valor):
        valor = (valor or "").strip() or None
        if valor is None:  # vaciar el CMP es válido
            return None
        # El UniqueValidator de DRF no ve registros con baja lógica, pero el UNIQUE de BD sí.
        qs = Especialista.all_objects.filter(nro_colegiatura_cmp=valor)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("El CMP ya está registrado.")
        return valor


# ───────────────────────── Horarios (B3) ─────────────────────────
class HorarioSerializer(serializers.ModelSerializer):
    id_especialista = serializers.UUIDField(source="especialista_id", read_only=True)
    especialista_nombre = serializers.SerializerMethodField()
    id_especialidad = serializers.UUIDField(source="especialista.especialidad_id", read_only=True)

    class Meta:
        model = Horario
        fields = [
            "id_horario",
            "id_especialista",
            "especialista_nombre",
            "id_especialidad",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "consultorio_ubicacion",
            "estado_slot",
        ]

    def get_especialista_nombre(self, obj) -> str:
        return _nombre(obj.especialista.persona)


class GenerarLoteSerializer(serializers.Serializer):
    id_especialista = serializers.UUIDField()
    fecha_inicio = serializers.DateField()
    fecha_fin = serializers.DateField()
    dias_semana = serializers.ListField(
        child=serializers.ChoiceField(choices=["LUN", "MAR", "MIE", "JUE", "VIE", "SAB", "DOM"]),
        allow_empty=False,
    )
    hora_inicio_jornada = serializers.TimeField()
    hora_fin_jornada = serializers.TimeField()
    duracion_bloque_min = serializers.IntegerField(min_value=10, max_value=240)
    consultorio_ubicacion = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["fecha_fin"] < attrs["fecha_inicio"]:
            raise serializers.ValidationError({"fecha_fin": "Debe ser posterior o igual a fecha_inicio."})
        if (attrs["fecha_fin"] - attrs["fecha_inicio"]).days > 366:
            raise serializers.ValidationError({"fecha_fin": "El rango máximo es de 366 días."})
        if attrs["hora_fin_jornada"] <= attrs["hora_inicio_jornada"]:
            raise serializers.ValidationError({"hora_fin_jornada": "Debe ser posterior a la hora de inicio."})
        return attrs


class BloquearHorarioSerializer(serializers.Serializer):
    bloquear = serializers.BooleanField(default=True)


# ───────────────────────── Citas (B4) ─────────────────────────
class HistorialCitaSerializer(serializers.ModelSerializer):
    usuario = serializers.SerializerMethodField()

    class Meta:
        model = HistorialCita
        fields = ["id_historial_cita", "estado_anterior", "estado_nuevo", "motivo_cambio", "usuario", "fecha_cambio"]

    def get_usuario(self, obj):
        return obj.usuario_modifico.username if obj.usuario_modifico_id else None


class CitaListaSerializer(serializers.ModelSerializer):
    id_paciente = serializers.UUIDField(source="paciente_id", read_only=True)
    paciente_nombre = serializers.SerializerMethodField()
    id_especialista = serializers.UUIDField(source="especialista_id", read_only=True)
    especialista_nombre = serializers.SerializerMethodField()
    especialidad = serializers.CharField(source="especialista.especialidad.nombre", read_only=True)
    id_horario = serializers.UUIDField(source="horario_id", read_only=True)
    fecha = serializers.DateField(source="horario.fecha", read_only=True)
    hora_inicio = serializers.TimeField(source="horario.hora_inicio", read_only=True)
    hora_fin = serializers.TimeField(source="horario.hora_fin", read_only=True)

    class Meta:
        model = Cita
        fields = [
            "id_cita",
            "codigo_cita",
            "id_paciente",
            "paciente_nombre",
            "id_especialista",
            "especialista_nombre",
            "especialidad",
            "id_horario",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "modalidad",
            "estado_cita",
            "alerta_roja_activa",
        ]

    def get_paciente_nombre(self, obj) -> str:
        return _nombre(obj.paciente.persona)

    def get_especialista_nombre(self, obj) -> str:
        return _nombre(obj.especialista.persona)


class CitaDetalleSerializer(CitaListaSerializer):
    enlace = serializers.SerializerMethodField()
    historial = HistorialCitaSerializer(many=True, read_only=True)
    consultorio_ubicacion = serializers.CharField(source="horario.consultorio_ubicacion", read_only=True)
    id_cita_origen = serializers.UUIDField(source="cita_origen_id", read_only=True)

    class Meta(CitaListaSerializer.Meta):
        fields = CitaListaSerializer.Meta.fields + [
            "consultorio_ubicacion",
            "direccion_domicilio",
            "motivo_consulta",
            "id_paquete_usado",
            "id_cita_origen",
            "elegible_liquidacion",
            "fecha_creacion",
            "enlace",
            "historial",
        ]

    def get_enlace(self, obj):
        try:
            e = obj.enlace
        except ObjectDoesNotExist:
            return None
        if e.eliminacion_logica:
            return None
        return {
            "proveedor": e.proveedor,
            "url_enlace_meet": e.url_enlace_meet,
            "codigo_sala": e.codigo_sala,
            "pin_acceso": e.pin_acceso,
            "pendiente_aprovisionamiento": not bool(e.url_enlace_meet),
        }


class ReservarCitaSerializer(serializers.Serializer):
    id_paciente = serializers.UUIDField()
    id_horario = serializers.UUIDField()
    modalidad = serializers.ChoiceField(choices=C.Modalidad.choices)
    direccion_domicilio = serializers.CharField(required=False, allow_blank=True, default="")
    id_paquete = serializers.UUIDField(required=False, allow_null=True, default=None)
    id_pago = serializers.UUIDField(required=False, allow_null=True, default=None)
    motivo_consulta = serializers.CharField(min_length=5)

    def validate(self, attrs):
        if attrs["modalidad"] == C.Modalidad.DOMICILIO and not attrs["direccion_domicilio"].strip():
            raise serializers.ValidationError({"direccion_domicilio": "Obligatoria para modalidad DOMICILIO."})
        return attrs


class PrecondicionesSerializer(serializers.Serializer):
    id_paciente = serializers.UUIDField()
    id_horario = serializers.UUIDField()
    modalidad = serializers.ChoiceField(choices=C.Modalidad.choices)
    direccion_domicilio = serializers.CharField(required=False, allow_blank=True, default="")
    id_paquete = serializers.UUIDField(required=False, allow_null=True, default=None)
    id_pago = serializers.UUIDField(required=False, allow_null=True, default=None)


class TransicionarEstadoSerializer(serializers.Serializer):
    estado_nuevo = serializers.ChoiceField(choices=C.EstadoCita.choices)
    motivo_cambio = serializers.CharField(required=False, allow_blank=True, default="")


class ReprogramarSerializer(serializers.Serializer):
    id_nuevo_horario = serializers.UUIDField()
    motivo_cambio = serializers.CharField(min_length=3)  # FLD_MOTIVO_CAMBIO_002
