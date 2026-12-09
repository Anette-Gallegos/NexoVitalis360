import type { EstadoLiquidacion, EstadoPaquete, EstadoSunat } from '../types'
import { ETIQUETA_LIQUIDACION, ETIQUETA_PAQUETE, ETIQUETA_SUNAT } from '../utils'

const BASE = 'inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-semibold'

// Clases completas (no construidas dinámicamente) para que Tailwind las detecte.
const CLASE_PAQUETE: Record<EstadoPaquete, string> = {
  ACTIVO: 'border-emerald-300 bg-emerald-50 text-emerald-800',
  PENDIENTE_PAGO: 'border-amber-300 bg-amber-50 text-amber-800',
  AGOTADO: 'border-slate-300 bg-slate-100 text-slate-700',
  VENCIDO: 'border-red-300 bg-red-50 text-red-700',
}
const CLASE_SUNAT: Record<EstadoSunat, string> = {
  PENDIENTE: 'border-amber-300 bg-amber-50 text-amber-800',
  EMITIDO: 'border-sky-300 bg-sky-50 text-sky-800',
  ACEPTADO: 'border-emerald-300 bg-emerald-50 text-emerald-800',
  RECHAZADO: 'border-red-300 bg-red-50 text-red-700',
}
const CLASE_LIQ: Record<EstadoLiquidacion, string> = {
  CALCULADA: 'border-sky-300 bg-sky-50 text-sky-800',
  APROBADA: 'border-amber-300 bg-amber-50 text-amber-800',
  PAGADA: 'border-emerald-300 bg-emerald-50 text-emerald-800',
}

export function BadgePaquete({ estado, testId }: { estado: EstadoPaquete; testId?: string }) {
  return (
    <span data-testid={testId} className={`${BASE} ${CLASE_PAQUETE[estado]}`}>
      {ETIQUETA_PAQUETE[estado]}
    </span>
  )
}

export function BadgeSunat({ estado, testId }: { estado: EstadoSunat | null; testId?: string }) {
  if (!estado) return <span className="text-xs text-slate-400">Sin comprobante</span>
  return (
    <span data-testid={testId} className={`${BASE} ${CLASE_SUNAT[estado]}`}>
      {ETIQUETA_SUNAT[estado]}
    </span>
  )
}

export function BadgeLiquidacion({ estado, testId }: { estado: EstadoLiquidacion; testId?: string }) {
  return (
    <span data-testid={testId} className={`${BASE} ${CLASE_LIQ[estado]}`}>
      {ETIQUETA_LIQUIDACION[estado]}
    </span>
  )
}

export function BadgeValidacion({ validado }: { validado: boolean }) {
  return (
    <span
      className={`${BASE} ${validado ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : 'border-amber-300 bg-amber-50 text-amber-800'}`}
    >
      {validado ? 'Validado' : 'Pendiente de validar'}
    </span>
  )
}
