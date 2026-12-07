import uuid

from django.db import models
from django.utils import timezone

from apps.citas.models import Cita, Especialidad, Especialista
from apps.core.models import AuditableModel, Usuario
from apps.filiacion.models import Paciente

from . import constants as C
from .exceptions import EvolucionInmutableError


# ───────────────────────── TB_HISTORIAS_CLINICAS ─────────────────────────
class HistoriaClinica(AuditableModel):
    id_historia = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paciente = models.OneToOneField(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="historia_clinica"
    )
    nro_expediente_clinico = models.CharField(max_length=20, unique=True)  # HC-YYYY-XXXX
    fecha_apertura = models.DateTimeField(default=timezone.now, editable=False)
    resumen_basal = models.TextField(blank=True, default="")

    class Meta:
        db_table = "TB_HISTORIAS_CLINICAS"

    def __str__(self):
        return self.nro_expediente_clinico


# ───────────────────────── TB_EVOLUCIONES_SESION ─────────────────────────
class EvolucionSesion(AuditableModel):
    id_evolucion = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    historia = models.ForeignKey(
        HistoriaClinica, on_delete=models.PROTECT, db_column="id_historia", related_name="evoluciones"
    )
    cita = models.OneToOneField(
        Cita, on_delete=models.PROTECT, db_column="id_cita", related_name="evolucion"
    )
    especialista = models.ForeignKey(
        Especialista, on_delete=models.PROTECT, db_column="id_especialista", related_name="evoluciones"
    )
    # Especialidad congelada al crear la evolución: base del correlativo de sesión.
    especialidad = models.ForeignKey(
        Especialidad, on_delete=models.PROTECT, db_column="id_especialidad", related_name="evoluciones"
    )
    # Nota aclaratoria: una evolución nueva que corrige/aclara una ya cerrada.
    evolucion_origen = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_evolucion_origen",
        related_name="aclaraciones",
    )
    nro_sesion_consecutivo = models.PositiveIntegerField()
    anamnesis = models.TextField(blank=True, default="")
    examen_fisico_mental = models.TextField(blank=True, default="")
    plan_terapeutico = models.TextField(blank=True, default="")
    # Formulario híbrido: campos estructurados por área clínica + notas libres.
    datos_estructurados = models.JSONField(default=dict, blank=True)
    notas_libres = models.TextField(blank=True, default="")
    firmado_cerrado = models.BooleanField(default=False)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    firmado_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_firma", related_name="+"
    )
    fecha_registro = models.DateTimeField(default=timezone.now, editable=False)

    CAMPOS_ESTADO = ("firmado_cerrado",)

    class Meta:
        db_table = "TB_EVOLUCIONES_SESION"
        constraints = [
            models.UniqueConstraint(
                fields=["historia", "especialidad", "nro_sesion_consecutivo"],
                condition=models.Q(eliminacion_logica=False),
                name="uq_evolucion_sesion_consecutiva",
            ),
            models.CheckConstraint(
                check=models.Q(firmado_cerrado=False) | models.Q(fecha_cierre__isnull=False),
                name="ck_evolucion_cerrada_con_fecha",
            ),
        ]
        indexes = [
            models.Index(fields=["historia", "-fecha_registro"], name="idx_evol_hist_fecha"),
            models.Index(fields=["especialista", "firmado_cerrado"], name="idx_evol_esp_cerrada"),
        ]

    @property
    def ventana_edicion_vence(self):
        return self.fecha_registro + C.VENTANA_EDICION

    @property
    def ventana_vigente(self) -> bool:
        return timezone.now() <= self.ventana_edicion_vence

    @property
    def editable(self) -> bool:
        return not self.firmado_cerrado and self.ventana_vigente

    def save(self, *args, **kwargs):
        # Barrera final (médico-legal): ninguna ruta de código puede mutar una evolución cerrada.
        if not self._state.adding:
            cerrada_en_bd = (
                type(self)._base_manager.filter(pk=self.pk).values_list("firmado_cerrado", flat=True).first()
            )
            if cerrada_en_bd:
                raise EvolucionInmutableError("La evolución está firmada y cerrada; no admite cambios.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Sesión #{self.nro_sesion_consecutivo} · {self.historia_id}"


class _GuardaEvolucionCerrada(models.Model):
    """Impide crear/modificar hijos de una evolución ya firmada (diagnósticos, recetas)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if EvolucionSesion._base_manager.filter(pk=self.evolucion_id, firmado_cerrado=True).exists():
            raise EvolucionInmutableError("La evolución está firmada y cerrada; no admite cambios.")
        super().save(*args, **kwargs)


# ───────────────────────── TB_DIAGNOSTICOS_CIE10 ─────────────────────────
class DiagnosticoCIE10(_GuardaEvolucionCerrada, AuditableModel):
    id_diagnostico = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evolucion = models.ForeignKey(
        EvolucionSesion, on_delete=models.PROTECT, db_column="id_evolucion", related_name="diagnosticos"
    )
    codigo_cie10 = models.CharField(max_length=10)
    descripcion_cie10 = models.CharField(max_length=255)
    tipo_diagnostico = models.CharField(max_length=12, choices=C.TipoDiagnostico.choices)
    sistema_codificacion = models.CharField(
        max_length=6, choices=C.SistemaCodificacion.choices, default=C.SistemaCodificacion.CIE10
    )

    class Meta:
        db_table = "TB_DIAGNOSTICOS_CIE10"
        constraints = [
            models.UniqueConstraint(
                fields=["evolucion", "codigo_cie10"],
                condition=models.Q(eliminacion_logica=False),
                name="uq_diagnostico_evolucion_codigo",
            )
        ]
        indexes = [models.Index(fields=["codigo_cie10"], name="idx_diag_codigo")]

    def __str__(self):
        return f"{self.codigo_cie10} ({self.tipo_diagnostico})"


# ───────────────────────── TB_RECETAS_MEDICAS ─────────────────────────
class RecetaMedica(_GuardaEvolucionCerrada, AuditableModel):
    id_receta = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evolucion = models.ForeignKey(
        EvolucionSesion, on_delete=models.PROTECT, db_column="id_evolucion", related_name="recetas"
    )
    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="recetas_medicas"
    )
    medicamentos_posologia = models.JSONField(default=list, blank=True)
    indicaciones_generales = models.TextField()
    # Ruta del objeto en default_storage (disco local o MinIO/S3 según STORAGES).
    url_pdf_s3 = models.TextField(blank=True, default="")
    firma_digital_hash = models.CharField(max_length=64, blank=True, default="")  # SHA-256 del PDF
    fecha_emision = models.DateTimeField(default=timezone.now, editable=False)
    motivo_anulacion = models.TextField(blank=True, default="")  # anulada ⇔ eliminacion_logica=True

    class Meta:
        db_table = "TB_RECETAS_MEDICAS"
        indexes = [models.Index(fields=["paciente", "-fecha_emision"], name="idx_receta_pac_fecha")]

    @property
    def anulada(self) -> bool:
        return self.eliminacion_logica


# ───────────────────────── TB_DOCUMENTOS_COMPLEMENTARIOS ─────────────────────────
class DocumentoComplementario(AuditableModel):
    id_documento = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    historia = models.ForeignKey(
        HistoriaClinica, on_delete=models.PROTECT, db_column="id_historia", related_name="documentos"
    )
    evolucion = models.ForeignKey(
        EvolucionSesion,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_evolucion",
        related_name="documentos",
    )
    tipo_documento = models.CharField(max_length=20, choices=C.TipoDocumento.choices)
    titulo = models.CharField(max_length=200)
    url_archivo_s3 = models.TextField()
    mime_type = models.CharField(max_length=50)
    tamano_bytes = models.PositiveIntegerField(default=0)
    hash_integridad = models.CharField(max_length=64, blank=True, default="")
    fecha_subida = models.DateTimeField(default=timezone.now, editable=False)
    subido_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_subida", related_name="+"
    )

    class Meta:
        db_table = "TB_DOCUMENTOS_COMPLEMENTARIOS"
        indexes = [models.Index(fields=["historia", "-fecha_subida"], name="idx_doc_hist_fecha")]


# ───────────────────────── TB_DERIVACIONES_CLINICAS ─────────────────────────
class DerivacionClinica(AuditableModel):
    id_derivacion = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evolucion = models.ForeignKey(
        EvolucionSesion, on_delete=models.PROTECT, db_column="id_evolucion", related_name="derivaciones"
    )
    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="derivaciones"
    )
    especialista_origen = models.ForeignKey(
        Especialista,
        on_delete=models.PROTECT,
        db_column="id_especialista_origen",
        related_name="derivaciones_emitidas",
    )
    especialidad_destino = models.ForeignKey(
        Especialidad,
        on_delete=models.PROTECT,
        db_column="id_especialidad_destino",
        related_name="derivaciones_recibidas",
    )
    motivo_derivacion = models.TextField()
    urgencia = models.CharField(max_length=12, choices=C.Urgencia.choices, default=C.Urgencia.RUTINA)
    estado_validacion = models.CharField(
        max_length=10, choices=C.EstadoDerivacion.choices, default=C.EstadoDerivacion.PENDIENTE
    )
    fecha_derivacion = models.DateTimeField(default=timezone.now, editable=False)
    cita_atencion = models.ForeignKey(
        Cita,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_cita_atencion",
        related_name="derivaciones_atendidas",
    )
    motivo_rechazo = models.TextField(blank=True, default="")
    resuelta_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.PROTECT, db_column="id_usuario_resolucion", related_name="+"
    )
    fecha_resolucion = models.DateTimeField(null=True, blank=True)

    CAMPOS_ESTADO = ("estado_validacion",)

    class Meta:
        db_table = "TB_DERIVACIONES_CLINICAS"
        indexes = [
            models.Index(fields=["estado_validacion", "-fecha_derivacion"], name="idx_deriv_estado_fecha"),
            models.Index(fields=["paciente", "estado_validacion"], name="idx_deriv_pac_estado"),
        ]
