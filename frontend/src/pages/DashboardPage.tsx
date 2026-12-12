import { useAuth } from '@/auth/AuthContext'

export default function DashboardPage() {
  const { user } = useAuth()

  return (
    <section>
      <h1 className="text-2xl font-semibold">Bienvenido, {user?.nombre_completo}</h1>
      <p className="mt-1 text-slate-600">
        Rol: <span className="font-medium">{user?.rol}</span> · Nivel de acceso:{' '}
        <span className="font-medium">{user?.nivel_acceso}</span>
      </p>
    </section>
  )
}