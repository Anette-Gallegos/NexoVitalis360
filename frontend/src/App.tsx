import { Loader2 } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './auth/ProtectedRoute'
import MainLayout from './components/layout/MainLayout'
import { NAV_ITEMS } from './config/navigation'
import { ITEM_NAV_HC, RUTA_BASE_HC } from './modules/historia_clinica/rutas'

const LoginPage = lazy(() => import('./pages/LoginPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const PlaceholderPage = lazy(() => import('./pages/PlaceholderPage'))

// PKG-01: Filiación y Pre-Triaje
const PacientesPage = lazy(() => import('./modules/filiacion/pages/PacientesPage'))
const PacienteDetallePage = lazy(() => import('./modules/filiacion/pages/PacienteDetallePage'))
const CampanasPage = lazy(() => import('./modules/filiacion/pages/CampanasPage'))

// PKG-02: Citas y Agendas
const CitasPage = lazy(() => import('./modules/citas/pages/CitasPage'))

// PKG-03: Historia Clínica Digital y Terapias
const HistoriaClinicaPage = lazy(() => import('./modules/historia_clinica/pages/HistoriaClinicaPage'))
const ExpedientePage = lazy(() => import('./modules/historia_clinica/pages/ExpedientePage'))

// Ítems del menú que ya tienen página real (el resto muestra el placeholder)
const CLAVES_IMPLEMENTADAS = new Set(['INICIO', 'PACIENTES', 'CITAS', ...(ITEM_NAV_HC ? [ITEM_NAV_HC.key] : [])])
const RUTA_HC = RUTA_BASE_HC.replace(/^\//, '')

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

            <Route path="pacientes" element={<PacientesPage />} />
            <Route path="pacientes/campanas" element={<CampanasPage />} />
            <Route path="pacientes/:id" element={<PacienteDetallePage />} />

            <Route path="citas" element={<CitasPage />} />

            <Route path={RUTA_HC} element={<HistoriaClinicaPage />} />
            <Route path={`${RUTA_HC}/:pacienteId`} element={<ExpedientePage />} />

            {NAV_ITEMS.filter((i) => !CLAVES_IMPLEMENTADAS.has(i.key)).map((i) => (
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
