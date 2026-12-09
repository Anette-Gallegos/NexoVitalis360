import uuid
from datetime import datetime
from datetime import timezone as dt_timezone

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import AuditableModel, Persona, Usuario
from apps.filiacion.models import Paciente

from . import constants as C


class HistorialInmutableError(Exception):
    """TB_HISTORIAL_CITAS es append-only."""


def generar_codigo_cita() -> str:
    return f"CIT-{timezone.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


# ───────────────────────── TB_ESPECIALIDADES ─────────────────────────
class Especialidad(AuditableModel):
    id_especialidad = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nombre = models.CharField(max_length=100, unique=True)
    area_clinica = models.CharField(max_length=15, choices=C.AreaClinica.choices)
    duracion_default_min = models.PositiveSmallIntegerField(default=30)

    class Meta:
        db_table = "TB_ESPECIALIDADES"

    def __str__(self):
        return self.nombre


# ───────────────────────── TB_ESPECIALISTAS ─────────────────────────
class Especialista(AuditableModel):
    persona = models.OneToOneField(
        Persona,
        primary_key=True,
        on_delete=models.PROTECT,
        db_column="id_especialista",
        related_name="especialista",
    )
    especialidad = models.ForeignKey(
        Especialidad,
        on_delete=models.PROTECT,
        db_column="id_especialidad",
        related_name="especialistas",
    )
    nro_colegiatura_cmp = models.CharField(max_length=20, unique=True, null=True, blank=True)
    rne_subespecialidad = models.CharField(max_length=20, blank=True, default="")
    tarifa_base_consulta = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    porcentaje_honorario = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    activo = models.BooleanField(default=True)

    CAMPOS_ESTADO = ("activo",)

    class Meta:
        db_table = "TB_ESPECIALISTAS"

    @property
    def id_especialista(self):
        return self.persona_id

    def __str__(self):
        return f"{self.persona} · {self.nro_colegiatura_cmp}"


# ───────────────────────── TB_HORARIOS ─────────────────────────
class Horario(AuditableModel):
    id_horario = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    especialista = models.ForeignKey(
        Especialista,
        on_delete=models.PROTECT,
        db_column="id_especialista",
        related_name="horarios",
    )
    fecha = models.DateField()  # fecha local America/Lima
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    consultorio_ubicacion = models.CharField(max_length=150, blank=True, default="")
    estado_slot = models.CharField(
        max_length=15, choices=C.EstadoSlot.choices, default=C.EstadoSlot.LIBRE
    )

    CAMPOS_ESTADO = ("estado_slot",)

    class Meta:
        db_table = "TB_HORARIOS"
        constraints = [
            models.CheckConstraint(
                check=models.Q(hora_fin__gt=models.F("hora_inicio")), name="ck_horario_fin_gt_inicio"
            ),
            models.UniqueConstraint(
                fields=["especialista", "fecha", "hora_inicio"],
                condition=models.Q(eliminacion_logica=False),
                name="uq_horario_especialista_fecha_inicio",
            ),
        ]
        indexes = [
            models.Index(fields=["especialista", "fecha", "estado_slot"], name="idx_hor_esp_fecha_estado"),
            models.Index(fields=["fecha", "estado_slot"], name="idx_hor_fecha_estado"),
        ]

    @property
    def inicio_local(self) -> datetime:
        return datetime.combine(self.fecha, self.hora_inicio, tzinfo=C.TZ_LIMA)

    @property
    def fin_local(self) -> datetime:
        return datetime.combine(self.fecha, self.hora_fin, tzinfo=C.TZ_LIMA)

    @property
    def inicio_utc(self) -> datetime:
        return self.inicio_local.astimezone(dt_timezone.utc)

    def __str__(self):
        return f"{self.fecha} {self.hora_inicio:%H:%M}-{self.hora_fin:%H:%M} [{self.estado_slot}]"


