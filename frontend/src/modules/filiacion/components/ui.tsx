import { AlertTriangle, ChevronLeft, ChevronRight, Loader2, X } from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { mensajeDeError } from '@/api/errors'
import type { Clasificacion, EstadoOperativo } from '../types'

// ───────── Estilos reutilizables ─────────
export const inputCls =
  'w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 disabled:cursor-not-allowed disabled:bg-slate-100 read-only:bg-slate-50'
export const btnPrimario =
  'inline-flex items-center justify-center gap-2 rounded-md bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-50'
export const btnSecundario =
  'inline-flex items-center justify-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50'
export const btnPeligro =
  'inline-flex items-center justify-center gap-2 rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50'
export const btnIcono =
  'inline-flex items-center gap-1 rounded p-1.5 text-xs text-slate-600 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40'

export function Spinner({ className = 'h-5 w-5' }: { className?: string }) {
  return <Loader2 className={`animate-spin text-teal-600 ${className}`} aria-label="Cargando" />
}

export function AlertaFormulario({ mensaje, testid }: { mensaje: string | null; testid?: string }) {
  if (!mensaje) return null
  return (
    <div
      role="alert"
      data-testid={testid}
      className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
    >
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{mensaje}</span>
    </div>
  )
}

export function Campo(props: {
  etiqueta: string
  htmlFor?: string
  error?: string
  requerido?: boolean
  ayuda?: string
  className?: string
  children: ReactNode
}) {
  const { etiqueta, htmlFor, error, requerido, ayuda, className, children } = props
  return (
    <div className={className}>
      <label htmlFor={htmlFor} className="mb-1 block text-sm font-medium text-slate-700">
        {etiqueta}
        {requerido && <span className="text-red-600"> *</span>}
      </label>
      {children}
      {ayuda && !error && <p className="mt-1 text-xs text-slate-500">{ayuda}</p>}
      {error && (
        <p role="alert" className="mt-1 text-xs text-red-600">
          {error}
        </p>
      )}
    </div>
  )
}

// ───────── Badges ─────────
const COLOR_ESTADO: Record<EstadoOperativo, string> = {
  Activo: 'bg-green-100 text-green-800',
  Reingreso: 'bg-amber-100 text-amber-800',
  Inactivo: 'bg-slate-200 text-slate-700',
}

export function BadgeEstado({ estado }: { estado: EstadoOperativo }) {
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${COLOR_ESTADO[estado]}`}>
      {estado}
    </span>
  )
}

const COLOR_CLAS: Record<Clasificacion, string> = {
  ROJO: 'bg-red-100 text-red-800',
  AMARILLO: 'bg-amber-100 text-amber-800',
  VERDE: 'bg-green-100 text-green-800',
}

export function BadgeClasificacion({ valor }: { valor: Clasificacion }) {
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${COLOR_CLAS[valor]}`}>
      {valor}
    </span>
  )
}

