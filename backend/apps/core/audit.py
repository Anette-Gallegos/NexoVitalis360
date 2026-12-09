"""
Núcleo de auditoría forense.

- Contexto por petición (usuario + IP) vía contextvars.
- Snapshots JSON de instancias y enmascarado de campos sensibles.
- Registro append-only en TB_AUDITORIA_LOGS.
"""
import json
from ipaddress import ip_address
from contextvars import ContextVar

from django.apps import apps
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder

CAMPOS_SENSIBLES = frozenset(
    {"password", "password_hash", "token", "token_sesion_hash", "pin_acceso", "jwt_version", "url_enlace_meet"}
)
MASCARA = "***"
MASCARA_CAMBIO = "***[MODIFICADO]"

_contexto: ContextVar[dict | None] = ContextVar("audit_ctx", default=None)


# ── Contexto de petición ──
def iniciar_contexto(ip: str | None = None, usuario=None):
    return _contexto.set({"ip": ip, "usuario": usuario})


def finalizar_contexto(token) -> None:
    _contexto.reset(token)


def asignar_usuario(usuario) -> None:
    ctx = _contexto.get()
    if ctx is not None:
        ctx["usuario"] = usuario


def obtener_ip_cliente(request) -> str | None:
    """X-Forwarded-For (primer salto) o REMOTE_ADDR.

    Solo confiar en X-Forwarded-For si hay un proxy inverso propio delante.
    """
    reenviado = request.META.get("HTTP_X_FORWARDED_FOR")
    origen = request.META.get("REMOTE_ADDR")
    if reenviado and origen in settings.AUDITORIA_PROXIES_CONFIABLES:
        origen = reenviado.rsplit(",", 1)[-1].strip()
    try:
        return str(ip_address(origen))
    except ValueError:
        return None


# ── Snapshots ──
def snapshot(instancia) -> dict:
    datos = {
        campo.name: campo.value_from_object(instancia)
        for campo in instancia._meta.concrete_fields
    }
    return json.loads(json.dumps(datos, cls=DjangoJSONEncoder))


def _enmascarar(antes: dict | None, despues: dict | None):
    b = dict(antes) if antes is not None else None
    a = dict(despues) if despues is not None else None
    for campo in CAMPOS_SENSIBLES:
        if a is not None and campo in a:
            cambio = b is not None and b.get(campo) != a[campo]
            a[campo] = MASCARA_CAMBIO if cambio else MASCARA
        if b is not None and campo in b:
            b[campo] = MASCARA
    return b, a


def _detectar_operacion(antes, despues, campos_estado) -> str:
    if antes is None:
        return "INSERT"
    if not antes.get("eliminacion_logica") and despues.get("eliminacion_logica"):
        return "DELETE_LOGICO"
    if any(antes.get(c) != despues.get(c) for c in campos_estado):
        return "STATE_CHG"
    return "UPDATE"


# ── Registro ──
def registrar_evento(*, entidad, id_registro, operacion, antes, despues, usuario=None):
    """Inserta una fila en TB_AUDITORIA_LOGS. Debe invocarse dentro de transaction.atomic()."""
    AuditoriaLog = apps.get_model("core", "AuditoriaLog")
    Usuario = apps.get_model("core", "Usuario")

    ctx = _contexto.get() or {}
    responsable = usuario if usuario is not None else ctx.get("usuario")
    if not isinstance(responsable, Usuario):
        responsable = None

    return AuditoriaLog.objects.create(
        usuario_responsable=responsable,
        entidad_auditada=entidad,
        id_registro_afectado=id_registro,
        operacion=operacion,
        payload_before=antes,
        payload_after=despues,
        ip_origen=ctx.get("ip"),
    )


def registrar_cambio(instancia, antes_raw, despues_raw, campos_estado=()):
    """Compara snapshots, enmascara datos sensibles y registra si hubo cambios."""
    if antes_raw is not None and antes_raw == despues_raw:
        return None
    operacion = _detectar_operacion(antes_raw, despues_raw, campos_estado)
    antes, despues = _enmascarar(antes_raw, despues_raw)
    return registrar_evento(
        entidad=instancia._meta.db_table,
        id_registro=instancia.pk,
        operacion=operacion,
        antes=antes,
        despues=despues,
    )
