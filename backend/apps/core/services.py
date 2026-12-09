import time

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from . import audit
from .authentication import PREFIJO_BLACKLIST
from .models import RolPermiso, Usuario

MAX_INTENTOS = 5
BLOQUEO_SEGUNDOS = 15 * 60
TTL_PERMISOS = 60 * 60


class CredencialesInvalidas(Exception):
    pass


class CuentaSuspendida(Exception):
    pass


class CuentaBloqueada(Exception):
    def __init__(self, retry_after: int):
        super().__init__("Cuenta bloqueada temporalmente.")
        self.retry_after = retry_after


def _clave_fallos(username: str) -> str:
    return f"auth:fallos:{username.lower()}"


def _clave_bloqueo(username: str) -> str:
    return f"auth:bloqueo:{username.lower()}"


def _registrar_fallo(username: str, usuario: Usuario | None) -> None:
    clave = _clave_fallos(username)
    cache.add(clave, 0, BLOQUEO_SEGUNDOS)
    try:
        intentos = cache.incr(clave)
    except ValueError:
        cache.set(clave, 1, BLOQUEO_SEGUNDOS)
        intentos = 1

    bloquear = intentos >= MAX_INTENTOS
    if bloquear:
        cache.set(_clave_bloqueo(username), 1, BLOQUEO_SEGUNDOS)
        cache.delete(clave)

    if usuario is not None:
        audit.registrar_evento(
            entidad="TB_USUARIOS",
            id_registro=usuario.pk,
            operacion="STATE_CHG",
            antes=None,
            despues={
                "evento": "LOGIN_BLOQUEADO" if bloquear else "LOGIN_FALLIDO",
                "username": usuario.username,
                "intentos_consecutivos": intentos,
            },
            usuario=usuario,
        )


def autenticar(username: str, password: str) -> Usuario:
    clave_bloqueo = _clave_bloqueo(username)
    if cache.get(clave_bloqueo):
        raise CuentaBloqueada(getattr(cache, "ttl", lambda key: None)(clave_bloqueo) or BLOQUEO_SEGUNDOS)

    usuario = Usuario.objects.select_related("rol").filter(username=username).first()
    if usuario is None:
        make_password(password)  # iguala tiempos de respuesta
        _registrar_fallo(username, None)
        raise CredencialesInvalidas()

    if not usuario.check_password(password):
        _registrar_fallo(username, usuario)
        raise CredencialesInvalidas()

    if not usuario.activo:
        raise CuentaSuspendida()

    cache.delete(_clave_fallos(username))
    audit.asignar_usuario(usuario)
    usuario.last_login = timezone.now()
    usuario.save(update_fields=["last_login"])
    return usuario


def _inyectar_claims(token, usuario: Usuario):
    token["version"] = usuario.jwt_version
    token["rol"] = usuario.rol.nombre_rol
    token["nivel"] = usuario.rol.nivel_acceso
    return token


def emitir_tokens(usuario: Usuario) -> dict:
    refresh = _inyectar_claims(RefreshToken.for_user(usuario), usuario)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def renovar_access(refresh: RefreshToken, usuario: Usuario) -> str:
    return str(_inyectar_claims(refresh.access_token, usuario))


def revocar_token(token) -> None:
    ttl = max(int(token["exp"] - time.time()), 1)
    cache.set(f"{PREFIJO_BLACKLIST}{token['jti']}", 1, ttl)


def token_revocado(jti: str) -> bool:
    return bool(cache.get(f"{PREFIJO_BLACKLIST}{jti}"))


def permisos_de_rol(id_rol) -> list[str]:
    clave = f"permisos:rol:{id_rol}"
    permisos = cache.get(clave)
    if permisos is None:
        permisos = sorted(
            RolPermiso.objects.filter(rol_id=id_rol, permiso__eliminacion_logica=False)
            .values_list("permiso__codigo_permiso", flat=True)
        )
        cache.set(clave, permisos, TTL_PERMISOS)
    return permisos