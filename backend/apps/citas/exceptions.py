from rest_framework import status
from rest_framework.exceptions import APIException


class _ErrorNegocioBase(APIException):
    """Todos los valores del detalle son str/list[str] (DRF serializa a texto)."""

    def __init__(self, mensaje: str, codigo: str | None = None, **extra):
        detalle = {"codigo": codigo or self.default_code, "detalle": mensaje}
        detalle.update(extra)
        super().__init__(detail=detalle)


class ReglaNegocioError(_ErrorNegocioBase):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "REGLA_NEGOCIO"


class ConflictoConcurrenciaError(_ErrorNegocioBase):
    status_code = status.HTTP_409_CONFLICT
    default_code = "CONFLICTO_CONCURRENCIA"


class TransicionInvalidaError(_ErrorNegocioBase):
    status_code = status.HTTP_409_CONFLICT
    default_code = "TRANSICION_INVALIDA"


class ServicioNoDisponibleError(_ErrorNegocioBase):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "SERVICIO_NO_DISPONIBLE"
