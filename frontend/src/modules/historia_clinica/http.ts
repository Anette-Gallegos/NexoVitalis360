/**
 * ÚNICO punto de adaptación con el cliente Axios del proyecto.
 *  - Resuelve la instancia exportada por '@/api/axiosClient' (default, axiosClient, api o apiClient).
 *  - Calcula el prefijo de rutas según el baseURL de esa instancia para no duplicar '/api/v1'.
 * Si tu axiosClient exporta con otro nombre, cámbialo aquí y en ningún otro archivo.
 */
import type { AxiosInstance } from 'axios'
import { isAxiosError } from 'axios'
import * as cliente from '@/api/axiosClient'

const candidato = cliente as unknown as Record<string, unknown>
export const http = (candidato.default ??
  candidato.axiosClient ??
  candidato.api ??
  candidato.apiClient) as AxiosInstance

const base = String(http?.defaults?.baseURL ?? '').replace(/\/+$/, '')
const PREFIJO = base.endsWith('/api/v1') ? '' : base.endsWith('/api') ? '/v1' : '/api/v1'

export const HC = `${PREFIJO}/historia-clinica`
export const FILIACION = `${PREFIJO}/filiacion`
export const CITAS = `${PREFIJO}/citas`

/** Los errores de respuestas `blob` llegan como Blob: se parsean a JSON para que interpretarErrorHC los entienda. */
async function normalizarErrorBlob(e: unknown): Promise<unknown> {
  if (isAxiosError(e) && e.response?.data instanceof Blob) {
    try {
      e.response.data = JSON.parse(await e.response.data.text())
    } catch {
      /* se deja tal cual */
    }
  }
  return e
}

export async function descargarArchivo(url: string, nombreDefault: string): Promise<void> {
  try {
    const resp = await http.get<Blob>(url, { responseType: 'blob' })
    const disposicion = String(resp.headers?.['content-disposition'] ?? '')
    const nombre = /filename="?([^";]+)"?/i.exec(disposicion)?.[1] ?? nombreDefault
    const objectUrl = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = objectUrl
    a.download = nombre
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 10_000)
  } catch (e) {
    throw await normalizarErrorBlob(e)
  }
}
