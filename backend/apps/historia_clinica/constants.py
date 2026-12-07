"""Constantes del PKG-03 (Historia Clínica Digital y Terapias)."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import models

TZ_LIMA = ZoneInfo("America/Lima")

# EDU-0032 / ILA-0049: ventana máxima de edición de una evolución en borrador.
VENTANA_EDICION_HORAS = 72
VENTANA_EDICION = timedelta(hours=VENTANA_EDICION_HORAS)

MAX_DOCUMENTO_BYTES = 15 * 1024 * 1024
LOCK_EXPEDIENTE_KEY = 7_300_001  # pg_advisory_xact_lock para el correlativo HC-YYYY-XXXX

# ── Roles (deben coincidir con seed_inicial) ──
ROL_GERENTE = "Gerente General"
ROL_ADMIN_MEDICINA = "Admin Medicina"
ROL_ADMIN_NUTRICION = "Admin Nutrición"
ROL_ADMIN_PSICOLOGIA = "Admin Psicología"
ROL_SECRETARIA = "Administrador/Secretaria"
ROL_ESPECIALISTA = "Especialista Clínico"
ROL_APODERADO = "Apoderado/Paciente"

# ── Áreas clínicas (TB_ESPECIALIDADES.area_clinica) ──
AREA_MEDICINA = "MEDICINA"
AREA_PSICOLOGIA = "PSICOLOGIA"
AREA_NUTRICION = "NUTRICION"
AREA_LENGUAJE = "LENGUAJE"
AREA_ESTIMULACION = "ESTIMULACION"

# Áreas que puede supervisar (solo lectura) cada administrador de área.
# Ajustar si LENGUAJE / ESTIMULACION deben colgar de otro administrador.
AREAS_POR_ADMIN = {
    ROL_ADMIN_MEDICINA: frozenset({AREA_MEDICINA}),
    ROL_ADMIN_NUTRICION: frozenset({AREA_NUTRICION}),
    ROL_ADMIN_PSICOLOGIA: frozenset({AREA_PSICOLOGIA}),
}

ROLES_GESTION = frozenset({ROL_GERENTE, ROL_SECRETARIA, *AREAS_POR_ADMIN})
ROLES_HC = ROLES_GESTION | {ROL_ESPECIALISTA}  # Apoderado/Paciente queda fuera

# ── Estados de TB_CITAS usados por este paquete ──
CITA_EN_ATENCION = "EN_ATENCION"
CITA_ATENDIDA = "ATENDIDA"
ESTADOS_CITA_VINCULABLES = (CITA_EN_ATENCION, CITA_ATENDIDA)
ESTADOS_CITA_SIN_RELACION = ("CANCELADA", "REPROGRAMADA")


class TipoDiagnostico(models.TextChoices):
    PRESUNTIVO = "PRESUNTIVO", "Presuntivo"
    DEFINITIVO = "DEFINITIVO", "Definitivo"
    REPETIDO = "REPETIDO", "Repetido"


class SistemaCodificacion(models.TextChoices):
    CIE10 = "CIE10", "CIE-10"
    DSM5 = "DSM5", "DSM-5"


class TipoDocumento(models.TextChoices):
    LABORATORIO = "LABORATORIO", "Laboratorio"
    IMAGEN = "IMAGEN", "Imagen"
    INFORME_ESCOLAR = "INFORME_ESCOLAR", "Informe escolar"
    INFORME_TERAPIA = "INFORME_TERAPIA", "Informe de terapia"


class Urgencia(models.TextChoices):
    RUTINA = "RUTINA", "Rutina"
    PRIORITARIA = "PRIORITARIA", "Prioritaria"


class EstadoDerivacion(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    VALIDADA = "VALIDADA", "Validada"
    ATENDIDA = "ATENDIDA", "Atendida"
    RECHAZADA = "RECHAZADA", "Rechazada"


TRANSICIONES_DERIVACION = {
    EstadoDerivacion.PENDIENTE: {EstadoDerivacion.VALIDADA, EstadoDerivacion.RECHAZADA},
    EstadoDerivacion.VALIDADA: {EstadoDerivacion.ATENDIDA, EstadoDerivacion.RECHAZADA},
    EstadoDerivacion.ATENDIDA: set(),
    EstadoDerivacion.RECHAZADA: set(),
}
