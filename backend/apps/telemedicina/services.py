import logging
import re
import secrets
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Avg, Count, Q

from apps.citas import services as citas_services
from apps.citas.models import (
    Cita,
    EnlaceVideoconferencia,
    Horario,
    NotificacionCita,
)
from apps.core import audit
from apps.core.models import Usuario

from . import constants as K
from . import rules, tokens
from .exceptions import (
    CitaNoEncontrada,
    EncuestaExpirada,
    EncuestaYaRespondida,
    EstadoCitaInvalido,
    RecursoOcupado,
    SalaNoDisponible,
    SesionEstadoInvalido,
    TokenInvalido,
)
from .models import EncuestaSatisfaccion
from .signals import encuesta_programada, sala_aprovisionada

logger = logging.getLogger(__name__)

TELEMEDICINA_SANDBOX = getattr(settings, "TELEMEDICINA_SANDBOX", True)

_RELACIONES_CITA = (
    "horario",
    "paciente__persona",
    "paciente__apoderado__persona",
    "especialista__persona",
    "especialista__especialidad",
)


# ═══════════════════════════ Proveedor de salas ═══════════════════════════
class ProveedorMeetError(Exception):
    pass


class ProveedorTransitorioError(ProveedorMeetError):
    """Timeout, 5xx, 429: se reintenta con backoff exponencial."""


class ProveedorPermanenteError(ProveedorMeetError):
    """Credenciales/configuración/4xx: no se reintenta."""


@dataclass(frozen=True)
class SalaProvisionada:
    url: str
    codigo_sala: str
    pin_acceso: str
    proveedor: str


