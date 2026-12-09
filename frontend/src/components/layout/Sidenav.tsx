import { HeartPulse, X } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { NAV_ITEMS } from '@/config/navigation'

const PERMISOS_GOBERNANZA: Record<string, string> = {
  SEGURIDAD: 'PKG-06.seguridad',
  AUDITORIA: 'PKG-06.auditoria',
  NOTIFICACIONES: 'PKG-06.notificaciones',
  BI: 'PKG-06.bi',
}

interface SidenavProps {
  abierto: boolean
  onCerrar: () => void
}

export default function Sidenav({ abierto, onCerrar }: SidenavProps) {
  const { user } = useAuth()
  const nivel = user?.nivel_acceso ?? 0
  const visibles = NAV_ITEMS.filter((item) => {
    if (nivel < item.minNivel) return false
    const permiso = PERMISOS_GOBERNANZA[item.key]
    const codigo = permiso ?? (['PKG-01', 'PKG-02', 'PKG-03', 'PKG-04', 'PKG-05'].includes(item.paquete) ? `${item.paquete}.acceso` : undefined)
    return !user?.matriz_configurada || !codigo || user.permisos.includes(codigo)
  })
  const grupos = Array.from(new Set(visibles.map((item) => item.grupo)))

  return (
    <aside
      data-testid="SYS_SIDENAV_001"
      className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-slate-900 text-slate-100 transition-transform duration-200 lg:static lg:translate-x-0 ${
        abierto ? 'translate-x-0' : '-translate-x-full'
      }`}
    >
      <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <HeartPulse className="h-6 w-6 text-teal-400" />
          NexoVitalis360
        </div>
        <button
          type="button"
          onClick={onCerrar}
          aria-label="Cerrar menú"
          className="rounded p-1 text-slate-400 hover:bg-slate-800 lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {grupos.map((grupo) => (
          <div key={grupo}>
            <p className="mb-1 px-3 text-xs font-semibold uppercase tracking-wider text-slate-500">{grupo}</p>
            <ul className="space-y-1">
              {visibles
                .filter((item) => item.grupo === grupo)
                .map(({ key, label, to, icon: Icono }) => (
                  <li key={key}>
                    <NavLink
                      to={to}
                      end={to === '/'}
                      onClick={onCerrar}
                      data-testid={`SYS_SIDENAV_001-${key}`}
                      className={({ isActive }) =>
                        `flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                          isActive
                            ? 'bg-teal-600 text-white'
                            : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                        }`
                      }
                    >
                      <Icono className="h-4 w-4 shrink-0" />
                      {label}
                    </NavLink>
                  </li>
                ))}
            </ul>
          </div>
        ))}
      </nav>
    </aside>
  )
}