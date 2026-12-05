from rest_framework.exceptions import APIException


class _ErrorDominio(APIException):
    default_code = "error_dominio"

    def __init__(self, detalle: str, codigo: str | None = None, extra: dict | None = None):
        payload = {"codigo": codigo or self.default_code, "detalle": detalle}
        if extra:
            payload["extra"] = extra
        super().__init__(detail=payload)


class ReglaNegocioError(_ErrorDominio):
    """Violación de una regla de negocio (apoderado, transición de estado, etc.)."""

    status_code = 422
    default_code = "regla_negocio"


class ConflictoError(_ErrorDominio):
    """Duplicados (documento, nombres)."""

    status_code = 409
    default_code = "conflicto"


class AccionNoAutorizadaError(_ErrorDominio):
    """El rol no puede ejecutar la acción (p. ej. editar una alerta roja activa)."""

    status_code = 403
    default_code = "accion_no_autorizada"
