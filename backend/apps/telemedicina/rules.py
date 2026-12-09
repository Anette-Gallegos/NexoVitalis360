from datetime import timezone as dt_timezone

from django.utils import timezone

from apps.filiacion.models import Consentimiento, Pretriaje

from . import constants as K
from .exceptions import (
    AlertaRojaBloqueaTeleconsulta,
    CitaNoVirtual,
    EstadoCitaInvalido,
    FueraDeVentana,
    SinConsentimientoTeleconsulta,
)


def ahora():
    """Punto único de 'now' (los tests lo parchean)."""
    return timezone.now()


def ventana_acceso(cita):
    """[hora_inicio - 15 min, hora_fin + 30 min] en UTC."""
    horario = cita.horario
    inicio = horario.inicio_local.astimezone(dt_timezone.utc)
    fin = horario.fin_local.astimezone(dt_timezone.utc)
    return inicio - K.VENTANA_ANTES, fin + K.VENTANA_DESPUES


def estado_ventana(cita, momento=None) -> dict:
    momento = momento or ahora()
    desde, hasta = ventana_acceso(cita)
    return {
        "abierta": desde <= momento <= hasta,
        "desde": desde,
        "hasta": hasta,
        "segundos_para_apertura": max(0, int((desde - momento).total_seconds())),
        "segundos_para_cierre": max(0, int((hasta - momento).total_seconds())),
    }


def hay_alerta_roja(cita) -> bool:
    """ILA-0062: flag de la cita o último pre-triaje del paciente con alerta_roja."""
    if cita.alerta_roja_activa:
        return True
    ultimo = (
        Pretriaje.objects.filter(paciente_id=cita.paciente_id).order_by("-fecha_registro").first()
    )
    return bool(ultimo and ultimo.alerta_roja)


def consentimiento_teleconsulta_vigente(cita) -> bool:
    return Consentimiento.objects.filter(
        paciente_id=cita.paciente_id,
        tipo_consentimiento__in=["TELECONSULTA", "GENERAL"],
        firmado=True,
        vigente=True,
    ).exists()


def exigir_virtual(cita):
    if cita.modalidad != K.MODALIDAD_VIRTUAL:
        raise CitaNoVirtual()


def exigir_estado(cita, estados):
    if cita.estado_cita not in estados:
        raise EstadoCitaInvalido(extra={"estado_actual": cita.estado_cita})


def exigir_sin_alerta_roja(cita):
    if hay_alerta_roja(cita):
        raise AlertaRojaBloqueaTeleconsulta()


def exigir_consentimiento(cita):
    if not consentimiento_teleconsulta_vigente(cita):
        raise SinConsentimientoTeleconsulta()


def exigir_ventana(cita, momento=None):
    estado = estado_ventana(cita, momento)
    if not estado["abierta"]:
        raise FueraDeVentana(
            extra={
                "desde": estado["desde"].isoformat(),
                "hasta": estado["hasta"].isoformat(),
                "segundos_para_apertura": estado["segundos_para_apertura"],
            }
        )
    return estado
