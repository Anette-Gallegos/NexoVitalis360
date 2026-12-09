import uuid

from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.citas.constants import TZ_LIMA
from apps.core.models import AuditableModel, Usuario
from apps.filiacion.models import CampanaSalud, Paciente

from . import constants as C
from .exceptions import LiquidacionInmutableError


def hoy_lima():
    return timezone.now().astimezone(TZ_LIMA).date()


# ───────────────────────── TB_PAQUETES_SESIONES ─────────────────────────
class PaqueteSesiones(AuditableModel):
    id_paquete = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="paquetes"
    )
    especialidad = models.ForeignKey(
        "citas.Especialidad", on_delete=models.PROTECT, db_column="id_especialidad", related_name="paquetes"
    )
    nombre_plan = models.CharField(max_length=150)
    sesiones_totales = models.PositiveIntegerField()
    sesiones_restantes = models.PositiveIntegerField()
    precio_lista = models.DecimalField(max_digits=10, decimal_places=2, default=0)  # extra: monto a cobrar
    monto_pagado = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    fecha_compra = models.DateField(default=hoy_lima)
    fecha_vencimiento = models.DateField()
    estado = models.CharField(
        max_length=15, choices=C.EstadoPaquete.choices, default=C.EstadoPaquete.PENDIENTE_PAGO
    )

    CAMPOS_ESTADO = ("estado",)

    class Meta:
        db_table = "TB_PAQUETES_SESIONES"
        constraints = [
            models.CheckConstraint(
                check=Q(sesiones_restantes__lte=F("sesiones_totales")), name="ck_paquete_saldo_valido"
            ),
        ]
        indexes = [
            models.Index(fields=["paciente", "especialidad", "estado"], name="idx_paq_pac_esp_estado"),
            models.Index(fields=["estado", "fecha_vencimiento"], name="idx_paq_estado_venc"),
        ]

    def __str__(self):
        return f"{self.nombre_plan} ({self.sesiones_restantes}/{self.sesiones_totales})"


# ───────────────────────── TB_CONVENIOS_DESCUENTO ─────────────────────────
class ConvenioDescuento(AuditableModel):
    id_convenio = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institucion_aliada = models.CharField(max_length=200)
    porcentaje_descuento = models.DecimalField(max_digits=5, decimal_places=2)
    fecha_vigencia_hasta = models.DateField()
    activo = models.BooleanField(default=True)

    CAMPOS_ESTADO = ("activo",)

    class Meta:
        db_table = "TB_CONVENIOS_DESCUENTO"

    def __str__(self):
        return f"{self.institucion_aliada} ({self.porcentaje_descuento}%)"


# ───────────────────────── TB_PAGOS_VOUCHER ─────────────────────────
class PagoVoucher(AuditableModel):
    id_pago = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cita = models.ForeignKey(
        "citas.Cita", null=True, blank=True, on_delete=models.PROTECT, db_column="id_cita", related_name="pagos"
    )
    paquete = models.ForeignKey(
        PaqueteSesiones, null=True, blank=True, on_delete=models.PROTECT, db_column="id_paquete",
        related_name="pagos",
    )
    convenio = models.ForeignKey(
        ConvenioDescuento, null=True, blank=True, on_delete=models.PROTECT, db_column="id_convenio",
        related_name="pagos",
    )
    campana = models.ForeignKey(
        CampanaSalud, null=True, blank=True, on_delete=models.PROTECT, db_column="id_campana",
        related_name="pagos",
    )
    medio_pago = models.CharField(max_length=15, choices=C.MedioPago.choices)
    entidad_bancaria = models.CharField(max_length=50, blank=True, default="")
    nro_operacion_bancaria = models.CharField(max_length=50, blank=True, default="")
    fecha_operacion = models.DateField(default=hoy_lima)
    monto_base = models.DecimalField(max_digits=10, decimal_places=2)
    porcentaje_descuento = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    monto_descuento = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    monto_pagado = models.DecimalField(max_digits=10, decimal_places=2)
    url_voucher_s3 = models.TextField(blank=True, default="")
    mime_type = models.CharField(max_length=50, blank=True, default="")
    validado = models.BooleanField(default=False)
    validado_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_validacion",
        related_name="+",
    )
    fecha_validacion = models.DateTimeField(null=True, blank=True)
    motivo_rechazo = models.TextField(blank=True, default="")
    registrado_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_registro",
        related_name="+",
    )
    fecha_pago = models.DateTimeField(default=timezone.now, editable=False)

    CAMPOS_ESTADO = ("validado",)

    class Meta:
        db_table = "TB_PAGOS_VOUCHER"
        constraints = [
            models.CheckConstraint(
                check=Q(cita__isnull=False) | Q(paquete__isnull=False), name="ck_pago_cita_o_paquete"
            ),
            models.UniqueConstraint(
                fields=["entidad_bancaria", "nro_operacion_bancaria", "fecha_operacion"],
                condition=Q(eliminacion_logica=False) & ~Q(nro_operacion_bancaria=""),
                name="uq_pago_operacion_entidad_dia",
            ),
        ]
        indexes = [models.Index(fields=["validado", "-fecha_pago"], name="idx_pago_val_fecha")]

    def __str__(self):
        return f"Pago {self.id_pago} {self.medio_pago} S/ {self.monto_pagado}"


