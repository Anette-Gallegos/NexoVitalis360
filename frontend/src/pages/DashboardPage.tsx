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
      <p className="mt-6 rounded-lg border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-500">
        Shell base operativo. Los módulos de cada paquete se montarán en las rutas del menú lateral.
      </p>
    </section>
  )
}