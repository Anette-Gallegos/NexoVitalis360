import { Loader2 } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './auth/ProtectedRoute'
import MainLayout from './components/layout/MainLayout'
import { NAV_ITEMS } from './config/navigation'

const LoginPage = lazy(() => import('./pages/LoginPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const PlaceholderPage = lazy(() => import('./pages/PlaceholderPage'))

const Cargando = () => (
  <div className="flex h-screen items-center justify-center text-teal-600">
    <Loader2 className="h-8 w-8 animate-spin" />
  </div>
)

export default function App() {
  return (
    <Suspense fallback={<Cargando />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<MainLayout />}>
            <Route index element={<DashboardPage />} />
            {NAV_ITEMS.filter((i) => i.to !== '/').map((i) => (
              <Route
                key={i.key}
                path={i.to.slice(1)}
                element={<PlaceholderPage titulo={i.label} paquete={i.paquete} />}
              />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  )
}