import logging

from celery import shared_task
from django.db import OperationalError

from . import constants as K

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name="telemedicina.aprovisionar_sala",
    max_retries=K.MAX_INTENTOS_PROVISION,
    acks_late=True,
)
def aprovisionar_sala_task(self, cita_id: str):
    """Reintento exponencial (máx. 5 intentos en total) ante timeout/5xx de Google Meet."""
    from . import services
    from .exceptions import TelemedicinaError

    try:
        enlace = services.intentar_aprovisionamiento_por_id(cita_id)
        return {"cita_id": cita_id, "estado": enlace.estado_aprovisionamiento}
    except services.ProveedorTransitorioError as exc:
        enlace = services.enlace_de_cita(cita_id)
        if enlace is None or enlace.estado_aprovisionamiento == K.APROV_FALLIDO:
            logger.error("Aprovisionamiento agotado para la cita %s: %s", cita_id, exc)
            return {"cita_id": cita_id, "estado": K.APROV_FALLIDO}
        raise self.retry(exc=exc, countdown=services.calcular_espera(enlace.intentos_aprovisionamiento))
    except (services.ProveedorPermanenteError, TelemedicinaError) as exc:
        logger.error("Aprovisionamiento no reintentable para la cita %s: %s", cita_id, exc)
        return {"cita_id": cita_id, "estado": K.APROV_FALLIDO}


@shared_task(
    bind=True,
    name="telemedicina.programar_encuesta",
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    max_retries=5,
    acks_late=True,
)
def programar_encuesta_task(self, cita_id: str):
    from . import services

    encuesta, creada = services.programar_encuesta(cita_id)
    return {"cita_id": cita_id, "encuesta": str(encuesta.pk) if encuesta else None, "creada": creada}
