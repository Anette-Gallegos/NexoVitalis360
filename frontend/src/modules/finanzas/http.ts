import type { AxiosError, AxiosInstance, AxiosRequestConfig } from 'axios'
import * as axiosModule from '../../api/axiosClient'
import type { ArchivoDescargado } from './types'

/** Único punto de adaptación con Axios (misma estrategia que historia_clinica/http.ts). */
function cliente(): AxiosInstance {
  const m = axiosModule as unknown as Record<string, unknown>
  const inst = m.default ?? m.axiosClient ?? m.api ?? m.apiClient
  if (!inst) throw new Error('No se encontró la instancia de Axios en api/axiosClient.')
  return inst as AxiosInstance
}

function prefijo(): string {
  const base = String(cliente().defaults.baseURL ?? '')
  return /\/api\/v\d+\/?$/.test(base) ? '' : '/api/v1'
}

export const rutaFinanzas = (ruta: string) => `${prefijo()}/finanzas${ruta}`
export const rutaApi = (ruta: string) => `${prefijo()}${ruta}`

export async function get<T>(ruta: string, params?: object): Promise<T> {
  return (await cliente().get<T>(rutaFinanzas(ruta), { params })).data
}
export async function post<T>(ruta: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
  return (await cliente().post<T>(rutaFinanzas(ruta), data, config)).data
}
export async function patch<T>(ruta: string, data?: unknown): Promise<T> {
  return (await cliente().patch<T>(rutaFinanzas(ruta), data)).data
}
export async function eliminar(ruta: string): Promise<void> {
  await cliente().delete(rutaFinanzas(ruta))
}
/** GET a endpoints de otros paquetes (citas, filiación) con la ruta ya completa tras /api/v1. */
export async function getExterno<T>(ruta: string, params?: object): Promise<T> {
  return (await cliente().get<T>(rutaApi(ruta), { params })).data
}

function nombreDesdeCabecera(cabecera: unknown, porDefecto: string): string {
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(String(cabecera ?? ''))
  return m ? decodeURIComponent(m[1]) : porDefecto
}

/** Descarga binaria autenticada. Si el error llega como Blob lo convierte a JSON para poder interpretarlo. */
export async function descargar(ruta: string, nombreDefecto: string, params?: object): Promise<ArchivoDescargado> {
  try {
    const r = await cliente().get<Blob>(rutaFinanzas(ruta), { params, responseType: 'blob' })
    return { blob: r.data, nombre: nombreDesdeCabecera(r.headers['content-disposition'], nombreDefecto) }
  } catch (e) {
    const err = e as AxiosError
    if (err.response?.data instanceof Blob) {
      try {
        err.response.data = JSON.parse(await err.response.data.text())
      } catch {
        /* se deja el error original */
      }
    }
    throw e
  }
}
