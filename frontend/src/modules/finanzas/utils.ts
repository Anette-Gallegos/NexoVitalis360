import type { EstadoLiquidacion, EstadoPaquete, EstadoSunat, MedioPago, TipoComprobante } from './types'

const TZ = 'America/Lima'

export const ETIQUETA_MEDIO: Record<MedioPago, string> = {
  EFECTIVO: 'Efectivo', TARJETA: 'Tarjeta', TRANSFERENCIA: 'Transferencia', YAPE_PLIN: 'Yape / Plin',
}
export const MEDIOS_CON_VOUCHER: MedioPago[] = ['TRANSFERENCIA', 'YAPE_PLIN']
export const ETIQUETA_PAQUETE: Record<EstadoPaquete, string> = {
  ACTIVO: 'Activo', PENDIENTE_PAGO: 'Pendiente de pago', AGOTADO: 'Agotado', VENCIDO: 'Vencido',
}
export const ETIQUETA_COMPROBANTE: Record<TipoComprobante, string> = { BOLETA: 'Boleta', FACTURA: 'Factura' }
export const ETIQUETA_SUNAT: Record<EstadoSunat, string> = {
  PENDIENTE: 'Pendiente', EMITIDO: 'Emitido', ACEPTADO: 'Aceptado', RECHAZADO: 'Rechazado',
}
export const ETIQUETA_LIQUIDACION: Record<EstadoLiquidacion, string> = {
  CALCULADA: 'Calculada', APROBADA: 'Aprobada', PAGADA: 'Pagada',
}

export const num = (v: string | number | null | undefined): number => {
  const n = typeof v === 'number' ? v : Number.parseFloat(String(v ?? '').replace(',', '.'))
  return Number.isFinite(n) ? n : 0
}

export const soles = (v: string | number | null | undefined): string =>
  new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' }).format(num(v))

/** YYYY-MM-DD de hoy en Lima. */
export const hoyLima = (): string => new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(new Date())
export const periodoActual = (): string => hoyLima().slice(0, 7)

/** "2026-11-03" -> "03/11/2026" sin pasar por Date (evita desfases de zona horaria). */
export const formatoFecha = (iso: string | null | undefined): string => {
  if (!iso) return '—'
  const [a, m, d] = iso.slice(0, 10).split('-')
  return `${d}/${m}/${a}`
}

export const formatoFechaHora = (iso: string | null | undefined): string =>
  iso
    ? new Intl.DateTimeFormat('es-PE', { dateStyle: 'short', timeStyle: 'short', timeZone: TZ }).format(new Date(iso))
    : '—'

/**
 * IGV 18 % con aritmética entera (mismo redondeo half-up que el backend):
 * subtotal = round(total / 1.18, 2); igv = total - subtotal.
 */
export function calcularIgv(total: string | number): { subtotal: number; igv: number; total: number } {
  const centavos = Math.round(num(total) * 100)
  const subCent = Math.floor((centavos * 100 + 59) / 118)
  return { subtotal: subCent / 100, igv: (centavos - subCent) / 100, total: centavos / 100 }
}

export function porcentajeUsado(restantes: number, totales: number): number {
  return totales > 0 ? Math.max(0, Math.min(100, Math.round((restantes / totales) * 100))) : 0
}

export function guardarArchivo(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
