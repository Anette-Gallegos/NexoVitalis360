/**
 * Replica la matriz de roles del backend SOLO para mostrar/ocultar controles.
 * La autoridad es siempre el backend (apps/historia_clinica/permissions.py).
 */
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

export interface PermisosHC {
  puedeAcceder: boolean
  esEspecialista: boolean
  esSecretaria: boolean
  veContenidoClinico: boolean
  puedeAdjuntarDocumentos: boolean
  puedeGestionarDerivaciones: boolean
  esGerente: boolean
}

export function permisosHC(rol: string | undefined | null): PermisosHC {
  const r = rol ?? ''
  const esEspecialista = r === ROL.ESPECIALISTA
  const esSecretaria = r === ROL.SECRETARIA
  const esGerente = r === ROL.GERENTE
  const esAdminArea = ADMINS_AREA.includes(r)
  return {
    puedeAcceder: r !== '' && r !== ROL.APODERADO,
    esEspecialista,
    esSecretaria,
    esGerente,
    veContenidoClinico: esEspecialista || esGerente || esAdminArea,
    puedeAdjuntarDocumentos: esEspecialista || esGerente || esAdminArea,
    puedeGestionarDerivaciones: esGerente || esSecretaria || esAdminArea,
  }
}
