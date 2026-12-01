import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { HeartPulse, Loader2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { Navigate, useLocation } from 'react-router-dom'
import { z } from 'zod'
import { mensajeDeError } from '@/api/errors'
import { useAuth } from '@/auth/AuthContext'

const esquema = z.object({
  username: z.string().trim().min(1, 'Ingrese su usuario').max(150),
  password: z.string().min(1, 'Ingrese su contraseña').max(256),
})
type LoginForm = z.infer<typeof esquema>

export default function LoginPage() {
  const { user, login } = useAuth()
  const location = useLocation()
  const destino = (location.state as { from?: string } | null)?.from ?? '/'

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({ resolver: zodResolver(esquema) })

  const mutacion = useMutation({ mutationFn: login })

  if (user) return <Navigate to={destino} replace />

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4">
      <div data-testid="GUI-LOGIN_001" className="w-full max-w-sm rounded-xl bg-white p-8 shadow-lg">
        <div className="mb-6 flex flex-col items-center gap-2">
          <HeartPulse className="h-10 w-10 text-teal-600" />
          <h1 className="text-xl font-semibold">NexoVitalis360</h1>
          <p className="text-sm text-slate-500">Ingrese con su cuenta institucional</p>
        </div>

        <form onSubmit={handleSubmit((valores) => mutacion.mutate(valores))} noValidate className="space-y-4">
          <div>
            <label htmlFor="username" className="mb-1 block text-sm font-medium">
              Usuario
            </label>
            <input
              id="username"
              type="text"
              autoComplete="username"
              data-testid="FLD-USERNAME_001"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
              {...register('username')}
            />
            {errors.username && <p className="mt-1 text-xs text-red-600">{errors.username.message}</p>}
          </div>

          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium">
              Contraseña
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              data-testid="FLD-PASSWORD_001"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
              {...register('password')}
            />
            {errors.password && <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>}
          </div>

          {mutacion.isError && (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
              {mensajeDeError(mutacion.error)}
            </p>
          )}

          <button
            type="submit"
            disabled={mutacion.isPending}
            data-testid="BTN-LOGIN_001"
            className="flex w-full items-center justify-center gap-2 rounded-md bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 disabled:opacity-60"
          >
            {mutacion.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
            Iniciar sesión
          </button>
        </form>
      </div>
    </div>
  )
}