export function Etiquetas({ texto, color = 'bg-teal-100 text-teal-800' }: { texto: string; color?: string }) {
  return <span className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-medium ${color}`}>{texto}</span>
}

// ───────── Modal accesible (portal, ESC, bloqueo de scroll, foco) ─────────
interface ModalProps {
  testid: string
  titulo: string
  onClose: () => void
  children: ReactNode
  ancho?: string
  /** false: un clic en el fondo no cierra (formularios cuyo estado no debe perderse). */
  cerrarConFondo?: boolean
}

export function Modal({ testid, titulo, onClose, children, ancho = 'max-w-2xl', cerrarConFondo = true }: ModalProps) {
  const tituloId = useId()
  const dialogoRef = useRef<HTMLDivElement>(null)
  const cerrarRef = useRef(onClose)
  cerrarRef.current = onClose

  useEffect(() => {
    const previo = document.activeElement as HTMLElement | null
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    dialogoRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') cerrarRef.current()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
      previo?.focus?.()
    }
  }, [])

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-4"
      onMouseDown={(e) => {
        if (cerrarConFondo && e.target === e.currentTarget) onClose()
      }}
    >
      <div
        ref={dialogoRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={tituloId}
        tabIndex={-1}
        data-testid={testid}
        className={`my-8 w-full ${ancho} rounded-lg bg-white shadow-xl outline-none`}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h2 id={tituloId} className="text-lg font-semibold text-slate-900">
            {titulo}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar"
            data-testid={`${testid}_CERRAR`}
            className="rounded p-1 text-slate-500 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="px-5 py-4">{children}</div>
      </div>
    </div>,
    document.body,
  )
}

/**
 * Cierre seguro: no cierra mientras se envía y pide confirmación si hay cambios sin guardar.
 * Cerrar nunca modifica el estado del servidor ni la caché: el borrador es local al modal.
 */
export function useCierreSeguro(
  sucio: boolean,
  enviando: boolean,
  onClose: () => void,
  alDescartar?: () => void,
) {
  return useCallback(() => {
    if (enviando) return
    if (sucio && !window.confirm('Hay cambios sin guardar. ¿Desea descartarlos y cerrar?')) return
    alDescartar?.()
    onClose()
  }, [sucio, enviando, onClose, alDescartar])
}

// ───────── Confirmación genérica (bajas lógicas) ─────────
interface ConfirmarProps {
  testid: string
  titulo: string
  mensaje: string
  textoConfirmar: string
  onConfirmar: () => Promise<unknown>
  onClose: () => void
}

export function ModalConfirmar({ testid, titulo, mensaje, textoConfirmar, onConfirmar, onClose }: ConfirmarProps) {
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const cerrar = useCierreSeguro(false, enviando, onClose)

  const confirmar = async () => {
    setEnviando(true)
    setError(null)
    try {
      await onConfirmar()
      onClose()
    } catch (e) {
      setError(mensajeDeError(e))
      setEnviando(false)
    }
  }

  return (
    <Modal testid={testid} titulo={titulo} onClose={cerrar} ancho="max-w-md">
      <div className="space-y-4">
        <p className="text-sm text-slate-700">{mensaje}</p>
        <AlertaFormulario mensaje={error} testid={`${testid}_ERROR`} />
        <div className="flex justify-end gap-2">
          <button type="button" className={btnSecundario} onClick={cerrar} disabled={enviando} data-testid={`${testid}_CANCELAR`}>
            Cancelar
          </button>
          <button type="button" className={btnPeligro} onClick={() => void confirmar()} disabled={enviando} data-testid={`${testid}_CONFIRMAR`}>
            {enviando && <Loader2 className="h-4 w-4 animate-spin" />}
            {textoConfirmar}
          </button>
        </div>
      </div>
    </Modal>
  )
}

// ───────── Paginación server-side (25 filas) ─────────
export function Paginacion(props: {
  testid: string
  page: number
  count: number
  onCambiar: (page: number) => void
  pageSize?: number
}) {
  const { testid, page, count, onCambiar, pageSize = 25 } = props
  const total = Math.max(1, Math.ceil(count / pageSize))
  const desde = count === 0 ? 0 : (page - 1) * pageSize + 1
  const hasta = Math.min(page * pageSize, count)
  return (
    <div className="flex items-center justify-between border-t border-slate-200 px-3 py-2 text-sm text-slate-600" data-testid={testid}>
      <span data-testid={`${testid}_RESUMEN`}>
        {desde}–{hasta} de {count}
      </span>
      <div className="flex items-center gap-2">
        <button type="button" className={btnIcono} disabled={page <= 1} onClick={() => onCambiar(page - 1)} aria-label="Página anterior" data-testid={`${testid}_ANT`}>
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span>
          Página {page} de {total}
        </span>
        <button type="button" className={btnIcono} disabled={page >= total} onClick={() => onCambiar(page + 1)} aria-label="Página siguiente" data-testid={`${testid}_SIG`}>
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}
