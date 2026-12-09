// Espejo de backend/apps/finanzas/constants.py: solo oculta controles; la autoridad es el backend.
export const ROL = {
  GERENTE: 'Gerente General',
  ADMIN_MEDICINA: 'Admin Medicina',
  ADMIN_NUTRICION: 'Admin Nutrición',
  ADMIN_PSICOLOGIA: 'Admin Psicología',
  SECRETARIA: 'Administrador/Secretaria',
  ESPECIALISTA: 'Especialista Clínico',
  APODERADO: 'Apoderado/Paciente',
} as const

const ADMINS_AREA: string[] = [ROL.ADMIN_MEDICINA, ROL.ADMIN_NUTRICION, ROL.ADMIN_PSICOLOGIA]
const CAJA: string[] = [ROL.GERENTE, ROL.SECRETARIA]
const GESTION: string[] = [ROL.GERENTE, ...ADMINS_AREA, ROL.SECRETARIA]
const HONORARIOS_GESTION: string[] = [ROL.GERENTE, ...ADMINS_AREA]

export interface PermisosFinanzas {
  verCaja: boolean
  registrarPago: boolean
  validarVoucher: boolean // Administrador/Caja
  emitirComprobante: boolean
  gestionarConvenios: boolean
  verPaquetes: boolean
  crearPaquete: boolean
  verHonorarios: boolean
  gestionarHonorarios: boolean
}

export function nombreRol(rol: unknown): string {
  if (typeof rol === 'string') return rol
  if (rol && typeof rol === 'object') {
    const r = rol as Record<string, unknown>
    return String(r.nombre_rol ?? r.nombre ?? '')
  }
  return ''
}

export function permisosFinanzas(rol: unknown): PermisosFinanzas {
  const n = nombreRol(rol)
  const gestion = GESTION.includes(n)
  return {
    verCaja: gestion || n === ROL.APODERADO,
    registrarPago: gestion,
    validarVoucher: CAJA.includes(n),
    emitirComprobante: CAJA.includes(n),
    gestionarConvenios: CAJA.includes(n),
    verPaquetes: gestion || n === ROL.APODERADO,
    crearPaquete: gestion,
    verHonorarios: HONORARIOS_GESTION.includes(n) || n === ROL.ESPECIALISTA,
    gestionarHonorarios: HONORARIOS_GESTION.includes(n),
  }
}
