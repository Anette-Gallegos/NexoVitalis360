import logging

from django_redis import get_redis_connection
from redis.exceptions import RedisError

from . import constants as C
from .exceptions import ServicioNoDisponibleError

logger = logging.getLogger(__name__)

# Compare-and-delete atómico: solo el propietario libera su lock
_LUA_LIBERAR = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
else
    return 0
end
"""

NUEVO = "NUEVO"
PROPIO = "PROPIO"


def _clave(id_horario) -> str:
    return f"{C.LOCK_PREFIJO}{id_horario}"


def _conn():
    return get_redis_connection("default")


class SlotLock:
    """Lock distribuido `lock:horario:{id}` con TTL 600s (pre-reserva de UI)."""

    @classmethod
    def adquirir(cls, id_horario, id_usuario) -> bool:
        try:
            return bool(
                _conn().set(_clave(id_horario), str(id_usuario), nx=True, ex=C.LOCK_TTL_SEGUNDOS)
            )
        except RedisError as exc:
            raise ServicioNoDisponibleError(
                "Redis no disponible: no se puede bloquear la franja.", codigo="REDIS_NO_DISPONIBLE"
            ) from exc

    @classmethod
    def propietario(cls, id_horario) -> str | None:
        try:
            valor = _conn().get(_clave(id_horario))
        except RedisError as exc:
            raise ServicioNoDisponibleError(
                "Redis no disponible: no se puede consultar el bloqueo.", codigo="REDIS_NO_DISPONIBLE"
            ) from exc
        if valor is None:
            return None
        return valor.decode() if isinstance(valor, bytes) else str(valor)

    @classmethod
    def asegurar(cls, id_horario, id_usuario) -> str | None:
        """
        Devuelve NUEVO (lo adquirí ahora), PROPIO (ya era mío) o None (lo tiene otro).
        """
        if cls.adquirir(id_horario, id_usuario):
            return NUEVO
        if cls.propietario(id_horario) == str(id_usuario):
            return PROPIO
        return None

    @classmethod
    def ttl(cls, id_horario) -> int:
        try:
            ttl = _conn().ttl(_clave(id_horario))
        except RedisError:
            return 0
        return max(int(ttl), 0)

    @classmethod
    def liberar(cls, id_horario, id_usuario) -> None:
        """Best-effort: un fallo de Redis no debe romper la operación de negocio."""
        try:
            _conn().eval(_LUA_LIBERAR, 1, _clave(id_horario), str(id_usuario))
        except RedisError:
            logger.warning("No se pudo liberar lock del horario %s", id_horario, exc_info=True)
