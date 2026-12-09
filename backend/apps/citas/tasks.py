from celery import shared_task

from . import services


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
    max_retries=5,
)
def aprovisionar_enlace_meet(self, id_cita: str):
    """Reintento de Google Meet (F12/F13) sin perder el slot reservado."""
    services.aprovisionar_enlace(id_cita)


@shared_task
def enviar_notificacion(id_notificacion: str):
    services.enviar_notificacion(id_notificacion, respetar_programacion=True)


@shared_task
def despachar_notificaciones_pendientes():
    """Beat (cada minuto): recordatorios T-24h y reintentos pendientes."""
    return services.despachar_notificaciones_pendientes()


@shared_task
def liberar_slots_expirados():
    """Beat (cada minuto): slots RESERVADO_TEMP cuyo lock Redis expiró → LIBRE."""
    return services.liberar_slots_expirados()
