import {
  BarChart3,
  Bell,
  CalendarDays,
  ClipboardList,
  Home,
  Receipt,
  ScrollText,
  ShieldCheck,
  Users,
  Video,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  key: string
  label: string
  to: string
  icon: LucideIcon
  /** Nivel mínimo de rol (TB_ROLES.nivel_acceso) para ver la opción. 
   * El backend sigue siendo la autoridad. */
  minNivel: number
  paquete: string
  grupo: 'Operación' | 'Gobernanza'
}

export const NAV_ITEMS: NavItem[] = [
  { key: 'INICIO', label: 'Inicio', to: '/', icon: Home, minNivel: 10, paquete: 'Core', grupo: 'Operación' },
  { key: 'PACIENTES', label: 'Pacientes y Pre-Triaje', to: '/pacientes', icon: Users, minNivel: 50, paquete: 'PKG-01', grupo: 'Operación' },
  { key: 'CITAS', label: 'Citas y Agendas', to: '/citas', icon: CalendarDays, minNivel: 10, paquete: 'PKG-02', grupo: 'Operación' },
  { key: 'HISTORIA', label: 'Historia Clínica', to: '/historia-clinica', icon: ClipboardList, minNivel: 50, paquete: 'PKG-03', grupo: 'Operación' },
  { key: 'TELECONSULTA', label: 'Teleconsulta', to: '/teleconsulta', icon: Video, minNivel: 10, paquete: 'PKG-04', grupo: 'Operación' },
  { key: 'PAGOS', label: 'Pagos y Facturación', to: '/pagos', icon: Receipt, minNivel: 60, paquete: 'PKG-05', grupo: 'Operación' },
  { key: 'NOTIFICACIONES', label: 'Notificaciones', to: '/gobernanza/notificaciones', icon: Bell, minNivel: 60, paquete: 'PKG-06', grupo: 'Gobernanza' },
  { key: 'BI', label: 'BI Gerencial', to: '/gobernanza/bi', icon: BarChart3, minNivel: 80, paquete: 'PKG-06', grupo: 'Gobernanza' },
  { key: 'AUDITORIA', label: 'Auditoría Forense', to: '/gobernanza/auditoria', icon: ScrollText, minNivel: 100, paquete: 'PKG-06', grupo: 'Gobernanza' },
  { key: 'SEGURIDAD', label: 'Usuarios y RBAC', to: '/gobernanza/seguridad', icon: ShieldCheck, minNivel: 100, paquete: 'PKG-06', grupo: 'Gobernanza' },
]