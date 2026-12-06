import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { AlertTriangle } from 'lucide-react'
import { Modal as ModalBase, Spinner, inputCls } from '@/modules/filiacion/components/ui'
import type { ErrorCitas } from '../errors'
import type { EstadoCita } from '../types'
import { CLASE_ESTADO, ETIQUETA_ESTADO } from '../utils'

// Reutilizados tal cual desde PKG-01
export { useCierreSeguro } from '@/modules/filiacion/components/ui'
export const claseInput = inputCls

interface ModalProps {
  titulo: string
  testId: string
  onClose: () => void
  children: ReactNode
  pie?: ReactNode
  ancho?: string
}

/**
 * Adaptador sobre el Modal de filiación (portal, Esc, foco, scroll bloqueado).
 * El clic en el fondo NO cierra: estos modales pueden tener un bloqueo de franja o un borrador.
 */
export function Modal({ titulo, testId, onClose, children, pie, ancho = 'max-w-2xl' }: ModalProps) {
  return (
    <ModalBase testid={testId} titulo={titulo} onClose={onClose} ancho={ancho} cerrarConFondo={false}>
      <div className="space-y-4">{children}</div>
      {pie && (
        <div className="-mx-5 -mb-4 mt-4 flex flex-wrap justify-end gap-2 rounded-b-lg border-t border-slate-200 bg-slate-50 px-5 py-3">
          {pie}
        </div>
      )}
    </ModalBase>
  )
}

type Variante = 'primario' | 'secundario' | 'peligro' | 'fantasma'
const CLASES_BOTON: Record<Variante, string> = {
  primario: 'bg-teal-600 text-white hover:bg-teal-700',
  secundario: 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50',
  peligro: 'bg-red-600 text-white hover:bg-red-700',
  fantasma: 'text-slate-600 hover:bg-slate-100',
}

/** Mismos colores que btnPrimario/btnSecundario/btnPeligro, pero compacto para filas y barras de acciones. */
export function Boton({
  variante = 'secundario',
  cargando = false,
  className = '',
  children,
  disabled,
  ...resto
}: ButtonHTMLAttributes<HTMLButtonElement> & { variante?: Variante; cargando?: boolean }) {
  return (
    <button
      type="button"
      disabled={disabled || cargando}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${CLASES_BOTON[variante]} ${className}`}
      {...resto}
    >
      {cargando && <Spinner className="h-4 w-4 !text-current" />}
      {children}
    </button>
  )
}

export function Campo({
  etiqueta,
  error,
  children,
  className = '',
  requerido = false,
  opcional = false,
}: {
  etiqueta: string
  error?: string
  children: ReactNode
  className?: string
  requerido?: boolean
  opcional?: boolean
}) {
  return (
    <label className={`block text-sm ${className}`}>
      <span className="mb-1 block font-medium text-slate-700">
        {etiqueta}
        {requerido && (
          <span data-testid="MARCA_REQUERIDO" aria-hidden="true" className="text-red-600">
            {' '}
            *
          </span>
        )}
        {opcional && (
          <span data-testid="MARCA_OPCIONAL" className="font-normal text-slate-500">
            {' '}
            (opcional)
          </span>
        )}
      </span>
      {children}
      {error && (
        <span role="alert" className="mt-1 block text-xs text-red-600">
          {error}
        </span>
      )}
    </label>
  )
}

/** Error del backend con título amigable y detalles (fallos de precondiciones, conflictos de solapamiento). */
export function BloqueError({ error, testId }: { error: ErrorCitas | null; testId: string }) {
  if (!error) return null
  return (
    <div
      role="alert"
      data-testid={testId}
      className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
    >
      <p className="flex items-start gap-2 font-medium">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
        {error.titulo}
      </p>
      {error.detalles.length > 0 && (
        <ul className="mt-1 list-disc space-y-0.5 pl-9 text-xs">
          {error.detalles.map((d, i) => (
            <li key={`${i}-${d}`}>{d}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function Aviso({
  tipo = 'info',
  children,
  testId,
}: {
  tipo?: 'info' | 'exito' | 'alerta'
  children: ReactNode
  testId?: string
}) {
  const clases = {
    info: 'border-teal-200 bg-teal-50 text-teal-800',
    exito: 'border-green-200 bg-green-50 text-green-800',
    alerta: 'border-amber-300 bg-amber-50 text-amber-900',
  }[tipo]
  return (
    <div role="status" data-testid={testId} className={`rounded-md border px-3 py-2 text-sm ${clases}`}>
      {children}
    </div>
  )
}

export function Cargando({ texto = 'Cargando…' }: { texto?: string }) {
  return (
    <p className="flex items-center gap-2 py-6 text-sm text-slate-500" data-testid="CARGANDO">
      <Spinner className="h-4 w-4" />
      {texto}
    </p>
  )
}

export function InsigniaEstado({ estado, testId }: { estado: EstadoCita; testId?: string }) {
  return (
    <span
      data-testid={testId}
      className={`inline-block rounded-full border px-2 py-0.5 text-xs font-medium ${CLASE_ESTADO[estado]}`}
    >
      {ETIQUETA_ESTADO[estado]}
    </span>
  )
}