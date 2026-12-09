"""
Adaptadores hacia sistemas externos / otros paquetes.

* Videoconferencia (F12/F13): interfaz + mock. Para Google Meet real, implementar
  `ProveedorVideoconferencia.crear_sala` (OAuth2) y apuntar CITAS_PROVEEDOR_VIDEO a la clase.
* Notificaciones (F14): interfaz + implementación por defecto (EMAIL real, WhatsApp/SMS stub).
* PKG-05 (paquetes y pagos): acceso por apps.get_model(...) para no acoplar imports.
"""
import logging
import secrets
import string
from dataclasses import dataclass

from django.apps import apps
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q
from django.utils import timezone
from django.utils.module_loading import import_string

from . import constants as C
from .exceptions import ConflictoConcurrenciaError, ServicioNoDisponibleError

logger = logging.getLogger(__name__)


# ═════════════════════ Videoconferencia ═════════════════════
@dataclass(frozen=True)
class DatosSala:
    url_enlace_meet: str
    codigo_sala: str
    pin_acceso: str
    proveedor: str = "GOOGLE_MEET"


class ProveedorVideoconferencia:
    def crear_sala(self, cita) -> DatosSala:  # pragma: no cover - interfaz
        raise NotImplementedError


class GoogleMeetMockProvider(ProveedorVideoconferencia):
    """Mock determinista en formato y aleatorio en valores. No llama a Google."""

    def crear_sala(self, cita) -> DatosSala:
        letras = string.ascii_lowercase
        codigo = "-".join("".join(secrets.choice(letras) for _ in range(n)) for n in (3, 4, 3))
        pin = "".join(secrets.choice(string.digits) for _ in range(6))
        return DatosSala(
            url_enlace_meet=f"https://meet.google.com/{codigo}",
            codigo_sala=codigo,
            pin_acceso=pin,
        )


def obtener_proveedor() -> ProveedorVideoconferencia:
    ruta = getattr(
        settings, "CITAS_PROVEEDOR_VIDEO", "apps.citas.integraciones.GoogleMeetMockProvider"
    )
    return import_string(ruta)()


# ═════════════════════ Notificaciones ═════════════════════
class Notificador:
    def enviar(self, *, canal: str, destinatario: str, asunto: str, cuerpo: str) -> str | None:
        raise NotImplementedError  # pragma: no cover


class NotificadorPorDefecto(Notificador):
    """EMAIL vía SMTP (settings). WHATSAPP/SMS: stub hasta integrar Twilio / WhatsApp Business."""

    def enviar(self, *, canal: str, destinatario: str, asunto: str, cuerpo: str) -> str | None:
        if canal == C.Canal.EMAIL:
            send_mail(asunto, cuerpo, None, [destinatario], fail_silently=False)
            return
        logger.info("[STUB %s] → %s | %s | %s", canal, destinatario, asunto, cuerpo)


def obtener_notificador() -> Notificador:
    ruta = getattr(settings, "CITAS_NOTIFICADOR", "apps.citas.integraciones.NotificadorPorDefecto")
    return import_string(ruta)()


# ═════════════════════ PKG-05: paquetes y pagos ═════════════════════
def _modelo(setting_name: str, etiqueta: str):
    ruta = getattr(settings, setting_name, None)
    if not ruta:
        raise ServicioNoDisponibleError(
            f"Falta configurar {setting_name} ({etiqueta}, PKG-05).", codigo="PKG05_NO_CONFIGURADO"
        )
    try:
        return apps.get_model(ruta)
    except (LookupError, ValueError) as exc:
        raise ServicioNoDisponibleError(
            f"Modelo {ruta} no disponible ({etiqueta}, PKG-05).", codigo="PKG05_NO_DISPONIBLE"
        ) from exc


def hoy_lima():
    return timezone.now().astimezone(C.TZ_LIMA).date()


class PaquetesSesiones:
    """Contrato mínimo con TB_PAQUETES_SESIONES (campos del esquema de CLAUDE.md)."""

    @staticmethod
    def obtener_paquete_activo(paciente_id, especialidad_id, id_paquete=None, bloquear=False):
        modelo = _modelo("CITAS_MODELO_PAQUETES", "TB_PAQUETES_SESIONES")
        qs = modelo.objects.filter(
            paciente__pk=paciente_id,
            especialidad__pk=especialidad_id,
            estado="ACTIVO",
            sesiones_restantes__gt=0,
        ).filter(Q(fecha_vencimiento__isnull=True) | Q(fecha_vencimiento__gte=hoy_lima()))
        if id_paquete:
            qs = qs.filter(pk=id_paquete)
        qs = qs.order_by("fecha_vencimiento")
        if bloquear:
            qs = qs.select_for_update()
        return qs.first()

    @staticmethod
    def descontar_sesion(id_paquete) -> None:
        """Decremento atómico bajo lock de fila; AGOTADO al llegar a 0. Requiere transaction.atomic()."""
        modelo = _modelo("CITAS_MODELO_PAQUETES", "TB_PAQUETES_SESIONES")
        paquete = modelo.objects.select_for_update().filter(pk=id_paquete).first()
        if paquete is None or paquete.sesiones_restantes <= 0:
            raise ConflictoConcurrenciaError(
                "El paquete no tiene sesiones disponibles para descontar.", codigo="PAQUETE_AGOTADO"
            )
        paquete.sesiones_restantes -= 1
        campos = ["sesiones_restantes"]
        if paquete.sesiones_restantes == 0:
            paquete.estado = "AGOTADO"
            campos.append("estado")
        paquete.save(update_fields=campos)


class PagosVoucher:
    """Contrato mínimo con TB_PAGOS_VOUCHER (FK `cita` → id_cita, `validado`)."""

    @staticmethod
    def pago_disponible(id_pago, bloquear=False):
        modelo = _modelo("CITAS_MODELO_PAGOS", "TB_PAGOS_VOUCHER")
        qs = modelo.objects.filter(pk=id_pago, validado=True, cita__isnull=True)
        if bloquear:
            qs = qs.select_for_update()
        return qs.first()

    @classmethod
    def vincular(cls, id_pago, cita) -> None:
        pago = cls.pago_disponible(id_pago, bloquear=True)
        if pago is None:
            raise ConflictoConcurrenciaError(
                "El pago ya fue utilizado o dejó de estar validado.", codigo="PAGO_NO_DISPONIBLE"
            )
        pago.cita = cita
        pago.save(update_fields=["cita"])

    @staticmethod
    def reasignar(cita_origen, cita_nueva) -> None:
        modelo = _modelo("CITAS_MODELO_PAGOS", "TB_PAGOS_VOUCHER")
        for pago in modelo.objects.select_for_update().filter(cita=cita_origen):
            pago.cita = cita_nueva
            pago.save(update_fields=["cita"])
