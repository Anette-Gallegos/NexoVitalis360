/** Espejo de apps/historia_clinica/plantillas.py: campos estructurados por área clínica. */
import type { AreaClinica, DatosEstructurados } from './types'

export interface CampoPlantilla {
  clave: string
  etiqueta: string
  tipo: 'str' | 'num' | 'int' | 'bool'
  largo?: boolean
}

export const PLANTILLAS: Record<AreaClinica, CampoPlantilla[]> = {
  MEDICINA: [
    { clave: 'motivo_consulta', etiqueta: 'Motivo de consulta', tipo: 'str' },
    { clave: 'tiempo_enfermedad', etiqueta: 'Tiempo de enfermedad', tipo: 'str' },
    { clave: 'peso_kg', etiqueta: 'Peso (kg)', tipo: 'num' },
    { clave: 'talla_cm', etiqueta: 'Talla (cm)', tipo: 'num' },
    { clave: 'temperatura_c', etiqueta: 'Temperatura (°C)', tipo: 'num' },
    { clave: 'frecuencia_cardiaca', etiqueta: 'Frecuencia cardíaca (lpm)', tipo: 'int' },
    { clave: 'frecuencia_respiratoria', etiqueta: 'Frecuencia respiratoria (rpm)', tipo: 'int' },
    { clave: 'saturacion_o2', etiqueta: 'Saturación O₂ (%)', tipo: 'int' },
    { clave: 'presion_arterial', etiqueta: 'Presión arterial', tipo: 'str' },
    { clave: 'desarrollo_psicomotor', etiqueta: 'Desarrollo psicomotor', tipo: 'str', largo: true },
    { clave: 'examenes_solicitados', etiqueta: 'Exámenes solicitados', tipo: 'str', largo: true },
  ],
  PSICOLOGIA: [
    { clave: 'motivo_evaluacion', etiqueta: 'Motivo de evaluación', tipo: 'str' },
    { clave: 'estado_animo', etiqueta: 'Estado de ánimo', tipo: 'str' },
    { clave: 'ideacion_suicida', etiqueta: 'Ideación suicida referida', tipo: 'bool' },
    { clave: 'conducta_observada', etiqueta: 'Conducta observada', tipo: 'str', largo: true },
    { clave: 'escala_aplicada', etiqueta: 'Escala aplicada', tipo: 'str' },
    { clave: 'puntaje_escala', etiqueta: 'Puntaje de la escala', tipo: 'num' },
    { clave: 'tecnica_utilizada', etiqueta: 'Técnica utilizada', tipo: 'str' },
    { clave: 'tareas_asignadas', etiqueta: 'Tareas asignadas', tipo: 'str', largo: true },
  ],
  NUTRICION: [
    { clave: 'peso_kg', etiqueta: 'Peso (kg)', tipo: 'num' },
    { clave: 'talla_cm', etiqueta: 'Talla (cm)', tipo: 'num' },
    { clave: 'imc', etiqueta: 'IMC', tipo: 'num' },
    { clave: 'percentil_peso_edad', etiqueta: 'Percentil peso/edad', tipo: 'num' },
    { clave: 'diagnostico_nutricional', etiqueta: 'Diagnóstico nutricional', tipo: 'str' },
    { clave: 'requerimiento_kcal', etiqueta: 'Requerimiento (kcal/día)', tipo: 'num' },
    { clave: 'recordatorio_24h', etiqueta: 'Recordatorio de 24 horas', tipo: 'str', largo: true },
    { clave: 'plan_alimentario', etiqueta: 'Plan alimentario', tipo: 'str', largo: true },
  ],
  LENGUAJE: [
    { clave: 'nivel_comprension', etiqueta: 'Nivel de comprensión', tipo: 'str' },
    { clave: 'nivel_expresion', etiqueta: 'Nivel de expresión', tipo: 'str' },
    { clave: 'articulacion', etiqueta: 'Articulación', tipo: 'str' },
    { clave: 'vocabulario_estimado', etiqueta: 'Vocabulario estimado (palabras)', tipo: 'int' },
    { clave: 'fluidez', etiqueta: 'Fluidez', tipo: 'str' },
    { clave: 'objetivos_sesion', etiqueta: 'Objetivos de la sesión', tipo: 'str', largo: true },
    { clave: 'actividades', etiqueta: 'Actividades realizadas', tipo: 'str', largo: true },
  ],
  ESTIMULACION: [
    { clave: 'area_desarrollo', etiqueta: 'Área de desarrollo', tipo: 'str' },
    { clave: 'nivel_participacion', etiqueta: 'Nivel de participación', tipo: 'str' },
    { clave: 'hitos_logrados', etiqueta: 'Hitos logrados', tipo: 'str', largo: true },
    { clave: 'actividades', etiqueta: 'Actividades realizadas', tipo: 'str', largo: true },
  ],
}

export type ValoresDatos = Record<string, string | boolean>

export function valoresDatosIniciales(plantilla: CampoPlantilla[], datos?: DatosEstructurados): ValoresDatos {
  const out: ValoresDatos = {}
  for (const c of plantilla) {
    const v = datos?.[c.clave]
    out[c.clave] = c.tipo === 'bool' ? v === true : v === undefined || v === null ? '' : String(v)
  }
  return out
}

/** Convierte los valores del formulario al JSON que espera el backend (omite vacíos). */
export function construirDatos(
  plantilla: CampoPlantilla[],
  valores: ValoresDatos,
): { datos: DatosEstructurados; errores: Record<string, string> } {
  const datos: DatosEstructurados = {}
  const errores: Record<string, string> = {}
  for (const c of plantilla) {
    const v = valores[c.clave]
    if (c.tipo === 'bool') {
      if (v === true) datos[c.clave] = true
      continue
    }
    const texto = typeof v === 'string' ? v.trim() : ''
    if (texto === '') continue
    if (c.tipo === 'str') {
      if (texto.length > 2000) errores[c.clave] = 'Máximo 2000 caracteres.'
      else datos[c.clave] = texto
      continue
    }
    const n = Number(texto.replace(',', '.'))
    if (!Number.isFinite(n)) errores[c.clave] = 'Ingrese un número válido.'
    else if (c.tipo === 'int' && !Number.isInteger(n)) errores[c.clave] = 'Debe ser un número entero.'
    else datos[c.clave] = n
  }
  return { datos, errores }
}
