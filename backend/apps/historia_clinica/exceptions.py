"""Errores de negocio con el formato {codigo, detalle, extra} que ya entiende el frontend."""
from rest_framework.exceptions import APIException


class ErrorNegocio(APIException):
    status_code = 409
    default_code = "error_negocio"

    def __init__(self, codigo: str, detalle: str, *, http_status: int | None = None, extra: dict | None = None):
        if http_status is not None:
            self.status_code = http_status
        self.codigo = codigo
        self.detail = {"codigo": codigo, "detalle": detalle, "extra": extra or {}}


class EvolucionInmutableError(Exception):
    """Última barrera a nivel de modelo: se intentó mutar una evolución firmada y cerrada."""


def invalido(codigo, detalle, extra=None):
    return ErrorNegocio(codigo, detalle, http_status=400, extra=extra)


def prohibido(codigo, detalle, extra=None):
    return ErrorNegocio(codigo, detalle, http_status=403, extra=extra)


def no_encontrado(codigo, detalle):
    return ErrorNegocio(codigo, detalle, http_status=404)


def conflicto(codigo, detalle, extra=None):
    return ErrorNegocio(codigo, detalle, http_status=409, extra=extra)
