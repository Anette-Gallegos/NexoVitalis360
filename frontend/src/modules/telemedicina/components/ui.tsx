import { AlertTriangle, CheckCircle2, Info, Loader2, XOctagon } from 'lucide-react'
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ButtonHTMLAttributes,
  type ReactNode,
} from 'react'
import type { ErrorTele } from '../errores'
import type { TonoInsignia } from '../utils'

// ───────────────────────── Modal accesible ─────────────────────────
const FOCUSABLES =
  'a[href],button:not([disabled]),textarea:not([disabled]),input:not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])'

interface ModalProps {
  titulo: string
  onClose: () => void
  children: ReactNode
  testId?: string
  /** Si es false, el clic en el fondo no cierra (formularios con datos). */
  cerrarConFondo?: boolean
  ancho?: string
  zIndex?: string
}

export function Modal({
  titulo,
  onClose,
  children,
  testId,
  cerrarConFondo = true,
  ancho = 'max-w-lg',
  zIndex = 'z-50',
}: ModalProps) {
  const refPanel = useRef<HTMLDivElement>(null)
  const idTitulo = useId()

  useEffect(() => {
    const previo = document.activeElement as HTMLElement | null
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    refPanel.current?.focus()
    return () => {
      document.body.style.overflow = overflow
      previo?.focus?.()
    }
  }, [])

  const alTeclear = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape') {
      e.stopPropagation()
      onClose()
      return
    }
    if (e.key !== 'Tab' || !refPanel.current) return
    const items = Array.from(refPanel.current.querySelectorAll<HTMLElement>(FOCUSABLES))
    const primero = items[0]
    const ultimo = items[items.length - 1]
    if (!primero || !ultimo) {
      e.preventDefault()
      return
    }
    if (e.shiftKey && document.activeElement === primero) {
      e.preventDefault()
      ultimo.focus()
    } else if (!e.shiftKey && document.activeElement === ultimo) {
      e.preventDefault()
      primero.focus()
    }
  }

  return (
    <div
      className={`fixed inset-0 ${zIndex} flex items-end justify-center bg-slate-900/50 p-0 sm:items-center sm:p-4`}
      onMouseDown={(e) => {
        if (cerrarConFondo && e.target === e.currentTarget) onClose()
      }}
    >
      <div
        ref={refPanel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={idTitulo}
        tabIndex={-1}
        data-testid={testId}
        onKeyDown={alTeclear}
        className={`max-h-[92vh] w-full ${ancho} overflow-y-auto rounded-t-xl bg-white shadow-xl outline-none sm:rounded-xl`}
      >
        <div className="sticky top-0 flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">
          <h2 id={idTitulo} className="text-base font-semibold text-slate-900">
            {titulo}
          </h2>
          <button
            type="button"
            aria-label="Cerrar"
            onClick={onClose}
            className="rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            ✕
          </button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  )
}

// ───────────────────────── Botón de envío (type=submit) ─────────────────────────
interface BotonEnvioProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  cargando?: boolean
  tono?: 'primario' | 'peligro'
}

export function BotonEnvio({ cargando = false, tono = 'primario', disabled, children, className = '', ...resto }: BotonEnvioProps) {
  const color =
    tono === 'peligro'
      ? 'bg-rose-600 hover:bg-rose-700 focus-visible:ring-rose-500'
      : 'bg-teal-600 hover:bg-teal-700 focus-visible:ring-teal-500'
  return (
    <button
      type="submit"
      disabled={disabled || cargando}
      className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 ${color} ${className}`}
      {...resto}
    >
      {cargando && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
      {children}
    </button>
  )
}

// ───────────────────────── Alertas ─────────────────────────
const ESTILOS_ALERTA: Record<'info' | 'exito' | 'aviso' | 'peligro', string> = {
  info: 'border-sky-300 bg-sky-50 text-sky-900',
  exito: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  aviso: 'border-amber-300 bg-amber-50 text-amber-900',
  peligro: 'border-rose-300 bg-rose-50 text-rose-900',
}

export function Alerta({
  tono,
  children,
  testId,
  titulo,
}: {
  tono: 'info' | 'exito' | 'aviso' | 'peligro'
  children: ReactNode
  testId?: string
  titulo?: string
}) {
  const Icono = tono === 'exito' ? CheckCircle2 : tono === 'peligro' ? XOctagon : tono === 'aviso' ? AlertTriangle : Info
  return (
    <div
      role={tono === 'peligro' || tono === 'aviso' ? 'alert' : 'status'}
      data-testid={testId}
      className={`flex gap-3 rounded-md border p-3 text-sm ${ESTILOS_ALERTA[tono]}`}
    >
      <Icono className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <div className="min-w-0 space-y-0.5">
        {titulo && <p className="font-semibold">{titulo}</p>}
        <div>{children}</div>
      </div>
    </div>
  )
}

export function BloqueError({ error, testId }: { error: ErrorTele | null | undefined; testId?: string }) {
  if (!error) return null
  return (
    <div
      role="alert"
      data-testid={testId}
      className="flex gap-3 rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900"
    >
      <XOctagon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        <p>{error.mensaje}</p>
        {error.codigo && error.status !== 0 && <p className="mt-0.5 font-mono text-xs text-rose-700/80">{error.codigo}</p>}
      </div>
    </div>
  )
}

// ───────────────────────── Insignias ─────────────────────────
const ESTILOS_INSIGNIA: Record<TonoInsignia, string> = {
  neutro: 'bg-slate-100 text-slate-700',
  exito: 'bg-emerald-100 text-emerald-800',
  aviso: 'bg-amber-100 text-amber-800',
  peligro: 'bg-rose-100 text-rose-800',
  info: 'bg-sky-100 text-sky-800',
}

export function Insignia({ tono, children, testId }: { tono: TonoInsignia; children: ReactNode; testId?: string }) {
  return (
    <span
      data-testid={testId}
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${ESTILOS_INSIGNIA[tono]}`}
    >
      {children}
    </span>
  )
}

