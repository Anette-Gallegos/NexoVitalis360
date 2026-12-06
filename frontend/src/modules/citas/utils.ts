import type { AreaClinica, EstadoCita, EstadoSlot, Modalidad } from './types'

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

export const ETIQUETA_AREA: Record<AreaClinica, string> = {
  MEDICINA: 'Medicina',
  PSICOLOGIA: 'Psicología',
  NUTRICION: 'Nutrición',
  LENGUAJE: 'Lenguaje',
  ESTIMULACION: 'Estimulación',
}

export const CLASE_ESTADO: Record<EstadoCita, string> = {
  SOLICITADA: 'bg-slate-100 text-slate-700 border-slate-300',
  PENDIENTE: 'bg-amber-100 text-amber-800 border-amber-300',
  CONFIRMADA: 'bg-blue-100 text-blue-800 border-blue-300',
  EN_ATENCION: 'bg-violet-100 text-violet-800 border-violet-300',
  ATENDIDA: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  CANCELADA: 'bg-rose-100 text-rose-800 border-rose-300',
  REPROGRAMADA: 'bg-orange-100 text-orange-800 border-orange-300',
  NO_ASISTIO: 'bg-gray-200 text-gray-700 border-gray-400',
}

export const ETIQUETA_MODALIDAD: Record<Modalidad, string> = {
  PRESENCIAL: 'Presencial',
  VIRTUAL: 'Virtual',
  DOMICILIO: 'Domicilio',
}

export const ETIQUETA_SLOT: Record<EstadoSlot, string> = {
  LIBRE: 'Libre',
  RESERVADO_TEMP: 'Reservado (temporal)',
  OCUPADO: 'Ocupado',
  BLOQUEADO: 'Bloqueado',
}

export const CLASE_SLOT: Record<EstadoSlot, string> = {
  LIBRE: 'bg-emerald-50 text-emerald-800 border-emerald-300',
  RESERVADO_TEMP: 'bg-amber-50 text-amber-800 border-amber-300',
  OCUPADO: 'bg-blue-100 text-blue-900 border-blue-300',
  BLOQUEADO: 'bg-slate-200 text-slate-700 border-slate-400',
}

/** Grafo de la máquina de 8 estados (EDU-0013). Los estados terminales no tienen salidas. */
export const TRANSICIONES: Record<EstadoCita, EstadoCita[]> = {
  SOLICITADA: ['PENDIENTE', 'CONFIRMADA', 'CANCELADA'],
  PENDIENTE: ['CONFIRMADA', 'CANCELADA', 'REPROGRAMADA'],
  CONFIRMADA: ['EN_ATENCION', 'CANCELADA', 'REPROGRAMADA', 'NO_ASISTIO'],
  EN_ATENCION: ['ATENDIDA'],
  ATENDIDA: [],
  CANCELADA: [],
  REPROGRAMADA: [],
  NO_ASISTIO: [],
}

// ───────── Fechas (Perú es UTC-5 todo el año, sin horario de verano) ─────────
const MS_HORA = 3_600_000
const OFFSET_LIMA_MS = -5 * MS_HORA

export function ahoraLima(ms: number = Date.now()): { fecha: string; minutos: number } {
  const d = new Date(ms + OFFSET_LIMA_MS)
  return { fecha: d.toISOString().slice(0, 10), minutos: d.getUTCHours() * 60 + d.getUTCMinutes() }
}

export const hoyLima = (): string => ahoraLima().fecha

export function sumarDias(fecha: string, dias: number): string {
  const d = new Date(`${fecha}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + dias)
  return d.toISOString().slice(0, 10)
}

export function lunesDe(fecha: string): string {
  const d = new Date(`${fecha}T00:00:00Z`)
  return sumarDias(fecha, -((d.getUTCDay() + 6) % 7))
}

export function inicioCitaMs(fecha: string, hora: string): number {
  return new Date(`${fecha}T${hora.slice(0, 5)}:00-05:00`).getTime()
}

export const formatoHora = (hora: string): string => hora.slice(0, 5)

export function formatoFechaLarga(fecha: string): string {
  return new Intl.DateTimeFormat('es-PE', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(`${fecha}T00:00:00Z`))
}

export function formatoFechaCorta(fecha: string): string {
  return new Intl.DateTimeFormat('es-PE', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  }).format(new Date(`${fecha}T00:00:00Z`))
}

export function formatoFechaHora(iso: string): string {
  return new Intl.DateTimeFormat('es-PE', {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'America/Lima',
  }).format(new Date(iso))
}

export function formatoMmSs(segundos: number): string {
  const m = Math.floor(segundos / 60)
  const s = segundos % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export function minutosDe(hhmm: string): number {
  const [h, m] = hhmm.split(':').map(Number)
  return (h ?? 0) * 60 + (m ?? 0)
}