# ───────────────────────── TB_CITAS ─────────────────────────
class Cita(AuditableModel):
    id_cita = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    codigo_cita = models.CharField(
        max_length=30, unique=True, default=generar_codigo_cita, editable=False
    )
    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="citas"
    )
    especialista = models.ForeignKey(
        Especialista, on_delete=models.PROTECT, db_column="id_especialista", related_name="citas"
    )
    horario = models.ForeignKey(
        Horario, on_delete=models.PROTECT, db_column="id_horario", related_name="citas"
    )
    cita_origen = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_cita_origen",
        related_name="reprogramaciones",
    )
    paquete_usado = models.ForeignKey(
        "finanzas.PaqueteSesiones",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_column="id_paquete_usado",
        related_name="citas",
    )
    sesion_descontada = models.BooleanField(default=False)
    liquidacion = models.ForeignKey(
        "finanzas.LiquidacionHonorarios",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_liquidacion",
        related_name="citas",
    )
    modalidad = models.CharField(max_length=12, choices=C.Modalidad.choices)
    direccion_domicilio = models.TextField(null=True, blank=True)
    estado_cita = models.CharField(
        max_length=15, choices=C.EstadoCita.choices, default=C.EstadoCita.SOLICITADA
    )
    motivo_consulta = models.TextField()
    alerta_roja_activa = models.BooleanField(default=False)
    elegible_liquidacion = models.BooleanField(default=False)  # F18 → B9
    fecha_creacion = models.DateTimeField(default=timezone.now, editable=False)

    CAMPOS_ESTADO = ("estado_cita",)

    class Meta:
        db_table = "TB_CITAS"
        constraints = [
            # UNIQUE(id_horario) del esquema, relajado a "cita vigente": si fuera absoluto,
            # un slot liberado por CANCELADA/REPROGRAMADA no podría volver a reservarse.
            models.UniqueConstraint(
                fields=["horario"],
                condition=models.Q(eliminacion_logica=False)
                & ~models.Q(estado_cita__in=[C.EstadoCita.CANCELADA, C.EstadoCita.REPROGRAMADA]),
                name="uq_cita_horario_vigente",
            ),
        ]
        indexes = [
            models.Index(fields=["estado_cita"], name="idx_cita_estado"),
            models.Index(fields=["especialista", "estado_cita"], name="idx_cita_esp_estado"),
            models.Index(fields=["paciente", "estado_cita"], name="idx_cita_pac_estado"),
        ]

    @property
    def id_paquete_usado(self):
        return self.paquete_usado_id

    @id_paquete_usado.setter
    def id_paquete_usado(self, value):
        self.paquete_usado_id = value

    def __str__(self):
        return f"{self.codigo_cita} [{self.estado_cita}]"


# ───────────────────────── TB_HISTORIAL_CITAS (append-only) ─────────────────────────
class HistorialCita(AuditableModel):
    id_historial_cita = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cita = models.ForeignKey(
        Cita, on_delete=models.PROTECT, db_column="id_cita", related_name="historial"
    )
    estado_anterior = models.CharField(max_length=15, blank=True, default="")
    estado_nuevo = models.CharField(max_length=15)
    motivo_cambio = models.TextField(blank=True, default="")
    usuario_modifico = models.ForeignKey(
        Usuario,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_usuario_modifico",
        related_name="+",
    )
    fecha_cambio = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        db_table = "TB_HISTORIAL_CITAS"
        ordering = ["fecha_cambio"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise HistorialInmutableError("TB_HISTORIAL_CITAS es append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise HistorialInmutableError("TB_HISTORIAL_CITAS es append-only.")


# ───────────────────────── TB_ENLACES_VIDEOCONFERENCIA ─────────────────────────
class EnlaceVideoconferencia(AuditableModel):
    id_teleconsulta = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cita = models.OneToOneField(
        Cita, on_delete=models.PROTECT, db_column="id_cita", related_name="enlace"
    )
    proveedor = models.CharField(max_length=30, default="GOOGLE_MEET")
    url_enlace_meet = models.TextField(blank=True, default="")
    codigo_sala = models.CharField(max_length=50, blank=True, default="")
    pin_acceso = models.CharField(max_length=20, blank=True, default="")
    token_sesion_hash = models.CharField(max_length=128, blank=True, default="")
    inicio_real = models.DateTimeField(null=True, blank=True)
    fin_real = models.DateTimeField(null=True, blank=True)
    # PKG-04: estado del aprovisionamiento externo (Google Meet) y contingencias
    ESTADOS_APROVISIONAMIENTO = [
        ("PENDIENTE", "Pendiente"),
        ("LISTO", "Listo"),
        ("FALLIDO", "Fallido"),
    ]
    estado_aprovisionamiento = models.CharField(
        max_length=10, choices=ESTADOS_APROVISIONAMIENTO, default="LISTO"
    )
    intentos_aprovisionamiento = models.PositiveSmallIntegerField(default=0)
    ultimo_error = models.TextField(blank=True, default="")
    regenerado_veces = models.PositiveSmallIntegerField(default=0)

    CAMPOS_ESTADO = ("estado_aprovisionamiento",)

    class Meta:
        db_table = "TB_ENLACES_VIDEOCONFERENCIA"


# ───────────────────────── TB_NOTIFICACIONES_CITAS ─────────────────────────
class NotificacionCita(AuditableModel):
    id_notificacion = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cita = models.ForeignKey(
        Cita, on_delete=models.PROTECT, db_column="id_cita", related_name="notificaciones"
    )
    canal = models.CharField(max_length=10, choices=C.Canal.choices)
    tipo_evento = models.CharField(max_length=20, choices=C.TipoEvento.choices)
    destinatario = models.CharField(max_length=254)
    estado_envio = models.CharField(
        max_length=10, choices=C.EstadoEnvio.choices, default=C.EstadoEnvio.PENDIENTE
    )
    intentos = models.PositiveSmallIntegerField(default=0)
    fecha_programada = models.DateTimeField()
    fecha_envio = models.DateTimeField(null=True, blank=True)
    id_envio_proveedor = models.CharField(max_length=64, blank=True, default="")
    ultima_consulta_entrega = models.DateTimeField(null=True, blank=True)

    CAMPOS_ESTADO = ("estado_envio",)

    class Meta:
        db_table = "TB_NOTIFICACIONES_CITAS"
        indexes = [
            models.Index(fields=["estado_envio", "fecha_programada"], name="idx_notif_estado_prog"),
        ]
