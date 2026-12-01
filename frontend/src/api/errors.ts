import { isAxiosError } from 'axios'

interface ErrorApi {
  detail?: string
  code?: string
  retry_after?: number
}

export function mensajeDeError(error: unknown): string {
  if (isAxiosError<ErrorApi>(error)) {
    if (!error.response) return 'No hay conexión con el servidor. Intente nuevamente.'
    const { status, data } = error.response
    if (status === 423 && data?.retry_after) {
      const minutos = Math.ceil(data.retry_after / 60)
      return `Cuenta bloqueada por intentos fallidos. Reintente en ${minutos} min.`
    }
    if (data?.detail) return data.detail
    if (status >= 500) return 'Error interno del servidor.'
  }
  return 'Ocurrió un error inesperado.'
}