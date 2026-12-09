import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import Signal, receiver

from apps.citas.models import Cita

from . import constants as K

logger = logging.getLogger(__name__)

# F13: salida hacia notificaciones (PKG-06). kwargs: enlace, regenerada
sala_aprovisionada = Signal()
# kwargs: encuesta, enlace (URL firmada con vigencia de 72 h)
encuesta_programada = Signal()


def _aprovisionar_tras_commit(cita_id: str) -> None:
    from . import services
    from .exceptions import TelemedicinaError
    from .tasks import aprovisionar_sala_task

    if services.TELEMEDICINA_SANDBOX:
        try:
            services.aprovisionar_sala_por_id(cita_id)
        except TelemedicinaError as exc:  # p. ej. Alerta Roja: no se crea sala
            logger.warning("Sala no aprovisionada para la cita %s: %s", cita_id, exc.detail)
        except Exception:
            logger.exception("Fallo aprovisionando sala sandbox de la cita %s", cita_id)
        return
    try:
        aprovisionar_sala_task.delay(cita_id)
    except Exception:
        logger.exception("No se pudo encolar el aprovisionamiento de la cita %s", cita_id)


def _encolar_encuesta(cita_id: str) -> None:
    try:
        programar_encuesta_task.delay(cita_id)
    except Exception:
        logger.exception("No se pudo encolar la encuesta de la cita %s", cita_id)


@receiver(post_save, sender=Cita, dispatch_uid="telemedicina_cita_post_save")
def al_guardar_cita(sender, instance, raw=False, **kwargs):
    """
    F12: cita VIRTUAL CONFIRMADA → aprovisionar sala.
    Cita ATENDIDA → programar encuesta. Ambas operaciones son idempotentes.
    """
    if raw or instance.eliminacion_logica:
        return
    cita_id = str(instance.pk)
    if instance.estado_cita == K.CITA_CONFIRMADA and instance.modalidad == K.MODALIDAD_VIRTUAL:
        transaction.on_commit(lambda: _aprovisionar_tras_commit(cita_id))
    elif instance.estado_cita == K.CITA_ATENDIDA:
        transaction.on_commit(lambda: _encolar_encuesta(cita_id))


from .tasks import programar_encuesta_task  # noqa: E402  (al final: tasks importa services)