# ───────────────────────── TB_SECUENCIAS_COMPROBANTE (apoyo) ─────────────────────────
class SecuenciaComprobante(AuditableModel):
    """Fila de secuencia por serie; se bloquea con SELECT ... FOR UPDATE. Tabla de apoyo (fuera de las 27)."""

    id_secuencia = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    serie = models.CharField(max_length=4, unique=True)
    ultimo_numero = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "TB_SECUENCIAS_COMPROBANTE"


# ───────────────────────── TB_COMPROBANTES_PAGO ─────────────────────────
class ComprobantePago(AuditableModel):
    id_comprobante = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pago = models.OneToOneField(
        PagoVoucher, on_delete=models.PROTECT, db_column="id_pago", related_name="comprobante"
    )
    tipo_comprobante = models.CharField(max_length=10, choices=C.TipoComprobante.choices)
    serie_correlativo = models.CharField(max_length=15, unique=True)
    doc_receptor = models.CharField(max_length=11)
    nombre_razon_social = models.CharField(max_length=255)
    monto_subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    monto_igv = models.DecimalField(max_digits=10, decimal_places=2)
    monto_total = models.DecimalField(max_digits=10, decimal_places=2)
    estado_sunat = models.CharField(
        max_length=10, choices=C.EstadoSunat.choices, default=C.EstadoSunat.PENDIENTE
    )
    xml_ubl_s3 = models.TextField(blank=True, default="")
    cdr_sunat_s3 = models.TextField(blank=True, default="")
    pdf_s3 = models.TextField(blank=True, default="")
    intentos_sunat = models.PositiveSmallIntegerField(default=0)
    ultimo_error = models.TextField(blank=True, default="")
    emitido_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_emision",
        related_name="+",
    )
    fecha_emision = models.DateTimeField(default=timezone.now, editable=False)

    CAMPOS_ESTADO = ("estado_sunat",)

    class Meta:
        db_table = "TB_COMPROBANTES_PAGO"
        indexes = [models.Index(fields=["estado_sunat"], name="idx_comp_estado_sunat")]

    def __str__(self):
        return f"{self.serie_correlativo} [{self.estado_sunat}]"


# ───────────────────────── TB_LIQUIDACION_HONORARIOS ─────────────────────────
class LiquidacionHonorarios(AuditableModel):
    id_liquidacion = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    especialista = models.ForeignKey(
        "citas.Especialista", on_delete=models.PROTECT, db_column="id_especialista",
        related_name="liquidaciones",
    )
    periodo_mes_anio = models.CharField(max_length=7)  # YYYY-MM
    total_citas_atendidas = models.IntegerField(default=0)
    monto_bruto = models.DecimalField(max_digits=10, decimal_places=2)
    retencion_impuesto = models.DecimalField(max_digits=10, decimal_places=2)
    monto_neto = models.DecimalField(max_digits=10, decimal_places=2)
    retencion_exonerada = models.BooleanField(default=False)
    detalle = models.JSONField(default=list, blank=True)
    estado_pago = models.CharField(
        max_length=10, choices=C.EstadoLiquidacion.choices, default=C.EstadoLiquidacion.CALCULADA
    )
    fecha_generacion = models.DateTimeField(default=timezone.now)
    aprobada_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_aprobacion",
        related_name="+",
    )
    fecha_aprobacion = models.DateTimeField(null=True, blank=True)
    fecha_pago = models.DateTimeField(null=True, blank=True)

    CAMPOS_ESTADO = ("estado_pago",)

    class Meta:
        db_table = "TB_LIQUIDACION_HONORARIOS"
        constraints = [
            models.UniqueConstraint(
                fields=["especialista", "periodo_mes_anio"],
                condition=Q(eliminacion_logica=False),
                name="uq_liquidacion_esp_periodo",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            previo = type(self)._base_manager.filter(pk=self.pk).values_list("estado_pago", flat=True).first()
            if previo == C.EstadoLiquidacion.PAGADA:
                raise LiquidacionInmutableError("Una liquidación PAGADA es inmutable.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.especialista_id} {self.periodo_mes_anio} [{self.estado_pago}]"
