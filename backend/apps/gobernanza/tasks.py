import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.citas import constants as C
from apps.citas.integraciones import obtener_notificador
from apps.citas.models import Cita, NotificacionCita
from apps.citas.services import _crear_notificaciones, _persona_contacto, programar_fallo_notificacion

logger = logging.getLogger(__name__)


@shared_task
def reconciliar_recordatorios():
    ahora = timezone.now()
    primero = (ahora + timedelta(hours=23, minutes=45)).astimezone(C.TZ_LIMA)
    ultimo = (ahora + timedelta(hours=24, minutes=15)).astimezone(C.TZ_LIMA)
    candidatas = Cita.objects.filter(
        estado_cita=C.EstadoCita.CONFIRMADA,
        horario__fecha__range=(primero.date(), ultimo.date()),
    ).exclude(
        pk__in=NotificacionCita.objects.filter(tipo_evento=C.TipoEvento.RECORDATORIO_24H).values("cita_id")
    ).select_related("horario")
    for cita in candidatas.iterator():
        if not primero <= cita.horario.inicio_local <= ultimo:
            continue
        with transaction.atomic():
            vigente = Cita.objects.select_for_update().filter(
                pk=cita.pk, estado_cita=C.EstadoCita.CONFIRMADA
            ).first()
            if vigente and not NotificacionCita.objects.filter(
                cita=vigente, tipo_evento=C.TipoEvento.RECORDATORIO_24H
            ).exists():
                programada = max(ahora, cita.horario.inicio_utc - timedelta(hours=24))
                _crear_notificaciones(vigente, C.TipoEvento.RECORDATORIO_24H, _persona_contacto(vigente), programada)


@shared_task
def verificar_entregas():
    consultar = getattr(obtener_notificador(), "consultar", None)
    if consultar is None:
        return
    ahora = timezone.now()
    filas = list(NotificacionCita.objects.filter(
        Q(ultima_consulta_entrega__isnull=True) | Q(ultima_consulta_entrega__lte=ahora - timedelta(minutes=5)),
        estado_envio=C.EstadoEnvio.ENVIADO,
        fecha_envio__gte=ahora - timedelta(days=3),
    ).exclude(id_envio_proveedor="").order_by(
        F("ultima_consulta_entrega").asc(nulls_first=True), "fecha_envio"
    ).values_list("pk", "id_envio_proveedor")[:50])
    for pk, proveedor in filas:
        estado = None
        try:
            estado = consultar(proveedor)
        except (OSError, ValueError):
            logger.warning("El estado del envío %s no está disponible.", pk)
        with transaction.atomic():
            fila = NotificacionCita.objects.select_for_update().filter(
                pk=pk, estado_envio=C.EstadoEnvio.ENVIADO, id_envio_proveedor=proveedor
            ).first()
            if fila is None:
                continue
            fila.ultima_consulta_entrega = ahora
            if estado in ("delivered", "read"):
                fila.estado_envio = C.EstadoEnvio.ENTREGADO
            elif estado in ("failed", "undelivered", "canceled"):
                programar_fallo_notificacion(fila)
            fila.save(update_fields=["ultima_consulta_entrega", "estado_envio", "fecha_programada"])
