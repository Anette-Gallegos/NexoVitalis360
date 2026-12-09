from rest_framework.exceptions import APIException


class FinanzasError(APIException):
    """Error de negocio con el formato {codigo, detalle, extra} que entiende el frontend."""

    status_code = 400
    default_code = "FINANZAS_ERROR"

    def __init__(self, codigo: str, detalle: str, *, status_code: int | None = None, extra=None):
        if status_code:
            self.status_code = status_code
        self.codigo = codigo
        self.detail = {"codigo": codigo, "detalle": detalle, "extra": extra or {}}

    def __str__(self):
        return f"{self.codigo}: {self.detail['detalle']}"


class SunatNoDisponibleError(Exception):
    """Fallo de comunicación con PSE/OSE (timeout, 5xx). Es reintentable."""


class LiquidacionInmutableError(Exception):
    """Una liquidación PAGADA no admite cambios."""
