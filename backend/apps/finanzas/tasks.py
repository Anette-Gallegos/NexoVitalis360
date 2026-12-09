from celery import shared_task

from . import services
from .exceptions import SunatNoDisponibleError


@shared_task(name="finanzas.vencer_paquetes")
def vencer_paquetes_task():
    """ILA-0067 (Celery Beat, nocturna)."""
    return services.vencer_paquetes()


@shared_task(
    bind=True,
    name="finanzas.reintentar_sunat",
    autoretry_for=(SunatNoDisponibleError,),
    retry_backoff=60,
    retry_backoff_max=3600,
    retry_jitter=True,
    max_retries=6,
)
def reintentar_sunat_task(self, id_comprobante):
    """ILA-0107: idempotente (si ya está ACEPTADO no hace nada); backoff exponencial."""
    comp = services.procesar_envio_sunat(id_comprobante)
    return comp.estado_sunat
