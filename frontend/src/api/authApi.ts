import { axiosClient } from './axiosClient'
import { tokenStorage } from './tokenStorage'

export interface UsuarioSesion {
  id_usuario: string
  username: string
  email: string
  nombre_completo: string
  rol: string
  nivel_acceso: number
  permisos: string[]
  matriz_configurada?: boolean
}

export interface LoginRespuesta {
  access: string
  refresh: string
  usuario: UsuarioSesion
}

export interface LoginPayload {
  username: string
  password: string
}

export const authApi = {
  login: async (payload: LoginPayload) =>
    (await axiosClient.post<LoginRespuesta>('/auth/login/', payload)).data,

  me: async () => (await axiosClient.get<UsuarioSesion>('/auth/me/')).data,

  logout: async () => {
    await axiosClient.post('/auth/logout/', { refresh: tokenStorage.getRefresh() })
  },
}