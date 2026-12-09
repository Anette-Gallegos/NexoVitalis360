import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models

import apps.finanzas.models


def _fk(to, col, rel, null=False, on_delete=django.db.models.deletion.PROTECT):
    kw = dict(db_column=col, on_delete=on_delete, related_name=rel, to=to)
    if null:
        kw.update(null=True, blank=True)
    return models.ForeignKey(**kw)


def _uuid_pk():
    return models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("core", "0002_auditoria_inmutable"),
        ("filiacion", "0001_initial"),
        ("citas", "0002_cmp_opcional"),
    ]

    operations = [
        migrations.CreateModel(
            name="ConvenioDescuento",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_convenio", _uuid_pk()),
                ("institucion_aliada", models.CharField(max_length=200)),
                ("porcentaje_descuento", models.DecimalField(decimal_places=2, max_digits=5)),
                ("fecha_vigencia_hasta", models.DateField()),
                ("activo", models.BooleanField(default=True)),
            ],
            options={"db_table": "TB_CONVENIOS_DESCUENTO"},
        ),
        migrations.CreateModel(
            name="PaqueteSesiones",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_paquete", _uuid_pk()),
                ("nombre_plan", models.CharField(max_length=150)),
                ("sesiones_totales", models.PositiveIntegerField()),
                ("sesiones_restantes", models.PositiveIntegerField()),
                ("precio_lista", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("monto_pagado", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("fecha_compra", models.DateField(default=apps.finanzas.models.hoy_lima)),
                ("fecha_vencimiento", models.DateField()),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("ACTIVO", "Activo"), ("AGOTADO", "Agotado"), ("VENCIDO", "Vencido"),
                            ("PENDIENTE_PAGO", "Pendiente Pago"),
                        ],
                        default="PENDIENTE_PAGO", max_length=15,
                    ),
                ),
                ("especialidad", _fk("citas.especialidad", "id_especialidad", "paquetes")),
                ("paciente", _fk("filiacion.paciente", "id_paciente", "paquetes")),
            ],
            options={
                "db_table": "TB_PAQUETES_SESIONES",
                "indexes": [
                    models.Index(fields=["paciente", "especialidad", "estado"], name="idx_paq_pac_esp_estado"),
                    models.Index(fields=["estado", "fecha_vencimiento"], name="idx_paq_estado_venc"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        check=models.Q(("sesiones_restantes__lte", models.F("sesiones_totales"))),
                        name="ck_paquete_saldo_valido",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="PagoVoucher",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_pago", _uuid_pk()),
                (
                    "medio_pago",
                    models.CharField(
                        choices=[
                            ("EFECTIVO", "Efectivo"), ("TARJETA", "Tarjeta"),
                            ("TRANSFERENCIA", "Transferencia"), ("YAPE_PLIN", "Yape Plin"),
                        ],
                        max_length=15,
                    ),
                ),
                ("entidad_bancaria", models.CharField(blank=True, default="", max_length=50)),
                ("nro_operacion_bancaria", models.CharField(blank=True, default="", max_length=50)),
                ("fecha_operacion", models.DateField(default=apps.finanzas.models.hoy_lima)),
                ("monto_base", models.DecimalField(decimal_places=2, max_digits=10)),
                ("porcentaje_descuento", models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                ("monto_descuento", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("monto_pagado", models.DecimalField(decimal_places=2, max_digits=10)),
                ("url_voucher_s3", models.TextField(blank=True, default="")),
                ("mime_type", models.CharField(blank=True, default="", max_length=50)),
                ("validado", models.BooleanField(default=False)),
                ("fecha_validacion", models.DateTimeField(blank=True, null=True)),
                ("motivo_rechazo", models.TextField(blank=True, default="")),
                ("fecha_pago", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("campana", _fk("filiacion.campanasalud", "id_campana", "pagos", null=True)),
                ("cita", _fk("citas.cita", "id_cita", "pagos", null=True)),
                ("convenio", _fk("finanzas.conveniodescuento", "id_convenio", "pagos", null=True)),
                ("paquete", _fk("finanzas.paquetesesiones", "id_paquete", "pagos", null=True)),
                ("registrado_por", _fk("core.usuario", "id_usuario_registro", "+", null=True)),
                ("validado_por", _fk("core.usuario", "id_usuario_validacion", "+", null=True)),
            ],
            options={
                "db_table": "TB_PAGOS_VOUCHER",
                "indexes": [models.Index(fields=["validado", "-fecha_pago"], name="idx_pago_val_fecha")],
                "constraints": [
                    models.CheckConstraint(
                        check=models.Q(("cita__isnull", False), ("paquete__isnull", False), _connector="OR"),
                        name="ck_pago_cita_o_paquete",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("eliminacion_logica", False), models.Q(("nro_operacion_bancaria", ""), _negated=True)),
                        fields=("entidad_bancaria", "nro_operacion_bancaria", "fecha_operacion"),
                        name="uq_pago_operacion_entidad_dia",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SecuenciaComprobante",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_secuencia", _uuid_pk()),
                ("serie", models.CharField(max_length=4, unique=True)),
                ("ultimo_numero", models.PositiveIntegerField(default=0)),
            ],
            options={"db_table": "TB_SECUENCIAS_COMPROBANTE"},
        ),
        migrations.CreateModel(
            name="ComprobantePago",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_comprobante", _uuid_pk()),
                (
                    "tipo_comprobante",
                    models.CharField(choices=[("BOLETA", "Boleta"), ("FACTURA", "Factura")], max_length=10),
                ),
                ("serie_correlativo", models.CharField(max_length=15, unique=True)),
                ("doc_receptor", models.CharField(max_length=11)),
                ("nombre_razon_social", models.CharField(max_length=255)),
                ("monto_subtotal", models.DecimalField(decimal_places=2, max_digits=10)),
                ("monto_igv", models.DecimalField(decimal_places=2, max_digits=10)),
                ("monto_total", models.DecimalField(decimal_places=2, max_digits=10)),
                (
                    "estado_sunat",
                    models.CharField(
                        choices=[
                            ("PENDIENTE", "Pendiente"), ("EMITIDO", "Emitido"),
                            ("ACEPTADO", "Aceptado"), ("RECHAZADO", "Rechazado"),
                        ],
                        default="PENDIENTE", max_length=10,
                    ),
                ),
                ("xml_ubl_s3", models.TextField(blank=True, default="")),
                ("cdr_sunat_s3", models.TextField(blank=True, default="")),
                ("pdf_s3", models.TextField(blank=True, default="")),
                ("intentos_sunat", models.PositiveSmallIntegerField(default=0)),
                ("ultimo_error", models.TextField(blank=True, default="")),
                ("fecha_emision", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("emitido_por", _fk("core.usuario", "id_usuario_emision", "+", null=True)),
                (
                    "pago",
                    models.OneToOneField(
                        db_column="id_pago", on_delete=django.db.models.deletion.PROTECT,
                        related_name="comprobante", to="finanzas.pagovoucher",
                    ),
                ),
            ],
            options={
                "db_table": "TB_COMPROBANTES_PAGO",
                "indexes": [models.Index(fields=["estado_sunat"], name="idx_comp_estado_sunat")],
            },
        ),
        migrations.CreateModel(
            name="LiquidacionHonorarios",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_liquidacion", _uuid_pk()),
                ("periodo_mes_anio", models.CharField(max_length=7)),
                ("total_citas_atendidas", models.IntegerField(default=0)),
                ("monto_bruto", models.DecimalField(decimal_places=2, max_digits=10)),
                ("retencion_impuesto", models.DecimalField(decimal_places=2, max_digits=10)),
                ("monto_neto", models.DecimalField(decimal_places=2, max_digits=10)),
                ("retencion_exonerada", models.BooleanField(default=False)),
                ("detalle", models.JSONField(blank=True, default=list)),
                (
                    "estado_pago",
                    models.CharField(
                        choices=[("CALCULADA", "Calculada"), ("APROBADA", "Aprobada"), ("PAGADA", "Pagada")],
                        default="CALCULADA", max_length=10,
                    ),
                ),
                ("fecha_generacion", models.DateTimeField(default=django.utils.timezone.now)),
                ("fecha_aprobacion", models.DateTimeField(blank=True, null=True)),
                ("fecha_pago", models.DateTimeField(blank=True, null=True)),
                ("aprobada_por", _fk("core.usuario", "id_usuario_aprobacion", "+", null=True)),
                ("especialista", _fk("citas.especialista", "id_especialista", "liquidaciones")),
            ],
            options={
                "db_table": "TB_LIQUIDACION_HONORARIOS",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("eliminacion_logica", False)),
                        fields=("especialista", "periodo_mes_anio"),
                        name="uq_liquidacion_esp_periodo",
                    )
                ],
            },
        ),
    ]
