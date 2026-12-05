import { isAxiosError } from 'axios'

interface ErrorApi {
  detail?: unknown
  detalle?: unknown
  codigo?: unknown
  code?: unknown
  extra?: { faltantes?: Record<string, string>; campos?: string[] }
  retry_after?: number
  [campo: string]: unknown
}

const CLAVES_NO_CAMPO = new Set(['detail', 'detalle', 'codigo', 'code', 'extra', 'retry_after'])

function respuestaDe(error: unknown): { status: number; data: ErrorApi } | null {
  if (!isAxiosError<ErrorApi>(error) || !error.response) return null
  const { status, data } = error.response
  return { status, data: data && typeof data === 'object' ? data : {} }
}

/** Código de error de dominio del backend (SIN_APODERADO, ALERTA_ROJA_BLOQUEADA, ...). */
export function codigoDeError(error: unknown): string | null {
  const r = respuestaDe(error)
  const codigo = r?.data.codigo ?? r?.data.code
  return typeof codigo === 'string' ? codigo : null
}

/** Errores de validación por campo de DRF (HTTP 400): { campo: primer mensaje }. */
export function erroresDeCampo(error: unknown): Record<string, string> {
  const r = respuestaDe(error)
  if (!r || r.status !== 400) return {}
  const salida: Record<string, string> = {}
  for (const [campo, valor] of Object.entries(r.data)) {
    if (CLAVES_NO_CAMPO.has(campo)) continue
    const mensaje = Array.isArray(valor)
      ? valor.find((v): v is string => typeof v === 'string')
      : typeof valor === 'string'
        ? valor
        : undefined
    if (mensaje) salida[campo] = mensaje
  }
  return salida
}

export function mensajeDeError(error: unknown): string {
  if (isAxiosError(error)) {
    const r = respuestaDe(error)
    if (!r) return 'No hay conexión con el servidor. Intente nuevamente.'
    const { status, data } = r

    if (status === 423 && typeof data.retry_after === 'number') {
      const minutos = Math.ceil(data.retry_after / 60)
      return `Cuenta bloqueada por intentos fallidos. Reintente en ${minutos} min.`
    }

    // Errores de dominio de PKG-01: { codigo, detalle, extra? }
    if (typeof data.detalle === 'string') {
      const faltantes = data.extra?.faltantes
      const adicional = faltantes ? ` ${Object.values(faltantes).join(' ')}` : ''
      return `${data.detalle}${adicional}`
    }
    if (typeof data.detail === 'string' && data.detail) return data.detail

    if (status === 400) {
      const campos = Object.values(erroresDeCampo(error))
      if (campos.length > 0) return `Revise los datos ingresados: ${campos[0]}`
    }
    if (status >= 500) return 'Error interno del servidor.'
  }
  return 'Ocurrió un error inesperado.'
}
