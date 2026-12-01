import { LogOut, Menu } from 'lucide-react'
import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import Sidenav from './Sidenav'

export default function MainLayout() {
  const { user, logout } = useAuth()
  const [menuAbierto, setMenuAbierto] = useState(false)

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidenav abierto={menuAbierto} onCerrar={() => setMenuAbierto(false)} />

      {menuAbierto && (
        <div
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
          onClick={() => setMenuAbierto(false)}
          aria-hidden="true"
        />
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4">
          <button
            type="button"
            onClick={() => setMenuAbierto(true)}
            aria-label="Abrir menú"
            className="rounded p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="ml-auto flex items-center gap-4">
            <div className="text-right leading-tight">
              <p className="text-sm font-medium">{user?.nombre_completo}</p>
              <p className="text-xs text-slate-500">{user?.rol}</p>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              data-testid="BTN-LOGOUT_001"
              className="flex items-center gap-2 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-4 w-4" />
              Salir
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}