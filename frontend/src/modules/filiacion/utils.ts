import type { Paciente, Pretriaje } from './types'

// ───────── Catálogo de condiciones de riesgo (checklist del pre-triaje) ─────────
export interface CondicionRiesgo {
  clave: string
  etiqueta: string
  critica: boolean
}

export const CATALOGO_CONDICIONES: CondicionRiesgo[] = [
  { clave: 'epilepsia_severa', etiqueta: 'Epilepsia severa', critica: true },
  { clave: 'crisis_sensoriales', etiqueta: 'Crisis sensoriales agudas', critica: true },
  { clave: 'ideacion_suicida', etiqueta: 'Ideación suicida', critica: true },
  { clave: 'alergia_medicamentosa', etiqueta: 'Alergia medicamentosa', critica: true },
  { clave: 'asma', etiqueta: 'Asma', critica: false },
  { clave: 'alergia_alimentaria', etiqueta: 'Alergia alimentaria', critica: false },
  { clave: 'cardiopatia', etiqueta: 'Cardiopatía', critica: false },
  { clave: 'convulsiones_febriles', etiqueta: 'Convulsiones febriles', critica: false },
  { clave: 'trastorno_conducta', etiqueta: 'Trastorno de conducta', critica: false },
]

export const esCondicionCritica = (clave: string) =>
  CATALOGO_CONDICIONES.some((c) => c.clave === clave && c.critica)

export function etiquetaCondicion(clave: string): string {
  return CATALOGO_CONDICIONES.find((c) => c.clave === clave)?.etiqueta ?? clave.replace(/_/g, ' ')
}

// ───────── Fechas y edad ─────────
const pad = (n: number) => String(n).padStart(2, '0')
const aISO = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

export const hoyISO = () => aISO(new Date())

/** Fecha mínima de nacimiento para que el paciente tenga < 18 años. */
export function fechaMinimaMenor(): string {
  const h = new Date()
  return aISO(new Date(h.getFullYear() - 18, h.getMonth(), h.getDate() + 1))
}

export function calcularEdad(fechaISO: string, hoy: Date = new Date()): { anios: number; meses: number } | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(fechaISO)
  if (!m) return null
  const anio = Number(m[1])
  const mes = Number(m[2])
  const dia = Number(m[3])
  let meses = (hoy.getFullYear() - anio) * 12 + (hoy.getMonth() + 1 - mes)
  if (hoy.getDate() < dia) meses -= 1
  if (meses < 0) return null
  return { anios: Math.floor(meses / 12), meses: meses % 12 }
}

export const edadATexto = (e: { anios: number; meses: number } | null) =>
  e ? `${e.anios} años, ${e.meses} meses` : ''

export function formatearFecha(valor: string | null | undefined): string {
  if (!valor) return '—'
  if (/^\d{4}-\d{2}-\d{2}$/.test(valor)) return valor.split('-').reverse().join('/')
  const d = new Date(valor)
  return Number.isNaN(d.getTime()) ? valor : d.toLocaleDateString('es-PE')
}

export function formatearFechaHora(valor: string | null | undefined): string {
  if (!valor) return '—'
  const d = new Date(valor)
  return Number.isNaN(d.getTime())
    ? valor
    : d.toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' })
}

export function formatearFechaHoraUTC(valor: string | null | undefined): string {
  if (!valor) return '—'
  const d = new Date(valor)
  return Number.isNaN(d.getTime()) ? valor : `${d.toISOString().slice(0, 19).replace('T', ' ')} UTC`
}

export function formatearTamano(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// ───────── Pre-triaje: vista previa (el backend es la autoridad) ─────────
export function aNumero(valor: string | null | undefined): number | null {
  if (valor === null || valor === undefined || valor.trim() === '') return null
  const n = Number(valor.replace(',', '.'))
  return Number.isNaN(n) ? null : n
}

export function calcularImc(peso: string, talla: string): string {
  const p = aNumero(peso)
  const t = aNumero(talla)
  if (p === null || t === null || p <= 0 || t <= 0) return ''
  return (p / ((t / 100) * (t / 100))).toFixed(2)
}

export function motivosAlertaRoja(args: {
  temperatura: string
  saturacion: string
  condiciones: string[]
  riesgoManual?: string
}): string[] {
  const motivos: string[] = []
  for (const c of args.condiciones) if (esCondicionCritica(c)) motivos.push(etiquetaCondicion(c))
  const t = aNumero(args.temperatura)
  if (t !== null && t >= 38.5) motivos.push(`Temperatura ${t} °C (umbral ≥ 38.5)`)
  const s = aNumero(args.saturacion)
  if (s !== null && s < 92) motivos.push(`Saturación O₂ ${s} % (umbral < 92)`)
  if (args.riesgoManual === 'ROJO') motivos.push('Criterio clínico manual: ROJO')
  return motivos
}

/** ROJO sin condición crítica ni signo crítico = fue elevado manualmente por un clínico. */
export function esRojoManual(p: Pretriaje): boolean {
  if (p.clasificacion_urgencia !== 'ROJO') return false
  const t = aNumero(p.temperatura_c)
  const sinSignos = (t === null || t < 38.5) && (p.saturacion_o2 === null || p.saturacion_o2 >= 92)
  return p.condiciones_criticas.length === 0 && sinSignos
}

// ───────── Habilitación clínica ─────────
export function motivoBloqueoClinico(p: Paciente): string | null {
  if (p.estado_operativo === 'Inactivo') return 'El paciente está Inactivo: inicie primero el Reingreso.'
  if (!p.apoderado || p.apoderado.estado !== 'Activo') {
    return 'El paciente no tiene un apoderado activo vinculado.'
  }
  return null
}

// ───────── Descarga ─────────
export function descargarBlob(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
