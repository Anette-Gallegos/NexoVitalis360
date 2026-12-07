import logging

from django.db import transaction
from django.dispatch import Signal, receiver

from apps.historia_clinica.signals import evolucion_cerrada

logger = logging.getLogger(__name__)

# F15 → B7: la cita pasó a EN_ATENCION; habilitar apertura de evolución clínica.
cita_en_atencion = Signal()
# F17 → B7: se agendó una cita con pre-triaje en Alerta Roja.
alerta_roja_detectada = Signal()
# F18 → B9: cita ATENDIDA elegible para liquidación de honorarios.
cita_atendida = Signal()


@receiver(evolucion_cerrada)
def _cerrar_cita_al_firmar_evolucion(sender, *, evolucion, usuario=None, **kwargs):
    """F15 → B4: al firmar/cerrar una evolución, pasa la cita EN_ATENCION a ATENDIDA (idempotente)."""
    from .constants import EstadoCita
    from .models import Cita
    from .services import transicionar_estado

    cita_id = getattr(evolucion, "cita_id", None)
    if not cita_id:
        return

    with transaction.atomic():
        cita = Cita.objects.select_for_update().filter(pk=cita_id).first()
        if cita is None or cita.estado_cita == EstadoCita.ATENDIDA:
            return
        if cita.estado_cita != EstadoCita.EN_ATENCION:
            logger.warning(
                "evolucion_cerrada ignorada: cita %s en estado %s (esperado EN_ATENCION).",
                cita.pk,
                cita.estado_cita,
            )
            return
        transicionar_estado(
            id_cita=cita.pk,
            nuevo_estado=EstadoCita.ATENDIDA,
            usuario=usuario,
            motivo="Cierre y firma de evolución clínica.",
        )
