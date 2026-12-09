import { Loader2 } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './auth/ProtectedRoute'
import MainLayout from './components/layout/MainLayout'
import { NAV_ITEMS } from './config/navigation'
import { ITEM_NAV_HC, RUTA_BASE_HC } from './modules/historia_clinica/rutas'

const LoginPage = lazy(() => import('./pages/LoginPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const SeguridadPage = lazy(() => import('./modules/gobernanza/SeguridadPage').then((modulo) => ({ default: modulo.SeguridadPage })))
const BIPage = lazy(() => import('./modules/gobernanza/BIPage').then((modulo) => ({ default: modulo.BIPage })))
const AuditoriaPage = lazy(() => import('./modules/gobernanza/OperacionesPage').then((modulo) => ({ default: modulo.AuditoriaPage })))
const NotificacionesPage = lazy(() => import('./modules/gobernanza/OperacionesPage').then((modulo) => ({ default: modulo.NotificacionesPage })))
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

// PKG-04: Telemedicina y Calidad (rutas autenticadas)
const TeleconsultaPage = lazy(() => import('./modules/telemedicina/pages/TeleconsultaPage'))
const TeleconsultaSalaPage = lazy(() => import('./modules/telemedicina/pages/TeleconsultaSalaPage'))
const CalidadDashboardPage = lazy(() => import('./modules/telemedicina/pages/CalidadDashboardPage'))
// PKG-04: rutas públicas (sin login)
const EncuestaPublicaPage = lazy(() => import('./modules/telemedicina/pages/EncuestaPublicaPage'))
const AccesoPublicoPage = lazy(() => import('./modules/telemedicina/pages/AccesoPublicoPage'))

// PKG-05: Paquetes, Caja/Facturación SUNAT y Honorarios
const CajaPagosPage = lazy(() => import('./modules/finanzas/pages/CajaPagosPage'))
const PaquetesPage = lazy(() => import('./modules/finanzas/pages/PaquetesPage'))
const HonorariosPage = lazy(() => import('./modules/finanzas/pages/HonorariosPage'))

// Rutas de PKG-05 (se excluyen del mapa de placeholders aunque el menú tenga ítems con esa ruta)
const RUTAS_FINANZAS = ['/finanzas/caja', '/finanzas/paquetes', '/finanzas/honorarios']

// Ítems del menú que ya tienen página real (el resto muestra el placeholder)
const CLAVES_IMPLEMENTADAS = new Set([
  'INICIO',
  'PACIENTES',
  'CITAS',
  'SEGURIDAD',
  'BI',
  'AUDITORIA',
  'NOTIFICACIONES',
  'TELECONSULTA',
  'CALIDAD',
  ...(ITEM_NAV_HC ? [ITEM_NAV_HC.key] : []),
])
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

        {/* PKG-04: rutas PÚBLICAS, fuera del guard de autenticación y del layout con menú */}
        <Route path="/encuesta/:token" element={<EncuestaPublicaPage />} />
        <Route path="/teleconsulta/acceso/:token" element={<AccesoPublicoPage />} />

        <Route element={<ProtectedRoute />}>
          <Route element={<MainLayout />}>
            <Route index element={<DashboardPage />} />

            <Route path="pacientes" element={<PacientesPage />} />
            <Route path="pacientes/campanas" element={<CampanasPage />} />
            <Route path="pacientes/:id" element={<PacienteDetallePage />} />

            <Route path="citas" element={<CitasPage />} />
            <Route path="gobernanza/seguridad" element={<SeguridadPage />} />
            <Route path="gobernanza/auditoria" element={<AuditoriaPage />} />
            <Route path="gobernanza/notificaciones" element={<NotificacionesPage />} />
            <Route path="gobernanza/bi" element={<BIPage />} />

            <Route path="teleconsulta" element={<TeleconsultaPage />} />
            <Route path="teleconsulta/sala/:citaId" element={<TeleconsultaSalaPage />} />
            <Route path="calidad" element={<CalidadDashboardPage />} />

            <Route path="finanzas/caja" element={<CajaPagosPage />} />
            <Route path="finanzas/paquetes" element={<PaquetesPage />} />
            <Route path="finanzas/honorarios" element={<HonorariosPage />} />

            <Route path={RUTA_HC} element={<HistoriaClinicaPage />} />
            <Route path={`${RUTA_HC}/:pacienteId`} element={<ExpedientePage />} />

            {NAV_ITEMS.filter((i) => !CLAVES_IMPLEMENTADAS.has(i.key) && !RUTAS_FINANZAS.includes(i.to)).map((i) => (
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