// ───────────────────────── Confirmación y cierre seguro ─────────────────────────
interface ConfirmacionProps {
  titulo: string
  mensaje: ReactNode
  textoConfirmar: string
  textoCancelar?: string
  onConfirmar: () => void
  onCancelar: () => void
  cargando?: boolean
  tono?: 'primario' | 'peligro'
  testId?: string
}

export function ModalConfirmacion({
  titulo,
  mensaje,
  textoConfirmar,
  textoCancelar = 'Cancelar',
  onConfirmar,
  onCancelar,
  cargando = false,
  tono = 'primario',
  testId,
}: ConfirmacionProps) {
  return (
    <Modal titulo={titulo} onClose={cargando ? () => undefined : onCancelar} testId={testId} ancho="max-w-md" zIndex="z-[60]" cerrarConFondo={false}>
      <div className="space-y-4">
        <div className="text-sm text-slate-700">{mensaje}</div>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={onCancelar}
            disabled={cargando}
            className="min-h-[44px] rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 disabled:opacity-60"
          >
            {textoCancelar}
          </button>
          <button
            type="button"
            onClick={onConfirmar}
            disabled={cargando}
            className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:opacity-60 ${
              tono === 'peligro' ? 'bg-rose-600 hover:bg-rose-700 focus-visible:ring-rose-500' : 'bg-teal-600 hover:bg-teal-700 focus-visible:ring-teal-500'
            }`}
          >
            {cargando && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            {textoConfirmar}
          </button>
        </div>
      </div>
    </Modal>
  )
}

interface CierreSeguroOpciones {
  hayCambios: boolean
  enviando: boolean
  onClose: () => void
}

/**
 * No cierra mientras se envía y pide confirmación si hay cambios sin guardar.
 * Además advierte al intentar cerrar o recargar la pestaña con cambios pendientes.
 */
export function useCierreSeguro({ hayCambios, enviando, onClose }: CierreSeguroOpciones) {
  const [confirmando, setConfirmando] = useState(false)

  useEffect(() => {
    if (!hayCambios) return
    const avisar = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', avisar)
    return () => window.removeEventListener('beforeunload', avisar)
  }, [hayCambios])

  const solicitarCierre = useCallback(() => {
    if (enviando) return
    if (hayCambios) setConfirmando(true)
    else onClose()
  }, [enviando, hayCambios, onClose])

  const descartar = useCallback(() => {
    setConfirmando(false)
    onClose()
  }, [onClose])

  const seguirEditando = useCallback(() => setConfirmando(false), [])

  return { solicitarCierre, confirmando, descartar, seguirEditando }
}

// ───────────────────────── Layout de páginas públicas ─────────────────────────
/** Evita fugas del token por Referer y la indexación de páginas con enlaces personales. */
function useEntornoPublico() {
  useEffect(() => {
    const metas = [
      Object.assign(document.createElement('meta'), { name: 'referrer', content: 'no-referrer' }),
      Object.assign(document.createElement('meta'), { name: 'robots', content: 'noindex, nofollow' }),
    ]
    metas.forEach((m) => document.head.appendChild(m))
    return () => metas.forEach((m) => m.remove())
  }, [])
}

export function LayoutPublico({ children, testId }: { children: ReactNode; testId?: string }) {
  useEntornoPublico()
  return (
    <div data-testid={testId} className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-lg items-center gap-2 px-4 py-3">
          <span className="grid h-8 w-8 place-items-center rounded-md bg-teal-600 text-sm font-bold text-white" aria-hidden="true">
            NV
          </span>
          <span className="font-semibold text-slate-800">NexoVitalis360</span>
        </div>
      </header>
      <main className="mx-auto w-full max-w-lg px-4 py-6">{children}</main>
      <footer className="px-4 pb-8 text-center text-xs text-slate-400">Enlace personal y confidencial. No lo comparta.</footer>
    </div>
  )
}
