import logging

from . import services

logger = logging.getLogger(__name__)


def _al_atender_cita(sender=None, **kwargs):
    """F11: al quedar la cita ATENDIDA, descuenta la sesión del paquete (idempotente)."""
    cita_id = kwargs.get("id_cita")
    if cita_id is None:
        cita = kwargs.get("cita") or kwargs.get("instance")
        if cita is None and sender is not None and not isinstance(sender, type) and hasattr(sender, "id_cita"):
            cita = sender
        if cita is not None:
            cita_id = cita.pk
    if cita_id is None:
        logger.error("cita_atendida sin id_cita/instancia; no se descontó sesión.")
        return
    services.descontar_sesion(cita_id)


def conectar():
    try:
        from apps.citas.signals import cita_atendida
    except ImportError:
        logger.warning("No se encontró apps.citas.signals.cita_atendida; F11 no está conectada.")
        return
    cita_atendida.connect(_al_atender_cita, dispatch_uid="finanzas_descontar_sesion")
