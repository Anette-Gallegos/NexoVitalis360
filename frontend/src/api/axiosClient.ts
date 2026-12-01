import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { AUTH_LOGOUT_EVENT, tokenStorage } from './tokenStorage'

const baseURL: string = import.meta.env.VITE_API_URL ?? '/api/v1'
const MAX_REINTENTOS_RED = 2

type ConfigReintentable = InternalAxiosRequestConfig & {
  _retry?: boolean
  _reintentosRed?: number
}

export const axiosClient = axios.create({
  baseURL,
  timeout: 20_000,
  headers: { 'Content-Type': 'application/json' },
})

// Cliente sin interceptores: solo para renovar el access token.
const clienteRaw = axios.create({ baseURL, timeout: 20_000 })

let renovacionEnCurso: Promise<string> | null = null

async function renovarAccessToken(): Promise<string> {
  const refresh = tokenStorage.getRefresh()
  if (!refresh) throw new Error('SIN_REFRESH_TOKEN')
  const { data } = await clienteRaw.post<{ access: string }>('/auth/refresh/', { refresh })
  tokenStorage.setAccess(data.access)
  return data.access
}

const esRutaAuthPublica = (url?: string) =>
  !!url && (url.includes('/auth/login/') || url.includes('/auth/refresh/'))

const dormir = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

axiosClient.interceptors.request.use((config) => {
  const access = tokenStorage.getAccess()
  if (access) config.headers.set('Authorization', `Bearer ${access}`)
  return config
})

axiosClient.interceptors.response.use(
  (respuesta) => respuesta,
  async (error: AxiosError) => {
    const config = error.config as ConfigReintentable | undefined
    if (!config) return Promise.reject(error)

    // Reconexión automática: errores de red en GET, backoff exponencial (500 ms, 1 s)
    if (!error.response && (config.method ?? 'get').toLowerCase() === 'get') {
      const intentos = config._reintentosRed ?? 0
      if (intentos < MAX_REINTENTOS_RED) {
        config._reintentosRed = intentos + 1
        await dormir(500 * 2 ** intentos)
        return axiosClient(config)
      }
    }

    // 401: renovar access token una sola vez (single-flight) y reintentar
    if (error.response?.status === 401 && !config._retry && !esRutaAuthPublica(config.url)) {
      config._retry = true
      try {
        renovacionEnCurso ??= renovarAccessToken().finally(() => {
          renovacionEnCurso = null
        })
        const nuevoAccess = await renovacionEnCurso
        config.headers.set('Authorization', `Bearer ${nuevoAccess}`)
        return axiosClient(config)
      } catch {
        tokenStorage.clear()
        window.dispatchEvent(new Event(AUTH_LOGOUT_EVENT))
        return Promise.reject(error)
      }
    }

    return Promise.reject(error)
  },
)