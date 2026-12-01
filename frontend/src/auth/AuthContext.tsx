import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { authApi, type LoginPayload, type UsuarioSesion } from '@/api/authApi'
import { AUTH_LOGOUT_EVENT, tokenStorage } from '@/api/tokenStorage'

interface AuthContextValue {
  user: UsuarioSesion | null
  isLoading: boolean
  login: (payload: LoginPayload) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)
const ME_KEY = ['auth', 'me'] as const

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [hayToken, setHayToken] = useState(() => !!tokenStorage.getAccess())

  const meQuery = useQuery({
    queryKey: ME_KEY,
    queryFn: authApi.me,
    enabled: hayToken,
    staleTime: 5 * 60_000,
    retry: false,
  })

  const limpiarSesion = useCallback(() => {
    tokenStorage.clear()
    setHayToken(false)
    queryClient.clear()
  }, [queryClient])

  const login = useCallback(
    async (payload: LoginPayload) => {
      const data = await authApi.login(payload)
      tokenStorage.set(data.access, data.refresh)
      queryClient.setQueryData(ME_KEY, data.usuario)
      setHayToken(true)
    },
    [queryClient],
  )

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      /* el token puede haber expirado: se limpia igualmente */
    } finally {
      limpiarSesion()
    }
  }, [limpiarSesion])

  useEffect(() => {
    window.addEventListener(AUTH_LOGOUT_EVENT, limpiarSesion)
    return () => window.removeEventListener(AUTH_LOGOUT_EVENT, limpiarSesion)
  }, [limpiarSesion])

  const value = useMemo<AuthContextValue>(
    () => ({
      user: hayToken ? (meQuery.data ?? null) : null,
      isLoading: hayToken && meQuery.isLoading,
      login,
      logout,
    }),
    [hayToken, meQuery.data, meQuery.isLoading, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth debe usarse dentro de <AuthProvider>.')
  return ctx
}