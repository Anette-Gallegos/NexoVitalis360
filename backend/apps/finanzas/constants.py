from decimal import ROUND_HALF_UP, Decimal

from django.db import models

from apps.citas.constants import TZ_LIMA  # noqa: F401  (re-export)

# ── Roles (deben coincidir con seed_inicial) ──
ROL_GERENTE = "Gerente General"
ROL_ADMIN_MEDICINA = "Admin Medicina"
ROL_ADMIN_NUTRICION = "Admin Nutrición"
ROL_ADMIN_PSICOLOGIA = "Admin Psicología"
ROL_SECRETARIA = "Administrador/Secretaria"  # hace de "Administrador/Caja"
ROL_ESPECIALISTA = "Especialista Clínico"
ROL_APODERADO = "Apoderado/Paciente"

ROLES_ADMIN_AREA = (ROL_ADMIN_MEDICINA, ROL_ADMIN_NUTRICION, ROL_ADMIN_PSICOLOGIA)
ROLES_CAJA = (ROL_GERENTE, ROL_SECRETARIA)
ROLES_GESTION = (ROL_GERENTE, *ROLES_ADMIN_AREA, ROL_SECRETARIA)
ROLES_HONORARIOS_GESTION = (ROL_GERENTE, *ROLES_ADMIN_AREA)

# Áreas clínicas que supervisa cada administrador de área (ajustar si el negocio cambia).
AREAS_POR_ADMIN = {
    ROL_ADMIN_MEDICINA: ["MEDICINA"],
    ROL_ADMIN_NUTRICION: ["NUTRICION"],
    ROL_ADMIN_PSICOLOGIA: ["PSICOLOGIA", "LENGUAJE", "ESTIMULACION"],
}

# ── Enumeraciones ──
class EstadoPaquete(models.TextChoices):
    ACTIVO = "ACTIVO"
    AGOTADO = "AGOTADO"
    VENCIDO = "VENCIDO"
    PENDIENTE_PAGO = "PENDIENTE_PAGO"  # extensión: paquete aún sin pago validado


class MedioPago(models.TextChoices):
    EFECTIVO = "EFECTIVO"
    TARJETA = "TARJETA"
    TRANSFERENCIA = "TRANSFERENCIA"
    YAPE_PLIN = "YAPE_PLIN"


MEDIOS_CON_VOUCHER = (MedioPago.TRANSFERENCIA, MedioPago.YAPE_PLIN)


class TipoComprobante(models.TextChoices):
    BOLETA = "BOLETA"
    FACTURA = "FACTURA"


class EstadoSunat(models.TextChoices):
    PENDIENTE = "PENDIENTE"
    EMITIDO = "EMITIDO"
    ACEPTADO = "ACEPTADO"
    RECHAZADO = "RECHAZADO"


class EstadoLiquidacion(models.TextChoices):
    CALCULADA = "CALCULADA"
    APROBADA = "APROBADA"
    PAGADA = "PAGADA"


# ── Parámetros tributarios / operativos ──
CENT = Decimal("0.01")
IGV_DIVISOR = Decimal("1.18")
SERIES = {TipoComprobante.BOLETA: "B001", TipoComprobante.FACTURA: "F001"}
VOUCHER_MAX_BYTES = 10 * 1024 * 1024
VIGENCIA_PAQUETE_DIAS_DEFAULT = 90


def q2(valor) -> Decimal:
    return Decimal(valor).quantize(CENT, rounding=ROUND_HALF_UP)
