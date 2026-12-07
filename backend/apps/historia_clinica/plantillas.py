"""
Formulario híbrido de evolución: `datos_estructurados` (JSON validado por área clínica)
+ `notas_libres` (texto). Tipos: str | num | int | bool.
"""
from . import constants as C
from .exceptions import invalido

PLANTILLAS = {
    C.AREA_MEDICINA: {
        "motivo_consulta": "str", "tiempo_enfermedad": "str", "peso_kg": "num", "talla_cm": "num",
        "temperatura_c": "num", "frecuencia_cardiaca": "int", "frecuencia_respiratoria": "int",
        "saturacion_o2": "int", "presion_arterial": "str", "desarrollo_psicomotor": "str",
        "examenes_solicitados": "str",
    },
    C.AREA_PSICOLOGIA: {
        "motivo_evaluacion": "str", "estado_animo": "str", "ideacion_suicida": "bool",
        "conducta_observada": "str", "escala_aplicada": "str", "puntaje_escala": "num",
        "tecnica_utilizada": "str", "tareas_asignadas": "str",
    },
    C.AREA_NUTRICION: {
        "peso_kg": "num", "talla_cm": "num", "imc": "num", "percentil_peso_edad": "num",
        "diagnostico_nutricional": "str", "recordatorio_24h": "str", "requerimiento_kcal": "num",
        "plan_alimentario": "str",
    },
    C.AREA_LENGUAJE: {
        "nivel_comprension": "str", "nivel_expresion": "str", "articulacion": "str",
        "vocabulario_estimado": "int", "fluidez": "str", "objetivos_sesion": "str", "actividades": "str",
    },
    C.AREA_ESTIMULACION: {
        "area_desarrollo": "str", "hitos_logrados": "str", "actividades": "str", "nivel_participacion": "str",
    },
}


def _valido(tipo: str, valor) -> bool:
    if tipo == "str":
        return isinstance(valor, str) and len(valor) <= 2000
    if tipo == "bool":
        return isinstance(valor, bool)
    if tipo == "int":
        return isinstance(valor, int) and not isinstance(valor, bool)
    if tipo == "num":
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    return False


def validar_datos_estructurados(area: str, datos) -> dict:
    if datos in (None, ""):
        return {}
    if not isinstance(datos, dict):
        raise invalido("DATOS_ESTRUCTURADOS_INVALIDOS", "datos_estructurados debe ser un objeto JSON.")
    plantilla = PLANTILLAS.get(area, {})
    errores, limpio = {}, {}
    for clave, valor in datos.items():
        if clave not in plantilla:
            errores[clave] = "Campo no definido para esta especialidad."
        elif valor is None:
            continue
        elif not _valido(plantilla[clave], valor):
            errores[clave] = f"Se esperaba un valor de tipo {plantilla[clave]}."
        else:
            limpio[clave] = valor
    if errores:
        raise invalido(
            "DATOS_ESTRUCTURADOS_INVALIDOS",
            "Los datos estructurados no cumplen la plantilla de la especialidad.",
            {"campos": errores, "plantilla": plantilla},
        )
    return limpio
