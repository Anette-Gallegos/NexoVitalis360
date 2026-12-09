from decimal import Decimal

from rest_framework import serializers

from apps.citas.models import Cita, Especialidad, Especialista
from apps.filiacion.models import CampanaSalud, Paciente

from . import constants as C
from .models import ComprobantePago, ConvenioDescuento, LiquidacionHonorarios, PagoVoucher, PaqueteSesiones

CENT = Decimal("0.01")


# ───────── Paquetes ─────────
class PaqueteSerializer(serializers.ModelSerializer):
    paciente_nombre = serializers.SerializerMethodField()
    especialidad_nombre = serializers.CharField(source="especialidad.nombre", read_only=True)
    sesiones_usadas = serializers.SerializerMethodField()

    class Meta:
        model = PaqueteSesiones
        fields = [
            "id_paquete", "paciente", "paciente_nombre", "especialidad", "especialidad_nombre", "nombre_plan",
            "sesiones_totales", "sesiones_restantes", "sesiones_usadas", "precio_lista", "monto_pagado",
            "fecha_compra", "fecha_vencimiento", "estado",
        ]

    def get_paciente_nombre(self, obj):
        return str(obj.paciente.persona)

    def get_sesiones_usadas(self, obj):
        return obj.sesiones_totales - obj.sesiones_restantes


class PaqueteCrearSerializer(serializers.Serializer):
    paciente_id = serializers.PrimaryKeyRelatedField(queryset=Paciente.objects.all(), source="paciente")
    especialidad_id = serializers.PrimaryKeyRelatedField(queryset=Especialidad.objects.all(), source="especialidad")
    nombre_plan = serializers.CharField(max_length=150)
    sesiones_totales = serializers.IntegerField(min_value=1, max_value=200)
    precio_lista = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=CENT)
    fecha_vencimiento = serializers.DateField(required=False, allow_null=True)


# ───────── Convenios ─────────
class ConvenioSerializer(serializers.ModelSerializer):
    porcentaje_descuento = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=CENT, max_value=Decimal("100")
    )

    class Meta:
        model = ConvenioDescuento
        fields = ["id_convenio", "institucion_aliada", "porcentaje_descuento", "fecha_vigencia_hasta", "activo"]


# ───────── Pagos ─────────
class PagoSerializer(serializers.ModelSerializer):
    paciente_nombre = serializers.SerializerMethodField()
    tiene_voucher = serializers.SerializerMethodField()
    id_comprobante = serializers.SerializerMethodField()
    serie_correlativo = serializers.SerializerMethodField()
    estado_sunat = serializers.SerializerMethodField()

    class Meta:
        model = PagoVoucher
        fields = [
            "id_pago", "cita", "paquete", "convenio", "campana", "paciente_nombre", "medio_pago",
            "entidad_bancaria", "nro_operacion_bancaria", "fecha_operacion", "monto_base",
            "porcentaje_descuento", "monto_descuento", "monto_pagado", "tiene_voucher", "mime_type",
            "validado", "fecha_validacion", "fecha_pago", "id_comprobante", "serie_correlativo", "estado_sunat",
        ]

    def _comp(self, obj):
        return getattr(obj, "comprobante", None)

    def get_paciente_nombre(self, obj):
        pac = obj.cita.paciente if obj.cita_id else obj.paquete.paciente
        return str(pac.persona)

    def get_tiene_voucher(self, obj):
        return bool(obj.url_voucher_s3)

    def get_id_comprobante(self, obj):
        c = self._comp(obj)
        return str(c.pk) if c else None

    def get_serie_correlativo(self, obj):
        c = self._comp(obj)
        return c.serie_correlativo if c else None

    def get_estado_sunat(self, obj):
        c = self._comp(obj)
        return c.estado_sunat if c else None


class PagoCrearSerializer(serializers.Serializer):
    cita_id = serializers.PrimaryKeyRelatedField(
        queryset=Cita.objects.select_related("especialista__especialidad"), source="cita",
        required=False, allow_null=True,
    )
    paquete_id = serializers.PrimaryKeyRelatedField(
        queryset=PaqueteSesiones.objects.all(), source="paquete", required=False, allow_null=True
    )
    convenio_id = serializers.PrimaryKeyRelatedField(
        queryset=ConvenioDescuento.objects.all(), source="convenio", required=False, allow_null=True
    )
    campana_id = serializers.PrimaryKeyRelatedField(
        queryset=CampanaSalud.objects.all(), source="campana", required=False, allow_null=True
    )
    medio_pago = serializers.ChoiceField(choices=C.MedioPago.choices)
    monto_base = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=CENT, required=False, allow_null=True)
    entidad_bancaria = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    nro_operacion_bancaria = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    fecha_operacion = serializers.DateField(required=False, allow_null=True)
    voucher = serializers.FileField(required=False, allow_null=True)

    def validate(self, attrs):
        if bool(attrs.get("cita")) == bool(attrs.get("paquete")):
            raise serializers.ValidationError("Indique cita_id o paquete_id (solo uno).")
        if attrs.get("paquete") and attrs.get("monto_base") is not None:
            raise serializers.ValidationError({"monto_base": "El monto de un paquete lo define su precio de lista."})
        return attrs


class RechazarVoucherSerializer(serializers.Serializer):
    motivo = serializers.CharField(min_length=5, max_length=500)


# ───────── Comprobantes ─────────
class EmitirComprobanteSerializer(serializers.Serializer):
    tipo_comprobante = serializers.ChoiceField(choices=C.TipoComprobante.choices)
    doc_receptor = serializers.CharField(max_length=11, required=False, allow_blank=True, default="")
    nombre_razon_social = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    simular_fallo = serializers.BooleanField(required=False, default=False)


class ComprobanteSerializer(serializers.ModelSerializer):
    id_pago = serializers.UUIDField(source="pago_id", read_only=True)
    medio_pago = serializers.CharField(source="pago.medio_pago", read_only=True)

    class Meta:
        model = ComprobantePago
        fields = [
            "id_comprobante", "id_pago", "medio_pago", "tipo_comprobante", "serie_correlativo", "doc_receptor",
            "nombre_razon_social", "monto_subtotal", "monto_igv", "monto_total", "estado_sunat",
            "intentos_sunat", "ultimo_error", "fecha_emision",
        ]


# ───────── Honorarios ─────────
class LiquidacionSerializer(serializers.ModelSerializer):
    especialista_nombre = serializers.SerializerMethodField()
    especialidad = serializers.CharField(source="especialista.especialidad.nombre", read_only=True)

    class Meta:
        model = LiquidacionHonorarios
        fields = [
            "id_liquidacion", "especialista", "especialista_nombre", "especialidad", "periodo_mes_anio",
            "total_citas_atendidas", "monto_bruto", "retencion_impuesto", "monto_neto", "retencion_exonerada",
            "estado_pago", "fecha_generacion", "fecha_aprobacion", "fecha_pago",
        ]

    def get_especialista_nombre(self, obj):
        return str(obj.especialista.persona)


class LiquidacionDetalleSerializer(LiquidacionSerializer):
    class Meta(LiquidacionSerializer.Meta):
        fields = LiquidacionSerializer.Meta.fields + ["detalle"]


class CalcularPeriodoSerializer(serializers.Serializer):
    especialista_id = serializers.PrimaryKeyRelatedField(
        queryset=Especialista.objects.select_related("especialidad", "persona"), source="especialista"
    )
    periodo = serializers.RegexField(r"^\d{4}-(0[1-9]|1[0-2])$", error_messages={"invalid": "Formato YYYY-MM."})
    suspension_4ta = serializers.BooleanField(required=False, default=False)
