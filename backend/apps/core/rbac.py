GERENCIA = "Gerente General"
RECEPCION = "Administrador/Secretaria"
AREAS = {"Admin Medicina": "MEDICINA", "Admin Nutrición": "NUTRICION", "Admin Psicología": "PSICOLOGIA"}

MODULOS_API = {
    "filiacion": "PKG-01",
    "citas": "PKG-02",
    "historia-clinica": "PKG-03",
    "telemedicina": "PKG-04",
    "finanzas": "PKG-05",
}
ALCANCES_GOBERNANZA = {
    "PKG-06.seguridad": (GERENCIA,),
    "PKG-06.auditoria": (GERENCIA, RECEPCION),
    "PKG-06.notificaciones": (GERENCIA, RECEPCION, *AREAS),
    "PKG-06.bi": (GERENCIA, *AREAS),
}


def permisos_iniciales(rol):
    return {
        *(f"{modulo}.acceso" for modulo in MODULOS_API.values()),
        *(codigo for codigo, alcance in ALCANCES_GOBERNANZA.items() if rol in alcance),
    }
