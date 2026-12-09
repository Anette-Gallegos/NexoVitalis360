import axios, { type AxiosInstance } from 'axios'
import * as modulo from '../../api/axiosClient'

/**
 * Única pieza que depende de cómo exporta `api/axiosClient.ts`.
 * Acepta export default o los nombres habituales (axiosClient, api, apiClient).
 */
function resolverInstancia(): AxiosInstance {
  const m = modulo as unknown as Record<string, unknown>
  const candidato = m.default ?? m.axiosClient ?? m.api ?? m.apiClient
  return candidato as AxiosInstance
}

/** Cliente autenticado (JWT, renovación automática y reintentos del proyecto). */
export const http: AxiosInstance = resolverInstancia()

const baseURL = (http.defaults.baseURL ?? '').replace(/\/+$/, '')
// Si el baseURL ya termina en /api/v1 no se repite el prefijo.
const prefijo = /\/api\/v\d+$/.test(baseURL) ? '' : '/api/v1'

export const rutaApi = (ruta: string): string => `${prefijo}/${ruta.replace(/^\/+/, '')}`
export const rutaTele = (ruta: string): string => rutaApi(`telemedicina/${ruta.replace(/^\/+/, '')}`)

/**
 * Cliente para endpoints públicos (AllowAny): SIN interceptores, SIN Authorization,
 * SIN renovación de token ni redirección a /login ante 401/403.
 */
export const httpPublico: AxiosInstance = axios.create({
  baseURL: baseURL || undefined,
  timeout: 15000,
  withCredentials: false,
  headers: { Accept: 'application/json' },
})
