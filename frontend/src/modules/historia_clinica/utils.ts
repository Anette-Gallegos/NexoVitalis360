import { useEffect, useState } from 'react'
import type { AreaClinica } from './types'

const TZ = 'America/Lima'

/** Fecha-hora ISO (UTC) → hora de Lima. */
export function formatoFechaHora(iso?: string | null): string {
  if (!iso) return '—'
  return new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeStyle: 'short', timeZone: TZ }).format(new Date(iso))
}

export function formatoFecha(iso?: string | null): string {
  if (!iso) return '—'
  return new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeZone: TZ }).format(new Date(iso))
}

/** Fecha civil "YYYY-MM-DD" (sin zona): evita el desfase de un día al parsear como UTC. */
export function formatoFechaCivil(ymd?: string | null): string {
  if (!ymd) return '—'
  const [y, m, d] = ymd.split('-').map(Number)
  if (!y || !m || !d) return ymd
  return new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium' }).format(new Date(y, m - 1, d))
}

export function msRestantes(venceIso: string, ahora: number): number {
  return new Date(venceIso).getTime() - ahora
}

export function textoRestante(ms: number): string {
  if (ms <= 0) return 'vencida'
  const min = Math.floor(ms / 60_000)
  const h = Math.floor(min / 60)
  const m = min % 60
  return h > 0 ? `${h} h ${String(m).padStart(2, '0')} min` : `${m} min`
}

export const ETIQUETA_AREA: Record<AreaClinica, string> = {
  MEDICINA: 'Pediatría / Medicina',
  PSICOLOGIA: 'Psicología',
  NUTRICION: 'Nutrición',
  LENGUAJE: 'Terapia de Lenguaje',
  ESTIMULACION: 'Estimulación',
}

export function formatoBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

export function useDebounce<T>(valor: T, ms = 300): T {
  const [v, setV] = useState(valor)
  useEffect(() => {
    const id = window.setTimeout(() => setV(valor), ms)
    return () => window.clearTimeout(id)
  }, [valor, ms])
  return v
}

export function useAhora(intervaloMs = 30_000): number {
  const [ahora, setAhora] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setAhora(Date.now()), intervaloMs)
    return () => window.clearInterval(id)
  }, [intervaloMs])
  return ahora
}
