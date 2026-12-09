from datetime import time
from zoneinfo import ZoneInfo

from django.db import models

TZ_LIMA = ZoneInfo("America/Lima")

# ───────────── Redis / concurrencia ─────────────
LOCK_TTL_SEGUNDOS = 600
LOCK_PREFIJO = "lock:horario:"

# ───────────── Reprogramación ─────────────
HORAS_MIN_REPROGRAMACION = 24
HORA_LIMITE_EXCEPCION = time(8, 0)  # hora local America/Lima
MIN_CARACTERES_MOTIVO_EXCEPCION = 15

# ───────────── Notificaciones ─────────────
REINTENTOS_NOTIFICACION_MINUTOS = (2, 10, 30)
MAX_INTENTOS_NOTIFICACION = 1 + len(REINTENTOS_NOTIFICACION_MINUTOS)


class EstadoCita(models.TextChoices):
    SOLICITADA = "SOLICITADA", "Solicitada"
    PENDIENTE = "PENDIENTE", "Pendiente"
    CONFIRMADA = "CONFIRMADA", "Confirmada"
    EN_ATENCION = "EN_ATENCION", "En atención"
    ATENDIDA = "ATENDIDA", "Atendida"
    CANCELADA = "CANCELADA", "Cancelada"
    REPROGRAMADA = "REPROGRAMADA", "Reprogramada"
    NO_ASISTIO = "NO_ASISTIO", "No asistió"


class Modalidad(models.TextChoices):
    PRESENCIAL = "PRESENCIAL", "Presencial"
    VIRTUAL = "VIRTUAL", "Virtual"
    DOMICILIO = "DOMICILIO", "Domicilio"


class EstadoSlot(models.TextChoices):
    LIBRE = "LIBRE", "Libre"
    RESERVADO_TEMP = "RESERVADO_TEMP", "Reservado temporalmente"
    OCUPADO = "OCUPADO", "Ocupado"
    BLOQUEADO = "BLOQUEADO", "Bloqueado"


class AreaClinica(models.TextChoices):
    MEDICINA = "MEDICINA", "Medicina"
    PSICOLOGIA = "PSICOLOGIA", "Psicología"
    NUTRICION = "NUTRICION", "Nutrición"
    LENGUAJE = "LENGUAJE", "Lenguaje"
    ESTIMULACION = "ESTIMULACION", "Estimulación"


class Canal(models.TextChoices):
    WHATSAPP = "WHATSAPP", "WhatsApp"
    SMS = "SMS", "SMS"
    EMAIL = "EMAIL", "Email"


class TipoEvento(models.TextChoices):
    CONFIRMACION = "CONFIRMACION", "Confirmación"
    RECORDATORIO_24H = "RECORDATORIO_24H", "Recordatorio 24h"
    REPROGRAMACION = "REPROGRAMACION", "Reprogramación"
    CANCELACION = "CANCELACION", "Cancelación"
    ALERTA_ROJA = "ALERTA_ROJA", "Alerta roja"
    ENCUESTA = "ENCUESTA", "Encuesta de satisfacción"
    ALERTA_CALIDAD = "ALERTA_CALIDAD", "Alerta de calidad"


class EstadoEnvio(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    ENVIADO = "ENVIADO", "Enviado"
    ENTREGADO = "ENTREGADO", "Entregado"
    FALLIDO = "FALLIDO", "Fallido"


# ───────────── Máquina de estados (EDU-0013) ─────────────
_E = EstadoCita
TRANSICIONES: dict[str, frozenset[str]] = {
    _E.SOLICITADA: frozenset({_E.PENDIENTE, _E.CONFIRMADA, _E.CANCELADA}),
    _E.PENDIENTE: frozenset({_E.CONFIRMADA, _E.CANCELADA, _E.REPROGRAMADA}),
    _E.CONFIRMADA: frozenset({_E.EN_ATENCION, _E.CANCELADA, _E.REPROGRAMADA, _E.NO_ASISTIO}),
    _E.EN_ATENCION: frozenset({_E.ATENDIDA}),
}
ESTADOS_TERMINALES = frozenset({_E.ATENDIDA, _E.CANCELADA, _E.REPROGRAMADA, _E.NO_ASISTIO})
ESTADOS_LIBERAN_SLOT = frozenset({_E.CANCELADA, _E.REPROGRAMADA})
# Estados que "comprometen" una sesión del paquete aunque aún no se haya descontado
ESTADOS_COMPROMETEN_PAQUETE = (_E.SOLICITADA, _E.PENDIENTE, _E.CONFIRMADA, _E.EN_ATENCION)
ESTADOS_AGENDA_VIGENTE = (_E.SOLICITADA, _E.PENDIENTE, _E.CONFIRMADA, _E.EN_ATENCION)

# Con Alerta Roja solo se admite atención presencial (spec §2.A.2)
MODALIDADES_BLOQUEADAS_ALERTA_ROJA = frozenset({Modalidad.VIRTUAL, Modalidad.DOMICILIO})

# ───────────── Roles (CLAUDE.md §3.3) ─────────────
ROL_GERENTE = "Gerente General"
ROL_ADMIN_MEDICINA = "Admin Medicina"
ROL_ADMIN_NUTRICION = "Admin Nutrición"
ROL_ADMIN_PSICOLOGIA = "Admin Psicología"
ROL_ADMIN_SECRETARIA = "Administrador/Secretaria"
ROL_ASISTENTE_ADMISION = "Asistente de Admisión"
ROL_ESPECIALISTA = "Especialista Clínico"
ROL_ESPECIALISTA_TRATANTE = "Especialista Tratante"
ROL_APODERADO = "Apoderado/Paciente"

ROLES_ACCESO_TOTAL = frozenset({ROL_GERENTE, ROL_ADMIN_SECRETARIA, ROL_ASISTENTE_ADMISION})
AREA_POR_ADMIN = {
    ROL_ADMIN_MEDICINA: AreaClinica.MEDICINA,
    ROL_ADMIN_NUTRICION: AreaClinica.NUTRICION,
    ROL_ADMIN_PSICOLOGIA: AreaClinica.PSICOLOGIA,
}
ROLES_ADMINISTRATIVOS = ROLES_ACCESO_TOTAL | frozenset(AREA_POR_ADMIN)
ROLES_ESPECIALISTAS = frozenset({ROL_ESPECIALISTA, ROL_ESPECIALISTA_TRATANTE})
# Roles autorizados a la excepción de caso fortuito (< 24h, antes de 08:00)
ROLES_EXCEPCION_REPROGRAMACION = ROLES_ACCESO_TOTAL

# Transiciones que cada rol no administrativo puede ejecutar
TRANSICIONES_ESPECIALISTA = frozenset({_E.EN_ATENCION, _E.ATENDIDA, _E.NO_ASISTIO})
TRANSICIONES_APODERADO = frozenset({_E.CANCELADA})
