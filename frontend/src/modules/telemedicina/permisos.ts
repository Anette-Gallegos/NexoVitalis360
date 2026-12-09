/** Replica la matriz del backend solo para mostrar/ocultar controles. La autoridad es el backend. */
export const ROL = {
  GERENTE: 'Gerente General',
  ADMIN_MEDICINA: 'Admin Medicina',
  ADMIN_NUTRICION: 'Admin Nutrición',
  ADMIN_PSICOLOGIA: 'Admin Psicología',
  SECRETARIA: 'Administrador/Secretaria',
  ESPECIALISTA: 'Especialista Clínico',
  APODERADO: 'Apoderado/Paciente',
} as const

const ADMINISTRADORES: readonly string[] = [ROL.GERENTE, ROL.ADMIN_MEDICINA, ROL.ADMIN_NUTRICION, ROL.ADMIN_PSICOLOGIA]

export interface PermisosTele {
  verSala: boolean
  /** Aprovisionar/reintentar la sala. */
  gestionarSala: boolean
  /** Iniciar y finalizar la sesión (solo el especialista de la cita). */
  controlarSesion: boolean
  /** Regenerar enlace por contingencia (ILA-0053). */
  contingencia: boolean
  verCalidad: boolean
  esFamilia: boolean
}

export function permisosTele(rol: string | null | undefined): PermisosTele {
  const esEspecialista = rol === ROL.ESPECIALISTA
  const esAdmin = !!rol && ADMINISTRADORES.includes(rol)
  const esSecretaria = rol === ROL.SECRETARIA
  const esFamilia = rol === ROL.APODERADO
  return {
    verSala: esEspecialista || esAdmin || esSecretaria || esFamilia,
    gestionarSala: esEspecialista || esAdmin || esSecretaria,
    controlarSesion: esEspecialista,
    contingencia: esEspecialista || esAdmin,
    verCalidad: esAdmin,
    esFamilia,
  }
}
