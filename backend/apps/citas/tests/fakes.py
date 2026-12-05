import threading
import time
from types import SimpleNamespace
from uuid import uuid4

from apps.citas.exceptions import ConflictoConcurrenciaError


class FakeRedis:
    """
    Subconjunto de redis-py que usa citas.locks: set(nx, ex), get, ttl, eval (compare-and-delete).
    Thread-safe. `expirar_todo()` simula la expiración del TTL sin dormir.
    """

    def __init__(self):
        self._data: dict[str, tuple[bytes, float | None]] = {}
        self._mutex = threading.Lock()
        self.ex_usados: list[int | None] = []

    def _purgar(self, clave):
        item = self._data.get(clave)
        if item and item[1] is not None and item[1] <= time.monotonic():
            del self._data[clave]

    def set(self, clave, valor, nx=False, ex=None):
        with self._mutex:
            self._purgar(clave)
            if nx and clave in self._data:
                return None
            self._data[clave] = (str(valor).encode(), time.monotonic() + ex if ex else None)
            self.ex_usados.append(ex)
            return True

    def get(self, clave):
        with self._mutex:
            self._purgar(clave)
            item = self._data.get(clave)
            return item[0] if item else None

    def ttl(self, clave):
        with self._mutex:
            self._purgar(clave)
            item = self._data.get(clave)
            if item is None:
                return -2
            if item[1] is None:
                return -1
            return int(round(item[1] - time.monotonic()))

    def eval(self, script, numkeys, *args):
        clave, esperado = args[0], str(args[1]).encode()
        with self._mutex:
            self._purgar(clave)
            item = self._data.get(clave)
            if item and item[0] == esperado:
                del self._data[clave]
                return 1
            return 0

    def expirar_todo(self):
        with self._mutex:
            self._data.clear()


class PaquetesFake:
    """Sustituye a integraciones.PaquetesSesiones (PKG-05 aún no existe)."""

    def __init__(self, sesiones: int = 10):
        self.paquete = SimpleNamespace(pk=uuid4(), sesiones_restantes=sesiones, estado="ACTIVO")
        self.disponible = True
        self.descuentos: list = []

    def obtener_paquete_activo(self, paciente_id, especialidad_id, id_paquete=None, bloquear=False):
        if not self.disponible or self.paquete.sesiones_restantes <= 0:
            return None
        if id_paquete and str(id_paquete) != str(self.paquete.pk):
            return None
        return self.paquete

    def descontar_sesion(self, id_paquete):
        if self.paquete.sesiones_restantes <= 0:
            raise ConflictoConcurrenciaError(
                "El paquete no tiene sesiones disponibles para descontar.", codigo="PAQUETE_AGOTADO"
            )
        self.paquete.sesiones_restantes -= 1
        if self.paquete.sesiones_restantes == 0:
            self.paquete.estado = "AGOTADO"
        self.descuentos.append(id_paquete)
