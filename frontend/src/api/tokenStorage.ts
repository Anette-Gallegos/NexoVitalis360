const ACCESS_KEY = 'nv360.access'
const REFRESH_KEY = 'nv360.refresh'

export const AUTH_LOGOUT_EVENT = 'nv360:auth-logout'

function leer(clave: string): string | null {
  try {
    return sessionStorage.getItem(clave)
  } catch {
    return null
  }
}

function escribir(clave: string, valor: string): void {
  try {
    sessionStorage.setItem(clave, valor)
  } catch {
    /* almacenamiento no disponible */
  }
}

export const tokenStorage = {
  getAccess: () => leer(ACCESS_KEY),
  getRefresh: () => leer(REFRESH_KEY),
  setAccess: (access: string) => escribir(ACCESS_KEY, access),
  set(access: string, refresh: string) {
    escribir(ACCESS_KEY, access)
    escribir(REFRESH_KEY, refresh)
  },
  clear() {
    try {
      sessionStorage.removeItem(ACCESS_KEY)
      sessionStorage.removeItem(REFRESH_KEY)
    } catch {
      /* noop */
    }
  },
}