from decimal import Decimal

# ───────────── RBAC (nombres de TB_ROLES.nombre_rol) ─────────────
ROLES_ADMINISTRACION = frozenset(
    {"Gerente General", "Admin Medicina", "Admin Nutrición", "Admin Psicología"}
)
ROLES_ADMISION = frozenset({"Administrador/Secretaria", "Asistente de Admisión"})
ROLES_ESPECIALISTA = frozenset({"Especialista Clínico", "Especialista Tratante"})
ROLES_APODERADO = frozenset({"Apoderado/Paciente"})

ROLES_GESTION = ROLES_ADMINISTRACION | ROLES_ADMISION
ROLES_CLINICOS = ROLES_GESTION | ROLES_ESPECIALISTA
ROLES_LECTURA = ROLES_CLINICOS | ROLES_APODERADO

# Únicos que pueden editar/desmarcar condiciones críticas con alerta_roja = TRUE
ROLES_EDITAN_ALERTA_ROJA = ROLES_ADMINISTRACION | ROLES_ESPECIALISTA

# ───────────── Pre-triaje (ILA-0062) ─────────────
CONDICIONES_CRITICAS = frozenset(
    {"epilepsia_severa", "crisis_sensoriales", "ideacion_suicida", "alergia_medicamentosa"}
)
UMBRAL_TEMP_CRITICA = Decimal("38.5")  # >= 38.5 °C
UMBRAL_SAT_O2_CRITICA = 92  # < 92 %
UMBRAL_TEMP_MODERADA = Decimal("37.5")
UMBRAL_SAT_O2_MODERADA = 95

CLAS_ROJO = "ROJO"
CLAS_AMARILLO = "AMARILLO"
CLAS_VERDE = "VERDE"

# Campos que un rol no autorizado no puede tocar si alerta_roja = TRUE
CAMPOS_PROTEGIDOS_ALERTA = frozenset(
    {"condiciones_riesgo", "temperatura_c", "saturacion_o2", "nivel_riesgo"}
)

# ───────────── Paciente ─────────────
EDAD_MAXIMA_EXCLUSIVA = 18
GENERO_A_SEXO = {"Masculino": "M", "Femenino": "F", "Otro": "O"}
SEXO_A_GENERO = {v: k for k, v in GENERO_A_SEXO.items()}

ESTADO_ACTIVO = "Activo"
ESTADO_REINGRESO = "Reingreso"
ESTADO_INACTIVO = "Inactivo"

# Inactivo -> Reingreso -> Activo (nunca Inactivo -> Activo directo)
TRANSICIONES_ESTADO = {
    ESTADO_ACTIVO: frozenset({ESTADO_INACTIVO}),
    ESTADO_REINGRESO: frozenset({ESTADO_ACTIVO, ESTADO_INACTIVO}),
    ESTADO_INACTIVO: frozenset({ESTADO_REINGRESO}),
}

MODALIDADES = ("PRESENCIAL", "VIRTUAL", "DOMICILIO")
MODALIDADES_CON_ALERTA_ROJA = ("PRESENCIAL",)

# ───────────── Consentimiento ─────────────
MAX_TAMANO_CONSENTIMIENTO = 10 * 1024 * 1024  # 10 MB
