import uuid
from datetime import timedelta

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.citas.models import Cita, EnlaceVideoconferencia, Especialista  # noqa: F401
from apps.core.models import AuditableModel
from apps.filiacion.models import Apoderado, Paciente

from . import constants as K

# EnlaceVideoconferencia (TB_ENLACES_VIDEOCONFERENCIA) vive en apps.citas desde PKG-02 y se
# extendió allí con las columnas de aprovisionamiento. Se reexporta para uso del paquete.
__all__ = ["EnlaceVideoconferencia", "EncuestaSatisfaccion", "EncuestaInmutableError"]


class EncuestaInmutableError(Exception):
    """Una encuesta respondida no puede editarse."""


class EncuestaSatisfaccion(AuditableModel):
    id_encuesta = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cita = models.OneToOneField(  # 1:1 estricto: UNIQUE(id_cita)
        Cita, on_delete=models.PROTECT, db_column="id_cita", related_name="encuesta"
    )
    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="encuestas"
    )
    apoderado = models.ForeignKey(
        Apoderado, on_delete=models.PROTECT, db_column="id_apoderado", related_name="encuestas"
    )
    especialista = models.ForeignKey(
        Especialista, on_delete=models.PROTECT, db_column="id_especialista", related_name="encuestas"
    )
    puntuacion_atencion = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    puntuacion_plataforma = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comentario = models.CharField(max_length=K.MAX_COMENTARIO, blank=True, default="")
    alerta_calidad = models.BooleanField(default=False)
    fecha_envio = models.DateTimeField(default=timezone.now, editable=False)  # inicio de los 72 h
    fecha_respuesta = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "TB_ENCUESTAS_SATISFACCION"
        constraints = [
            models.CheckConstraint(
                check=models.Q(puntuacion_atencion__isnull=True)
                | models.Q(puntuacion_atencion__gte=1, puntuacion_atencion__lte=5),
                name="ck_encuesta_punt_atencion",
            ),
            models.CheckConstraint(
                check=models.Q(puntuacion_plataforma__isnull=True)
                | models.Q(puntuacion_plataforma__gte=1, puntuacion_plataforma__lte=5),
                name="ck_encuesta_punt_plataf",
            ),
            models.CheckConstraint(
                check=models.Q(
                    fecha_respuesta__isnull=True,
                    puntuacion_atencion__isnull=True,
                    puntuacion_plataforma__isnull=True,
                )
                | models.Q(
                    fecha_respuesta__isnull=False,
                    puntuacion_atencion__isnull=False,
                    puntuacion_plataforma__isnull=False,
                ),
                name="ck_encuesta_respuesta_ok",
            ),
        ]
        indexes = [
            models.Index(fields=["especialista", "fecha_respuesta"], name="idx_enc_esp_resp"),
            models.Index(fields=["fecha_envio"], name="idx_enc_envio"),
        ]

    @property
    def respondida(self) -> bool:
        return self.fecha_respuesta is not None

    @property
    def fecha_vencimiento(self):
        return self.fecha_envio + K.VIGENCIA_ENCUESTA

    def vencida(self, momento=None) -> bool:
        return (momento or timezone.now()) > self.fecha_vencimiento

    def save(self, *args, **kwargs):
        if not self._state.adding:
            previo = type(self)._base_manager.filter(pk=self.pk).only("fecha_respuesta").first()
            if previo is not None and previo.fecha_respuesta is not None:
                campos = kwargs.get("update_fields")
                if campos is None or set(campos) != {"eliminacion_logica"}:
                    raise EncuestaInmutableError("Una encuesta respondida no puede editarse.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Encuesta {self.cita_id} ({'respondida' if self.respondida else 'pendiente'})"
