import { RUTA_BASE_HC } from '../historia_clinica/rutas'

export const RUTA_TELECONSULTA = '/teleconsulta'
export const RUTA_CALIDAD = '/calidad'
export const RUTA_ACCESO_PUBLICO = '/teleconsulta/acceso'
export const RUTA_ENCUESTA = '/encuesta'

export const rutaSala = (citaId: string): string => `${RUTA_TELECONSULTA}/sala/${citaId}`

/** Destino tras finalizar la llamada: expediente del paciente con la cita para abrir MDL_EVOLUCION_SESION_001. */
export const rutaEvolucion = (pacienteId: string, citaId: string): string =>
  `${RUTA_BASE_HC}/${pacienteId}?cita=${encodeURIComponent(citaId)}&evolucion=1`

export { RUTA_BASE_HC }