class GoogleMeetService:
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/{calendar}/events"

    def __init__(self, sandbox: bool | None = None, timeout: int | None = None):
        self.sandbox = TELEMEDICINA_SANDBOX if sandbox is None else sandbox
        self.timeout = timeout or getattr(settings, "TELEMEDICINA_MEET_TIMEOUT", 10)

    @staticmethod
    def generar_pin() -> str:
        return f"{secrets.randbelow(10**6):06d}"

    def crear_sala(self, cita) -> SalaProvisionada:
        if self.sandbox:
            return self._crear_sala_sandbox()
        return self._crear_sala_oauth2(cita)

    # ── Sandbox: sin credenciales externas ──
    def _crear_sala_sandbox(self) -> SalaProvisionada:
        base = getattr(settings, "TELEMEDICINA_SANDBOX_URL_BASE", "https://meet.jit.si/NexoVitalis360-")
        sala = uuid.uuid4().hex
        return SalaProvisionada(
            url=f"{base}{sala}",
            codigo_sala=f"NexoVitalis360-{sala}",
            pin_acceso=self.generar_pin(),
            proveedor=K.PROVEEDOR_SANDBOX,
        )

    # ── Cliente real OAuth2 (Google Calendar API → Meet) ──
    def _credenciales(self) -> dict:
        nombres = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN")
        cfg = {n: getattr(settings, n, "") for n in nombres}
        faltan = [n for n, v in cfg.items() if not v]
        if faltan:
            raise ProveedorPermanenteError(f"Credenciales OAuth2 incompletas: {', '.join(faltan)}")
        return cfg

    def _post(self, http, url: str, **kwargs) -> dict:
        try:
            resp = http.post(url, timeout=self.timeout, **kwargs)
        except (http.Timeout, http.ConnectionError) as exc:
            raise ProveedorTransitorioError(f"Timeout/conexión con Google: {exc}") from exc
        except http.RequestException as exc:
            raise ProveedorPermanenteError(f"Error de solicitud a Google: {exc}") from exc
        if resp.status_code >= 500 or resp.status_code in (408, 429):
            raise ProveedorTransitorioError(f"Google respondió HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise ProveedorPermanenteError(f"Google rechazó la solicitud: HTTP {resp.status_code}")
        try:
            return resp.json()
        except ValueError as exc:
            raise ProveedorTransitorioError("Respuesta no JSON de Google") from exc

    def _crear_sala_oauth2(self, cita) -> SalaProvisionada:
        try:
            import requests as http
        except ImportError as exc:  # pragma: no cover
            raise ProveedorPermanenteError("Falta la dependencia 'requests'.") from exc

        cfg = self._credenciales()
        token = self._post(
            http,
            self.TOKEN_URL,
            data={
                "client_id": cfg["GOOGLE_OAUTH_CLIENT_ID"],
                "client_secret": cfg["GOOGLE_OAUTH_CLIENT_SECRET"],
                "refresh_token": cfg["GOOGLE_OAUTH_REFRESH_TOKEN"],
                "grant_type": "refresh_token",
            },
        ).get("access_token")
        if not token:
            raise ProveedorPermanenteError("Google no devolvió access_token.")

        inicio, fin = rules.ventana_acceso(cita)
        inicio += K.VENTANA_ANTES
        fin -= K.VENTANA_DESPUES
        evento = self._post(
            http,
            self.EVENTS_URL.format(calendar=getattr(settings, "GOOGLE_CALENDAR_ID", "primary")),
            params={"conferenceDataVersion": 1, "sendUpdates": "none"},
            headers={"Authorization": f"Bearer {token}"},
            json={
                # Sin datos del paciente en Google.
                "summary": f"Teleconsulta {cita.codigo_cita}",
                "start": {"dateTime": inicio.isoformat(), "timeZone": "UTC"},
                "end": {"dateTime": fin.isoformat(), "timeZone": "UTC"},
                "conferenceData": {
                    "createRequest": {
                        "requestId": str(uuid.uuid4()),
                        "conferenceSolutionKey": {"type": "hangoutsMeet"},
                    }
                },
            },
        )
        url = evento.get("hangoutLink")
        if not url:  # createRequest aún en estado 'pending'
            raise ProveedorTransitorioError("Google aún no generó el enlace de Meet.")
        codigo = (evento.get("conferenceData") or {}).get("conferenceId") or url.rstrip("/").split("/")[-1]
        return SalaProvisionada(
            url=url, codigo_sala=codigo, pin_acceso=self.generar_pin(), proveedor=K.PROVEEDOR_MEET
        )


def obtener_proveedor() -> GoogleMeetService:
    return GoogleMeetService()


# ═══════════════════════════ Utilidades ═══════════════════════════
def _nombre(persona) -> str:
    return f"{persona.nombres} {persona.apellidos}".strip()


def calcular_espera(intentos: int) -> int:
    """Backoff exponencial: 30 s, 60 s, 120 s, 240 s… (tope 30 min)."""
    return min(30 * 2 ** max(intentos - 1, 0), 1800)


def cargar_cita(cita_id) -> Cita:
    cita = Cita.objects.select_related(*_RELACIONES_CITA).filter(pk=cita_id).first()
    if cita is None:
        raise CitaNoEncontrada()
    return cita


def enlace_de_cita(cita_id):
    return EnlaceVideoconferencia.objects.filter(cita_id=cita_id).first()


def construir_enlace_acceso(enlace) -> str:
    base = getattr(settings, "TELEMEDICINA_FRONTEND_URL", "http://localhost:5173").rstrip("/")
    return f"{base}/teleconsulta/acceso/{tokens.firmar_acceso(enlace.cita_id, enlace.token_sesion_hash)}"


def construir_enlace_encuesta(encuesta) -> str:
    base = getattr(settings, "TELEMEDICINA_FRONTEND_URL", "http://localhost:5173").rstrip("/")
    return f"{base}/encuesta/{tokens.firmar_encuesta(encuesta.pk)}"


def _utilizable(enlace) -> bool:
    return bool(
        enlace
        and enlace.estado_aprovisionamiento == K.APROV_LISTO
        and enlace.url_enlace_meet
        and enlace.token_sesion_hash
    )


def enlace_acceso_para_notificacion(cita):
    enlace = enlace_de_cita(cita.pk)
    if _utilizable(enlace):
        return construir_enlace_acceso(enlace)
    return None


def encuesta_pendiente_de_envio(cita):
    encuesta = EncuestaSatisfaccion.objects.filter(cita=cita).first()
    if encuesta and not encuesta.respondida and not encuesta.vencida(rules.ahora()):
        return encuesta
    return None


def _enlace_utilizable_de(cita):
    enlace = enlace_de_cita(cita.pk)
    if not _utilizable(enlace):
        raise SalaNoDisponible()
    return enlace


# ═══════════════════════════ EDU-0019: aprovisionamiento ═══════════════════════════
def _bloquear_o_crear_enlace(cita) -> EnlaceVideoconferencia:
    """Debe invocarse dentro de transaction.atomic()."""
    qs = EnlaceVideoconferencia.all_objects.select_for_update()
    enlace = qs.filter(cita_id=cita.pk).first()
    if enlace is None:
        try:
            enlace = EnlaceVideoconferencia(
                cita=cita, estado_aprovisionamiento=K.APROV_PENDIENTE, intentos_aprovisionamiento=0
            )
            enlace.save()
        except IntegrityError:  # carrera con otro proceso
            enlace = qs.filter(cita_id=cita.pk).first()
    elif enlace.eliminacion_logica:
        enlace.eliminacion_logica = False
        enlace.save()
    return enlace


def _registrar_fallo(enlace_id, exc: Exception) -> None:
    transitorio = isinstance(exc, ProveedorTransitorioError)
    with transaction.atomic():
        enlace = EnlaceVideoconferencia.all_objects.select_for_update().get(pk=enlace_id)
        agotado = enlace.intentos_aprovisionamiento >= K.MAX_INTENTOS_PROVISION
        enlace.ultimo_error = str(exc)[:500]
        enlace.estado_aprovisionamiento = (
            K.APROV_PENDIENTE if (transitorio and not agotado) else K.APROV_FALLIDO
        )
        enlace.save()


def intentar_aprovisionamiento(
    cita, *, forzar=False, reiniciar_intentos=False, proveedor=None
) -> EnlaceVideoconferencia:
    """
    Un intento de aprovisionar la sala (F12 → F13). Levanta ProveedorTransitorioError /
    ProveedorPermanenteError tras registrar el fallo; NUNCA modifica la cita.
    La llamada externa se hace fuera de la transacción.
    """
    rules.exigir_virtual(cita)
    rules.exigir_estado(cita, K.ESTADOS_PROVISIONABLES)
    rules.exigir_sin_alerta_roja(cita)

    with transaction.atomic():
        enlace = _bloquear_o_crear_enlace(cita)
        if forzar or reiniciar_intentos:
            enlace.intentos_aprovisionamiento = 0
        if not forzar:
            if _utilizable(enlace):
                return enlace
            if enlace.url_enlace_meet:
                # Sala creada antes por PKG-02 (mock): se completan PIN y token sin tocar el proveedor.
                enlace.token_sesion_hash = enlace.token_sesion_hash or tokens.generar_hash_sesion(cita.pk)
                enlace.pin_acceso = enlace.pin_acceso or GoogleMeetService.generar_pin()
                enlace.estado_aprovisionamiento = K.APROV_LISTO
                enlace.ultimo_error = ""
                enlace.save()
                return enlace
            if enlace.intentos_aprovisionamiento >= K.MAX_INTENTOS_PROVISION:
                raise ProveedorPermanenteError("Se agotaron los reintentos de aprovisionamiento.")
        enlace.estado_aprovisionamiento = K.APROV_PENDIENTE
        enlace.intentos_aprovisionamiento += 1
        enlace.save()
        enlace_id = enlace.pk

    try:
        sala = (proveedor or obtener_proveedor()).crear_sala(cita)
    except ProveedorMeetError as exc:
        _registrar_fallo(enlace_id, exc)
        raise
    except Exception as exc:
        logger.exception("Error inesperado aprovisionando sala de la cita %s", cita.pk)
        _registrar_fallo(enlace_id, exc)
        raise ProveedorPermanenteError(str(exc)) from exc

    with transaction.atomic():
        enlace = EnlaceVideoconferencia.all_objects.select_for_update().get(pk=enlace_id)
        enlace.proveedor = sala.proveedor
        enlace.url_enlace_meet = sala.url
        enlace.codigo_sala = sala.codigo_sala
        enlace.pin_acceso = sala.pin_acceso
        enlace.token_sesion_hash = tokens.generar_hash_sesion(cita.pk)
        enlace.estado_aprovisionamiento = K.APROV_LISTO
        enlace.ultimo_error = ""
        if forzar:
            enlace.regenerado_veces += 1
        enlace.save()
        transaction.on_commit(
            lambda e=enlace, r=forzar: sala_aprovisionada.send(
                sender=EnlaceVideoconferencia, enlace=e, regenerada=r
            )
        )
    return enlace


def intentar_aprovisionamiento_por_id(cita_id, **kwargs):
    return intentar_aprovisionamiento(cargar_cita(cita_id), **kwargs)


def _encolar_reintento(cita_id, countdown: int | None = None) -> None:
    from .tasks import aprovisionar_sala_task

    def _enviar():
        try:
            aprovisionar_sala_task.apply_async(args=[str(cita_id)], countdown=countdown or 30)
        except Exception:  # broker caído: el estado PENDIENTE queda visible para reintento manual
            logger.exception("No se pudo encolar el reintento de sala para la cita %s", cita_id)

    transaction.on_commit(_enviar)


def aprovisionar_sala(cita, *, forzar=False, reiniciar_intentos=False, proveedor=None):
    """Envoltura tolerante a fallos: un error del proveedor nunca revierte la cita."""
    try:
        return intentar_aprovisionamiento(
            cita, forzar=forzar, reiniciar_intentos=reiniciar_intentos, proveedor=proveedor
        )
    except ProveedorTransitorioError:
        enlace = enlace_de_cita(cita.pk)
        if enlace is not None and enlace.estado_aprovisionamiento == K.APROV_PENDIENTE:
            _encolar_reintento(cita.pk, calcular_espera(enlace.intentos_aprovisionamiento))
        return enlace
    except ProveedorPermanenteError:
        return enlace_de_cita(cita.pk)


def aprovisionar_sala_por_id(cita_id, **kwargs):
    return aprovisionar_sala(cargar_cita(cita_id), **kwargs)


def regenerar_enlace(cita, usuario, motivo: str):
    """ILA-0053: reemisión por contingencia; invalida el token anterior y deja auditoría."""
    rules.exigir_virtual(cita)
    rules.exigir_estado(cita, K.ESTADOS_SESION)
    rules.exigir_sin_alerta_roja(cita)
    enlace = enlace_de_cita(cita.pk)
    if enlace is None:
        raise SalaNoDisponible("Aún no existe sala que regenerar; use aprovisionar-sala.")
    if enlace.fin_real is not None:
        raise SesionEstadoInvalido("La sesión ya finalizó; no se puede regenerar el enlace.")

    antes = {"codigo_sala": enlace.codigo_sala, "regenerado_veces": enlace.regenerado_veces}
    enlace = aprovisionar_sala(cita, forzar=True)
    with transaction.atomic():
        audit.registrar_evento(
            entidad="TB_ENLACES_VIDEOCONFERENCIA",
            id_registro=enlace.pk,
            operacion="STATE_CHG",
            antes=antes,
            despues={
                "evento": "ENLACE_REGENERADO_CONTINGENCIA",
                "motivo": motivo,
                "codigo_sala": enlace.codigo_sala,
                "regenerado_veces": enlace.regenerado_veces,
                "estado_aprovisionamiento": enlace.estado_aprovisionamiento,
            },
            usuario=usuario,
        )
    return enlace


# ═══════════════════════════ ILA-0049: sesión virtual ═══════════════════════════
def detalle_sala(cita, usuario, enlace=None) -> dict:
    enlace = enlace if enlace is not None else enlace_de_cita(cita.pk)
    momento = rules.ahora()
    ventana = rules.estado_ventana(cita, momento)
    alerta = rules.hay_alerta_roja(cita)
    consentimiento = rules.consentimiento_teleconsulta_vigente(cita)
    listo = _utilizable(enlace)
    puede_unirse = (
        listo and ventana["abierta"] and not alerta and consentimiento
        and cita.estado_cita in K.ESTADOS_SESION
    )
    rol = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    es_familia = rol == K.ROL_APODERADO
    mostrar = listo and not alerta and (not es_familia or puede_unirse)

    duracion = None
    if enlace and enlace.inicio_real and enlace.fin_real:
        duracion = max(0, round((enlace.fin_real - enlace.inicio_real).total_seconds() / 60))

    return {
        "cita_id": cita.pk,
        "codigo_cita": cita.codigo_cita,
        "modalidad": cita.modalidad,
        "estado_cita": cita.estado_cita,
        "especialista": _nombre(cita.especialista.persona),
        "especialidad": cita.especialista.especialidad.nombre,
        "paciente": _nombre(cita.paciente.persona),
        "sala": {
            "estado_aprovisionamiento": enlace.estado_aprovisionamiento if enlace else None,
            "url_enlace_meet": enlace.url_enlace_meet if mostrar else None,
            "codigo_sala": enlace.codigo_sala if mostrar else None,
            "pin_acceso": enlace.pin_acceso if mostrar else None,
            "inicio_real": enlace.inicio_real if enlace else None,
            "fin_real": enlace.fin_real if enlace else None,
            "duracion_min": duracion,
            "regenerado_veces": enlace.regenerado_veces if enlace else 0,
        },
        "ventana": ventana,
        "bloqueos": {"alerta_roja": alerta, "sin_consentimiento": not consentimiento},
        "puede_unirse": bool(puede_unirse),
        "enlace_acceso_apoderado": construir_enlace_acceso(enlace) if (listo and not es_familia) else None,
    }


def iniciar_sesion(cita, usuario) -> dict:
    rules.exigir_virtual(cita)
    rules.exigir_estado(cita, K.ESTADOS_SESION)
    rules.exigir_sin_alerta_roja(cita)
    rules.exigir_consentimiento(cita)
    _enlace_utilizable_de(cita)
    rules.exigir_ventana(cita)

    try:
        with transaction.atomic():
            # Orden canónico: 1° TB_HORARIOS → 2° TB_CITAS → 3° TB_HISTORIAL_CITAS
            Horario.objects.select_for_update(nowait=True).get(pk=cita.horario_id)
            bloqueada = Cita.objects.select_for_update(nowait=True).get(pk=cita.pk)
            enlace = EnlaceVideoconferencia.objects.select_for_update().get(cita_id=cita.pk)

            if enlace.fin_real is not None:
                raise SesionEstadoInvalido("La sesión ya fue finalizada.")
            if bloqueada.estado_cita == K.CITA_EN_ATENCION and enlace.inicio_real is not None:
                cita = bloqueada  # idempotente
            else:
                if bloqueada.estado_cita != K.CITA_CONFIRMADA:
                    raise EstadoCitaInvalido(extra={"estado_actual": bloqueada.estado_cita})
                cita = citas_services.transicionar_estado(
                    id_cita=bloqueada.pk,
                    nuevo_estado=K.CITA_EN_ATENCION,
                    usuario=usuario,
                    motivo="Inicio de teleconsulta por el especialista",
                )
                enlace.inicio_real = rules.ahora()
                enlace.save()
    except OperationalError as exc:
        raise RecursoOcupado() from exc

    return {"cita_id": cita.pk, "estado_cita": cita.estado_cita, "inicio_real": enlace.inicio_real}


def finalizar_sesion(cita, usuario) -> dict:
    rules.exigir_virtual(cita)
    with transaction.atomic():
        enlace = EnlaceVideoconferencia.objects.select_for_update().filter(cita_id=cita.pk).first()
        if enlace is None or enlace.inicio_real is None:
            raise SesionEstadoInvalido("La sesión aún no se inició.")
        if enlace.fin_real is not None:
            raise SesionEstadoInvalido("La sesión ya fue finalizada.")
        enlace.fin_real = rules.ahora()
        enlace.save()
    duracion = max(0, round((enlace.fin_real - enlace.inicio_real).total_seconds() / 60))
    return {
        "cita_id": cita.pk,
        "inicio_real": enlace.inicio_real,
        "fin_real": enlace.fin_real,
        "duracion_min": duracion,
        "habilita_evolucion": True,  # PKG-03: abrir MDL_EVOLUCION_SESION_001
    }


def resolver_acceso_publico(token: str) -> dict:
    """GET acceso-publico/{token}/: valida firma, ventana, alerta roja y consentimiento."""
    datos = tokens.leer_acceso(token)
    if datos is None:
        raise TokenInvalido()
    cita = Cita.objects.select_related(*_RELACIONES_CITA).filter(pk=datos["c"]).first()
    enlace = enlace_de_cita(datos["c"]) if cita else None
    if cita is None or enlace is None or not tokens.hash_coincide(enlace.token_sesion_hash, datos["h"]):
        raise TokenInvalido()  # incluye tokens invalidados por regeneración

    rules.exigir_virtual(cita)
    rules.exigir_estado(cita, K.ESTADOS_SESION)
    rules.exigir_sin_alerta_roja(cita)
    rules.exigir_consentimiento(cita)
    if not _utilizable(enlace):
        raise SalaNoDisponible()
    ventana = rules.exigir_ventana(cita)

    audit.registrar_evento(
        entidad="TB_ENLACES_VIDEOCONFERENCIA",
        id_registro=enlace.pk,
        operacion="STATE_CHG",
        antes=None,
        despues={"evento": "INGRESO_APODERADO_SALA"},
        usuario=None,
    )
    return {
        "redirect_url": enlace.url_enlace_meet,
        "codigo_sala": enlace.codigo_sala,
        "pin_acceso": enlace.pin_acceso,
        "especialista": _nombre(cita.especialista.persona),
        "especialidad": cita.especialista.especialidad.nombre,
        "ventana": ventana,
    }


# ═══════════════════════════ EDU-0036: encuestas ═══════════════════════════
def programar_encuesta(cita_id):
    """
    ILA-0102: al pasar a ATENDIDA crea la encuesta (1:1, idempotente) y las notificaciones
    con el enlace firmado. Devuelve (encuesta | None, creada).
    """
    cita = Cita.objects.select_related(*_RELACIONES_CITA).filter(pk=cita_id).first()
    if cita is None or cita.estado_cita != K.CITA_ATENDIDA:
        return None, False
    apoderado = cita.paciente.apoderado
    if apoderado is None or not apoderado.esta_activo:
        logger.warning("Cita %s sin apoderado activo: no se programa encuesta.", cita_id)
        return None, False

    with transaction.atomic():
        encuesta, creada = EncuestaSatisfaccion.all_objects.get_or_create(
            cita=cita,
            defaults={
                "paciente": cita.paciente,
                "apoderado": apoderado,
                "especialista": cita.especialista,
            },
        )
        if encuesta.eliminacion_logica:
            return None, False
        if creada:
            persona = apoderado.persona
            destinos = []
            if persona.telefono:
                canal = "SMS" if settings.CITAS_CANAL_TELEFONO == "SMS" else K.CANAL_WHATSAPP
                destinos.append((canal, persona.telefono))
            if persona.email:
                destinos.append((K.CANAL_EMAIL, persona.email))
            for canal, destino in destinos:
                NotificacionCita.objects.create(
                    cita=cita,
                    canal=canal,
                    tipo_evento=K.TIPO_EVENTO_ENCUESTA,
                    destinatario=destino,
                    fecha_programada=rules.ahora(),
                )
            transaction.on_commit(
                lambda e=encuesta: encuesta_programada.send(
                    sender=EncuestaSatisfaccion, encuesta=e, enlace=construir_enlace_encuesta(e)
                )
            )
    return encuesta, creada


def _encuesta_desde_token(token: str, *, bloquear=False) -> EncuestaSatisfaccion:
    id_encuesta = tokens.leer_encuesta(token)
    if id_encuesta is None:
        raise TokenInvalido()
    qs = EncuestaSatisfaccion.objects.select_related(
        "cita__horario", "especialista__persona", "especialista__especialidad"
    )
    if bloquear:
        qs = qs.select_for_update(of=("self",))
    try:
        encuesta = qs.filter(pk=id_encuesta).first()
    except (ValueError, Exception) as exc:  # UUID mal formado dentro de un token válido
        raise TokenInvalido() from exc
    if encuesta is None:
        raise TokenInvalido()
    return encuesta


def _exigir_encuesta_abierta(encuesta) -> None:
    if encuesta.respondida:
        raise EncuestaYaRespondida()
    if encuesta.vencida(rules.ahora()):
        raise EncuestaExpirada()


def validar_token_encuesta(token: str) -> dict:
    encuesta = _encuesta_desde_token(token)
    _exigir_encuesta_abierta(encuesta)
    return {
        "valida": True,
        "especialidad": encuesta.especialista.especialidad.nombre,
        "fecha_atencion": encuesta.cita.horario.fecha,
        "especialista": _nombre(encuesta.especialista.persona),
        "vence_en": encuesta.fecha_vencimiento,
    }


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def responder_encuesta(token: str, *, puntuacion_atencion: int, puntuacion_plataforma: int, comentario: str = ""):
    with transaction.atomic():
        encuesta = _encuesta_desde_token(token, bloquear=True)
        _exigir_encuesta_abierta(encuesta)
        encuesta.puntuacion_atencion = puntuacion_atencion
        encuesta.puntuacion_plataforma = puntuacion_plataforma
        encuesta.comentario = _CONTROL.sub("", comentario or "").strip()[: K.MAX_COMENTARIO]
        encuesta.alerta_calidad = (
            puntuacion_atencion <= K.UMBRAL_ALERTA_CALIDAD
            or puntuacion_plataforma <= K.UMBRAL_ALERTA_CALIDAD
        )
        encuesta.fecha_respuesta = rules.ahora()
        encuesta.save()
        if encuesta.alerta_calidad:
            _notificar_baja_calificacion(encuesta)
    return encuesta


def _notificar_baja_calificacion(encuesta) -> int:
    """
    Notificación interna de calidad. El rol 'Administrador Clínico' de la especificación se
    resuelve como Gerente General + Admin del área de la especialidad.
    """
    area = encuesta.especialista.especialidad.area_clinica
    roles = {K.ROL_GERENTE} | {r for r, areas in K.AREAS_POR_ADMIN.items() if area in areas}
    correos = set(
        Usuario.objects.filter(rol__nombre_rol__in=roles, activo=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )
    if not correos:
        logger.warning("Alerta de calidad sin destinatarios (encuesta %s).", encuesta.pk)
    for correo in sorted(correos):
        NotificacionCita.objects.create(
            cita=encuesta.cita,
            canal=K.CANAL_EMAIL,
            tipo_evento=K.TIPO_EVENTO_ALERTA_CALIDAD,
            destinatario=correo,
            fecha_programada=rules.ahora(),
        )
    return len(correos)


def _redondear(valor):
    return None if valor is None else round(float(valor), 2)


def metricas_calidad(usuario, *, especialidad=None, especialista=None, desde=None, hasta=None,
                     solo_alertas=False, page=1, page_size=25) -> dict:
    """ILA-0104: KPIs CSAT, tasa de respuesta y comentarios (sin datos identificables del paciente)."""
    qs = EncuestaSatisfaccion.objects.select_related(
        "especialista__persona", "especialista__especialidad", "cita__horario"
    )
    rol = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    if rol in K.AREAS_POR_ADMIN:
        qs = qs.filter(especialista__especialidad__area_clinica__in=K.AREAS_POR_ADMIN[rol])
    if especialidad:
        qs = qs.filter(especialista__especialidad_id=especialidad)
    if especialista:
        qs = qs.filter(especialista_id=especialista)
    if desde:
        qs = qs.filter(fecha_envio__date__gte=desde)
    if hasta:
        qs = qs.filter(fecha_envio__date__lte=hasta)

    respondidas = qs.filter(fecha_respuesta__isnull=False)
    global_ = respondidas.aggregate(a=Avg("puntuacion_atencion"), p=Avg("puntuacion_plataforma"))
    enviadas = qs.count()
    n_resp = respondidas.count()
    n_alertas = respondidas.filter(alerta_calidad=True).count()

    def _agrupar(campos):
        filas = (
            qs.values(*campos)
            .annotate(
                enviadas=Count("pk"),
                respondidas=Count("fecha_respuesta"),
                prom_atencion=Avg("puntuacion_atencion"),
                prom_plataforma=Avg("puntuacion_plataforma"),
                alertas=Count("pk", filter=Q(alerta_calidad=True)),
            )
            .order_by(*campos)
        )
        return [
            {**f, "prom_atencion": _redondear(f["prom_atencion"]), "prom_plataforma": _redondear(f["prom_plataforma"])}
            for f in filas
        ]

    comentarios_qs = respondidas.exclude(comentario="")
    if solo_alertas:
        comentarios_qs = comentarios_qs.filter(alerta_calidad=True)
    comentarios_qs = comentarios_qs.order_by("-fecha_respuesta")
    total_comentarios = comentarios_qs.count()
    inicio = (page - 1) * page_size
    comentarios = [
        {
            "id_encuesta": e.pk,
            "fecha_respuesta": e.fecha_respuesta,
            "especialidad": e.especialista.especialidad.nombre,
            "especialista": _nombre(e.especialista.persona),
            "puntuacion_atencion": e.puntuacion_atencion,
            "puntuacion_plataforma": e.puntuacion_plataforma,
            "comentario": e.comentario,
            "alerta_calidad": e.alerta_calidad,  # badge rojo si ≤ 2
        }
        for e in comentarios_qs[inicio : inicio + page_size]
    ]
    return {
        "kpis": {
            "csat_atencion": _redondear(global_["a"]),
            "csat_plataforma": _redondear(global_["p"]),
            "encuestas_enviadas": enviadas,
            "encuestas_respondidas": n_resp,
            "tasa_respuesta_pct": round(n_resp * 100 / enviadas, 1) if enviadas else 0.0,
            "alertas_calidad": n_alertas,
        },
        "por_especialidad": _agrupar(["especialista__especialidad__nombre"]),
        "por_especialista": _agrupar(
            ["especialista_id", "especialista__persona__nombres", "especialista__persona__apellidos"]
        ),
        "comentarios": {"total": total_comentarios, "page": page, "page_size": page_size, "resultados": comentarios},
    }
