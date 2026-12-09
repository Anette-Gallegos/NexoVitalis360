import axios from 'axios'

export interface ErrorTele {
  status: number
  codigo: string
  mensaje: string
  extra: Record<string, unknown>
  /** Errores de validación por campo (HTTP 400 de DRF). */
  campos: Record<string, string[]>
}

const GENERICO = 'No se pudo completar la operación. Intente nuevamente.'

const MENSAJES: Record<string, string> = {
  ALERTA_ROJA_ACTIVA: 'El paciente tiene Alerta Roja activa: la atención debe ser presencial. La teleconsulta está bloqueada.',
  SIN_CONSENTIMIENTO_TELECONSULTA: 'No hay un consentimiento de Teleconsulta o General firmado y vigente.',
  FUERA_DE_VENTANA: 'La sala solo está disponible desde 15 minutos antes del inicio hasta 30 minutos después del fin de la cita.',
  CITA_NO_VIRTUAL: 'La cita no es de modalidad virtual.',
  ESTADO_CITA_INVALIDO: 'El estado actual de la cita no permite esta operación.',
  SALA_NO_DISPONIBLE: 'La sala virtual aún no está aprovisionada.',
  SESION_ESTADO_INVALIDO: 'El estado de la sesión no permite esta operación.',
  RECURSO_OCUPADO: 'La cita está siendo modificada por otro proceso. Reintente en unos segundos.',
  TOKEN_INVALIDO: 'El enlace no es válido o fue reemplazado por uno nuevo.',
  ENCUESTA_YA_RESPONDIDA: 'Esta encuesta ya fue respondida. ¡Gracias!',
  ENCUESTA_EXPIRADA: 'El enlace de la encuesta venció (vigencia de 72 horas).',
  CITA_NO_ENCONTRADA: 'La cita no existe o no tiene acceso a ella.',
  ACCESO_DENEGADO: 'Su rol no permite realizar esta acción sobre la cita.',
}

function aCampos(data: Record<string, unknown>): Record<string, string[]> {
  const campos: Record<string, string[]> = {}
  for (const [clave, valor] of Object.entries(data)) {
    if (Array.isArray(valor)) campos[clave] = valor.map((v) => String(v))
    else if (typeof valor === 'string') campos[clave] = [valor]
  }
  return campos
}

export function interpretarError(error: unknown): ErrorTele {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return {
        status: 0,
        codigo: 'SIN_CONEXION',
        mensaje: 'No se pudo conectar con el servidor. Revise su conexión a internet e intente de nuevo.',
        extra: {},
        campos: {},
      }
    }
    const { status } = error.response
    const data = (error.response.data ?? {}) as Record<string, unknown>

    if (typeof data.codigo === 'string') {
      const extra = data.extra && typeof data.extra === 'object' ? (data.extra as Record<string, unknown>) : {}
      const detalle = typeof data.detalle === 'string' ? data.detalle : GENERICO
      return { status, codigo: data.codigo, mensaje: MENSAJES[data.codigo] ?? detalle, extra, campos: {} }
    }
    if (status === 429) {
      return {
        status,
        codigo: 'DEMASIADOS_INTENTOS',
        mensaje: 'Demasiados intentos en poco tiempo. Espere unos minutos e intente nuevamente.',
        extra: {},
        campos: {},
      }
    }
    if (status === 401) {
      return { status, codigo: 'NO_AUTENTICADO', mensaje: 'Su sesión expiró. Inicie sesión nuevamente.', extra: {}, campos: {} }
    }
    if (status === 400) {
      const campos = aCampos(data)
      const primero = Object.values(campos)[0]?.[0]
      return { status, codigo: 'VALIDACION', mensaje: primero ?? 'Revise los datos ingresados.', extra: {}, campos }
    }
    if (status >= 500) {
      return { status, codigo: 'ERROR_SERVIDOR', mensaje: 'Error del servidor. Intente nuevamente en unos minutos.', extra: {}, campos: {} }
    }
    return { status, codigo: 'ERROR_HTTP', mensaje: GENERICO, extra: {}, campos: {} }
  }
  return { status: 0, codigo: 'ERROR_DESCONOCIDO', mensaje: GENERICO, extra: {}, campos: {} }
}

/** DRF serializa los valores de `extra` como texto; esto los devuelve como número. */
export function numeroDeExtra(error: ErrorTele, clave: string): number | null {
  const valor = Number(error.extra[clave])
  return Number.isFinite(valor) ? valor : null
}

export function textoDeExtra(error: ErrorTele, clave: string): string | null {
  const valor = error.extra[clave]
  return typeof valor === 'string' && valor ? valor : null
}

/** Los errores 4xx no se reintentan; solo red o 5xx. */
export function reintentarSoloRed(intentos: number, error: unknown): boolean {
  if (intentos >= 2) return false
  if (axios.isAxiosError(error) && error.response && error.response.status < 500) return false
  return true
}
