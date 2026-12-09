from datetime import timedelta

# ── Roles (deben coincidir con seed_inicial) ──
ROL_GERENTE = "Gerente General"
ROL_ADMIN_MEDICINA = "Admin Medicina"
ROL_ADMIN_NUTRICION = "Admin Nutrición"
ROL_ADMIN_PSICOLOGIA = "Admin Psicología"
ROL_SECRETARIA = "Administrador/Secretaria"
ROL_ESPECIALISTA = "Especialista Clínico"
ROL_APODERADO = "Apoderado/Paciente"

# Áreas clínicas que supervisa cada administrador de área
AREAS_POR_ADMIN = {
    ROL_ADMIN_MEDICINA: frozenset({"MEDICINA"}),
    ROL_ADMIN_NUTRICION: frozenset({"NUTRICION"}),
    ROL_ADMIN_PSICOLOGIA: frozenset({"PSICOLOGIA", "LENGUAJE", "ESTIMULACION"}),
}
ROLES_ADMINISTRADORES = frozenset(AREAS_POR_ADMIN) | {ROL_GERENTE}
ROLES_GESTION = ROLES_ADMINISTRADORES | {ROL_SECRETARIA}

# ── Acciones de autorización ──
ACCION_VER = "ver"
ACCION_GESTIONAR = "gestionar"
ACCION_SESION = "sesion"
ACCION_CONTINGENCIA = "contingencia"

# ── Valores de TB_CITAS (los define apps.citas.constants) ──
CITA_PENDIENTE = "PENDIENTE"
CITA_CONFIRMADA = "CONFIRMADA"
CITA_EN_ATENCION = "EN_ATENCION"
CITA_ATENDIDA = "ATENDIDA"
MODALIDAD_VIRTUAL = "VIRTUAL"
ESTADOS_PROVISIONABLES = frozenset({CITA_PENDIENTE, CITA_CONFIRMADA, CITA_EN_ATENCION})
ESTADOS_SESION = frozenset({CITA_CONFIRMADA, CITA_EN_ATENCION})

# ── Ventana de acceso [inicio - 15 min, fin + 30 min] ──
VENTANA_ANTES = timedelta(minutes=15)
VENTANA_DESPUES = timedelta(minutes=30)

# ── Aprovisionamiento ──
APROV_PENDIENTE = "PENDIENTE"
APROV_LISTO = "LISTO"
APROV_FALLIDO = "FALLIDO"
MAX_INTENTOS_PROVISION = 5
PROVEEDOR_MEET = "GOOGLE_MEET"
PROVEEDOR_SANDBOX = "GOOGLE_MEET_SANDBOX"

# ── Encuestas ──
VIGENCIA_ENCUESTA = timedelta(hours=72)
UMBRAL_ALERTA_CALIDAD = 2
MAX_COMENTARIO = 1000

# ── TB_NOTIFICACIONES_CITAS ──
# Añadir a apps.citas.constants.TipoEvento (max_length=20). Django no valida choices en save().
TIPO_EVENTO_ENCUESTA = "ENCUESTA"
TIPO_EVENTO_ALERTA_CALIDAD = "ALERTA_CALIDAD"
CANAL_WHATSAPP = "WHATSAPP"
CANAL_EMAIL = "EMAIL"
