import { isAxiosError } from 'axios'

export interface ErrorHC {
  codigo: string | null
  titulo: string
  detalles: string[]
  status: number | null
}

const POR_STATUS: Record<number, string> = {
  401: 'Su sesión expiró. Vuelva a iniciar sesión.',
  403: 'No tiene permiso para realizar esta acción.',
  404: 'El recurso solicitado no existe.',
  413: 'El archivo es demasiado grande.',
  423: 'Cuenta bloqueada temporalmente.',
}

function aplanar(valor: unknown, prefijo = ''): string[] {
  if (valor == null) return []
  if (typeof valor === 'string') return [prefijo ? `${prefijo}: ${valor}` : valor]
  if (Array.isArray(valor)) return valor.flatMap((v) => aplanar(v, prefijo))
  if (typeof valor === 'object') {
    return Object.entries(valor as Record<string, unknown>).flatMap(([k, v]) =>
      aplanar(v, prefijo ? `${prefijo}.${k}` : k),
    )
  }
  return [String(valor)]
}

function detallesDeExtra(extra: unknown): string[] {
  if (!extra || typeof extra !== 'object') return []
  const e = extra as Record<string, unknown>
  const out: string[] = []
  if (e.campos) out.push(...aplanar(e.campos))
  if (Array.isArray(e.permitidas) && e.permitidas.length) {
    out.push(`Estados permitidos: ${e.permitidas.join(', ')}`)
  }
  return out
}

export function interpretarErrorHC(e: unknown): ErrorHC {
  if (isAxiosError(e)) {
    if (!e.response) {
      return {
        codigo: 'SIN_CONEXION',
        titulo: 'No se pudo conectar con el servidor. Verifique su conexión e inténtelo de nuevo.',
        detalles: [],
        status: null,
      }
    }
    const { status, data } = e.response
    if (data && typeof data === 'object' && 'codigo' in data) {
      const d = data as { codigo: string; detalle?: string; extra?: unknown }
      return {
        codigo: d.codigo,
        titulo: d.detalle ?? POR_STATUS[status] ?? 'La operación no pudo completarse.',
        detalles: detallesDeExtra(d.extra),
        status,
      }
    }
    if (data && typeof data === 'object' && 'detail' in data) {
      return { codigo: null, titulo: String((data as { detail: unknown }).detail), detalles: [], status }
    }
    const detalles = aplanar(data)
    return {
      codigo: null,
      titulo: POR_STATUS[status] ?? (detalles.length ? 'Revise los datos ingresados.' : 'Ocurrió un error inesperado.'),
      detalles: status >= 500 ? [] : detalles,
      status,
    }
  }
  return {
    codigo: null,
    titulo: e instanceof Error && e.message ? e.message : 'Ocurrió un error inesperado.',
    detalles: [],
    status: null,
  }
}
