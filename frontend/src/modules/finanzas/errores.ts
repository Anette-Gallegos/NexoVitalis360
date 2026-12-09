import { isAxiosError } from 'axios'

/** Misma forma que ErrorCitas, para poder pasarlo a <BloqueError/>; añade `campos` para errores por campo. */
export interface ErrorFinanzas {
  status: number | null
  codigo: string | null
  titulo: string
  detalles: string[]
  esConcurrencia: boolean
  campos: Record<string, string>
}

const MENSAJES_ESTADO: Record<number, string> = {
  401: 'Su sesión expiró. Vuelva a iniciar sesión.',
  403: 'Su rol no tiene permiso para esta operación.',
  404: 'El registro solicitado no existe o está fuera de su alcance.',
  503: 'El servicio externo no respondió. Se reintentará automáticamente.',
}

function textos(valor: unknown): string[] {
  if (typeof valor === 'string') return [valor]
  if (Array.isArray(valor)) return valor.flatMap(textos)
  if (valor && typeof valor === 'object') return Object.values(valor).flatMap(textos)
  return []
}

export function interpretarError(e: unknown): ErrorFinanzas {
  const base: ErrorFinanzas = {
    status: null, codigo: null, titulo: 'Ocurrió un error inesperado.', detalles: [], esConcurrencia: false, campos: {},
  }
  if (!isAxiosError(e)) return { ...base, titulo: e instanceof Error ? e.message : base.titulo }
  if (!e.response) return { ...base, titulo: 'No hay conexión con el servidor. Verifique su red e intente de nuevo.' }

  const status = e.response.status
  const data = e.response.data as Record<string, unknown> | undefined
  const salida: ErrorFinanzas = { ...base, status, esConcurrencia: status === 409 }

  if (data && typeof data === 'object') {
    if (typeof data.codigo === 'string') {
      salida.codigo = data.codigo
      salida.titulo = typeof data.detalle === 'string' ? data.detalle : (MENSAJES_ESTADO[status] ?? base.titulo)
      return salida
    }
    if (typeof data.detail === 'string') {
      salida.titulo = MENSAJES_ESTADO[status] ?? data.detail
      return salida
    }
    // Errores de validación de DRF: { campo: ["mensaje"], non_field_errors: [...] }
    const campos: Record<string, string> = {}
    const generales: string[] = []
    for (const [k, v] of Object.entries(data)) {
      const msg = textos(v).join(' ')
      if (!msg) continue
      if (k === 'non_field_errors') generales.push(msg)
      else campos[k] = msg
    }
    if (Object.keys(campos).length || generales.length) {
      return {
        ...salida,
        titulo: 'Revise los datos ingresados.',
        detalles: [...generales, ...Object.entries(campos).map(([k, v]) => `${k}: ${v}`)],
        campos,
      }
    }
  }
  salida.titulo = MENSAJES_ESTADO[status] ?? (status >= 500 ? 'Error interno del servidor.' : base.titulo)
  return salida
}
