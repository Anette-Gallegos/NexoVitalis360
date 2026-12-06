import type { AreaClinica, EstadoCita } from './types'
import { TRANSICIONES, ahoraLima, inicioCitaMs } from './utils'

export const ROL = {
  GERENTE: 'Gerente General',
  ADMIN_MEDICINA: 'Admin Medicina',
  ADMIN_NUTRICION: 'Admin Nutrición',
  ADMIN_PSICOLOGIA: 'Admin Psicología',
  SECRETARIA: 'Administrador/Secretaria',
  ESPECIALISTA: 'Especialista Clínico',
  APODERADO: 'Apoderado/Paciente',
} as const

const ROLES_ADMIN: string[] = [
  ROL.GERENTE,
  ROL.ADMIN_MEDICINA,
  ROL.ADMIN_NUTRICION,
  ROL.ADMIN_PSICOLOGIA,
  ROL.SECRETARIA,
]
// Espejo de ROLES_EXCEPCION_REPROGRAMACION del backend
const ROLES_EXCEPCION: string[] = [ROL.GERENTE, ROL.SECRETARIA]

const TRANSICIONES_ESPECIALISTA: EstadoCita[] = ['EN_ATENCION', 'ATENDIDA', 'NO_ASISTIO']
const TRANSICIONES_APODERADO: EstadoCita[] = ['CANCELADA']

export function permisosDe(rol: string | undefined) {
  const r = rol ?? ''
  const esAdmin = ROLES_ADMIN.includes(r)
  const esEspecialista = r === ROL.ESPECIALISTA
  const esApoderado = r === ROL.APODERADO
  return {
    esAdmin,
    esEspecialista,
    esApoderado,
    puedeAgendar: esAdmin || esEspecialista || esApoderado,
    puedeGestionar: esAdmin,
    puedeVerGestion: esAdmin || esEspecialista,
  }
}

/** Transiciones que el rol puede disparar desde `estado` (REPROGRAMADA va por su propio flujo). */
export function transicionesPermitidas(rol: string | undefined, estado: EstadoCita): EstadoCita[] {
  const { esAdmin, esEspecialista, esApoderado } = permisosDe(rol)
  const grafo = TRANSICIONES[estado].filter((e) => e !== 'REPROGRAMADA')
  if (esAdmin) return grafo
  if (esEspecialista) return grafo.filter((e) => TRANSICIONES_ESPECIALISTA.includes(e))
  if (esApoderado) return grafo.filter((e) => TRANSICIONES_APODERADO.includes(e))
  return []
}

export function puedeReprogramar(rol: string | undefined, estado: EstadoCita): boolean {
  const { esAdmin, esApoderado } = permisosDe(rol)
  return (esAdmin || esApoderado) && (estado === 'PENDIENTE' || estado === 'CONFIRMADA')
}

// ───────── Regla de reprogramación (EDU-0012), espejo del backend ─────────
export interface VentanaReprogramacion {
  estado: 'NORMAL' | 'EXCEPCION' | 'BLOQUEADA'
  horas: number
  mensaje: string
  minMotivo: number
}

export function evaluarVentana(
  fecha: string,
  hora: string,
  rol: string | undefined,
  ahoraMs: number,
): VentanaReprogramacion {
  const horas = (inicioCitaMs(fecha, hora) - ahoraMs) / 3_600_000
  const h = horas.toFixed(1)
  if (horas <= 0) {
    return {
      estado: 'BLOQUEADA',
      horas,
      mensaje: 'La cita ya inició o ya pasó: no puede reprogramarse.',
      minMotivo: 3,
    }
  }
  if (horas >= 24) {
    return {
      estado: 'NORMAL',
      horas,
      mensaje: `Faltan ${h} h: reprogramación permitida (mínimo 24 h de anticipación).`,
      minMotivo: 3,
    }
  }
  const local = ahoraLima(ahoraMs)
  if (local.fecha !== fecha || local.minutos >= 8 * 60) {
    return {
      estado: 'BLOQUEADA',
      horas,
      mensaje: `Faltan ${h} h (menos de 24). Solo se admite caso fortuito registrado el mismo día de la cita, antes de las 08:00 a. m. (hora de Lima).`,
      minMotivo: 3,
    }
  }
  if (!ROLES_EXCEPCION.includes(rol ?? '')) {
    return {
      estado: 'BLOQUEADA',
      horas,
      mensaje:
        'Excepción de caso fortuito disponible, pero solo puede registrarla Gerente General o Administrador/Secretaria.',
      minMotivo: 15,
    }
  }
  return {
    estado: 'EXCEPCION',
    horas,
    mensaje: `Faltan ${h} h: excepción de caso fortuito (antes de las 08:00 a. m.). El motivo debe tener al menos 15 caracteres.`,
    minMotivo: 15,
  }
}

// Espejo de AREA_POR_ADMIN del backend: un admin de área solo crea especialidades de su área.
const AREA_POR_ADMIN: Record<string, AreaClinica> = {
  [ROL.ADMIN_MEDICINA]: 'MEDICINA',
  [ROL.ADMIN_NUTRICION]: 'NUTRICION',
  [ROL.ADMIN_PSICOLOGIA]: 'PSICOLOGIA',
}
const TODAS_LAS_AREAS: AreaClinica[] = ['MEDICINA', 'PSICOLOGIA', 'NUTRICION', 'LENGUAJE', 'ESTIMULACION']

export function areasPermitidas(rol: string | undefined): AreaClinica[] {
  const r = rol ?? ''
  if (r === ROL.GERENTE || r === ROL.SECRETARIA) return TODAS_LAS_AREAS
  const area = AREA_POR_ADMIN[r]
  return area ? [area] : []
}
