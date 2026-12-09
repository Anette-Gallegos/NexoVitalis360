import type { EstadoCita } from './types'

const ZONA = 'America/Lima'

const fmtFechaHora = new Intl.DateTimeFormat('es-PE', {
  timeZone: ZONA, day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
})
const fmtHora = new Intl.DateTimeFormat('es-PE', { timeZone: ZONA, hour: '2-digit', minute: '2-digit' })
const fmtFecha = new Intl.DateTimeFormat('es-PE', { timeZone: ZONA, day: '2-digit', month: 'long', year: 'numeric' })

function aFecha(valor: string): Date {
  // 'YYYY-MM-DD' se interpreta a mediodía de Lima (UTC-5, sin horario de verano) para evitar desfases.
  return /^\d{4}-\d{2}-\d{2}$/.test(valor) ? new Date(`${valor}T12:00:00-05:00`) : new Date(valor)
}

export function formatoFechaHora(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = aFecha(iso)
  return Number.isNaN(d.getTime()) ? '—' : fmtFechaHora.format(d)
}

export function formatoHora(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = aFecha(iso)
  return Number.isNaN(d.getTime()) ? '—' : fmtHora.format(d)
}

export function formatoFecha(valor: string | null | undefined): string {
  if (!valor) return '—'
  const d = aFecha(valor)
  return Number.isNaN(d.getTime()) ? '—' : fmtFecha.format(d)
}

/** 3725 → "1:02:05"; 125 → "02:05". */
export function formatoCuenta(segundos: number): string {
  const total = Math.max(0, Math.floor(segundos))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const mm = String(m).padStart(2, '0')
  const ss = String(s).padStart(2, '0')
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

export async function copiarAlPortapapeles(texto: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(texto)
      return true
    }
  } catch {
    /* se usa el método alternativo */
  }
  try {
    const area = document.createElement('textarea')
    area.value = texto
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(area)
    return ok
  } catch {
    return false
  }
}

/** Solo permite http(s): evita `javascript:` u otros esquemas en redirecciones. */
export function urlSegura(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const u = new URL(url)
    return u.protocol === 'https:' || u.protocol === 'http:' ? u.toString() : null
  } catch {
    return null
  }
}

export const ETIQUETA_ESTADO: Record<EstadoCita, string> = {
  SOLICITADA: 'Solicitada',
  PENDIENTE: 'Pendiente',
  CONFIRMADA: 'Confirmada',
  EN_ATENCION: 'En atención',
  ATENDIDA: 'Atendida',
  CANCELADA: 'Cancelada',
  REPROGRAMADA: 'Reprogramada',
  NO_ASISTIO: 'No asistió',
}

export type TonoInsignia = 'neutro' | 'exito' | 'aviso' | 'peligro' | 'info'

export function tonoEstado(estado: string): TonoInsignia {
  switch (estado) {
    case 'CONFIRMADA':
    case 'ATENDIDA':
      return 'exito'
    case 'EN_ATENCION':
      return 'info'
    case 'PENDIENTE':
    case 'SOLICITADA':
    case 'REPROGRAMADA':
      return 'aviso'
    case 'CANCELADA':
    case 'NO_ASISTIO':
      return 'peligro'
    default:
      return 'neutro'
  }
}

export function etiquetaEstado(estado: string): string {
  return ETIQUETA_ESTADO[estado as EstadoCita] ?? estado
}

/** Rango CSAT → tono: ≥4 verde, ≥3 ámbar, <3 rojo. */
export function tonoCsat(valor: number | null): TonoInsignia {
  if (valor === null) return 'neutro'
  if (valor >= 4) return 'exito'
  if (valor >= 3) return 'aviso'
  return 'peligro'
}
