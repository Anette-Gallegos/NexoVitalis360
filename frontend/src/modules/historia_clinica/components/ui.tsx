import { useState, type ReactNode } from 'react'
import { AlertTriangle, Clock, Lock } from 'lucide-react'
import { Aviso, Boton, Campo, Cargando, Modal, claseInput } from '@/modules/citas/components/ui'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import type { Evolucion } from '../types'
import { msRestantes, textoRestante, useAhora } from '../utils'

export { Aviso, Boton, Campo, Cargando, claseInput, Modal }

export function BloqueErrorHC({ error, testId }: { error: ErrorHC | null; testId: string }) {
  if (!error) return null
  return (
    <div role="alert" data-testid={testId} className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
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

/**
 * Cierre seguro de modales de edición clínica: no cierra mientras se envía y pide confirmación
 * si hay cambios sin guardar. (Versión local del módulo: no depende de la de filiación.)
 */
export function useCierreSeguro({ hayCambios, enCurso, onClose }: { hayCambios: boolean; enCurso: boolean; onClose: () => void }) {
  const [confirmando, setConfirmando] = useState(false)
  return {
    confirmando,
    solicitarCierre: () => {
      if (enCurso) return
      if (hayCambios) setConfirmando(true)
      else onClose()
    },
    descartar: () => {
      setConfirmando(false)
      onClose()
    },
    seguirEditando: () => setConfirmando(false),
  }
}

interface ConfirmProps {
  testId: string
  titulo: string
  mensaje: ReactNode
  textoConfirmar: string
  peligro?: boolean
  onConfirmar: () => Promise<unknown>
  onClose: () => void
}

/** Confirmación genérica: si la operación falla muestra el error del backend y no cierra. */
export function ModalConfirmacionHC({ testId, titulo, mensaje, textoConfirmar, peligro = false, onConfirmar, onClose }: ConfirmProps) {
  const [enCurso, setEnCurso] = useState(false)
  const [error, setError] = useState<ErrorHC | null>(null)

  const ejecutar = async () => {
    setEnCurso(true)
    setError(null)
    try {
      await onConfirmar()
    } catch (e) {
      setError(interpretarErrorHC(e))
      setEnCurso(false)
    }
  }

  return (
    <Modal
      titulo={titulo}
      testId={testId}
      onClose={() => {
        if (!enCurso) onClose()
      }}
      ancho="max-w-md"
      pie={
        <>
          <Boton data-testid={`${testId}_CANCELAR`} onClick={onClose} disabled={enCurso}>
            Cancelar
          </Boton>
          <Boton data-testid={`${testId}_CONFIRMAR`} variante={peligro ? 'peligro' : 'primario'} cargando={enCurso} onClick={ejecutar}>
            {textoConfirmar}
          </Boton>
        </>
      }
    >
      <div className="text-sm text-slate-700">{mensaje}</div>
      <BloqueErrorHC error={error} testId={`${testId}_ERROR`} />
    </Modal>
  )
}

export function ConfirmarDescarte({ testId, onDescartar, onSeguir }: { testId: string; onDescartar: () => void; onSeguir: () => void }) {
  return (
    <ModalConfirmacionHC
      testId={testId}
      titulo="Hay cambios sin guardar"
      mensaje="Si cierra ahora se perderán los cambios que no haya guardado."
      textoConfirmar="Descartar cambios"
      peligro
      onConfirmar={async () => onDescartar()}
      onClose={onSeguir}
    />
  )
}

/** Modal pequeño que solicita un motivo (anular receta, rechazar derivación). */
export function ModalMotivo({
  testId,
  titulo,
  etiqueta,
  minimo,
  textoConfirmar,
  onConfirmar,
  onClose,
}: {
  testId: string
  titulo: string
  etiqueta: string
  minimo: number
  textoConfirmar: string
  onConfirmar: (motivo: string) => Promise<unknown>
  onClose: () => void
}) {
  const [motivo, setMotivo] = useState('')
  const [errorLocal, setErrorLocal] = useState<string | undefined>()
  const [enCurso, setEnCurso] = useState(false)
  const [error, setError] = useState<ErrorHC | null>(null)

  const enviar = async () => {
    if (motivo.trim().length < minimo) {
      setErrorLocal(`Ingrese al menos ${minimo} caracteres.`)
      return
    }
    setErrorLocal(undefined)
    setEnCurso(true)
    setError(null)
    try {
      await onConfirmar(motivo.trim())
    } catch (e) {
      setError(interpretarErrorHC(e))
      setEnCurso(false)
    }
  }

  return (
    <Modal
      titulo={titulo}
      testId={testId}
      onClose={() => {
        if (!enCurso) onClose()
      }}
      ancho="max-w-md"
      pie={
        <>
          <Boton data-testid={`${testId}_CANCELAR`} onClick={onClose} disabled={enCurso}>
            Cancelar
          </Boton>
          <Boton data-testid={`${testId}_CONFIRMAR`} variante="peligro" cargando={enCurso} onClick={enviar}>
            {textoConfirmar}
          </Boton>
        </>
      }
    >
      <Campo etiqueta={etiqueta} requerido error={errorLocal}>
        <textarea
          data-testid={`${testId}_MOTIVO`}
          rows={3}
          className={claseInput}
          value={motivo}
          disabled={enCurso}
          onChange={(e) => setMotivo(e.target.value)}
        />
      </Campo>
      <BloqueErrorHC error={error} testId={`${testId}_ERROR`} />
    </Modal>
  )
}

export function evolucionEditable(e: Evolucion, ahora: number): boolean {
  return !e.firmado_cerrado && msRestantes(e.ventana_edicion_vence, ahora) > 0
}

/** Indicador visual del estado: borrador editable con contador de 72 h, borrador vencido, o firmada/bloqueada. */
export function EstadoEvolucion({ evolucion }: { evolucion: Evolucion }) {
  const ahora = useAhora()
  if (evolucion.firmado_cerrado) {
    return (
      <span data-testid="BADGE_EVOLUCION_CERRADA" className="inline-flex items-center gap-1 rounded-full border border-green-300 bg-green-50 px-2 py-0.5 text-xs font-medium text-green-800">
        <Lock className="h-3 w-3" /> Firmada y bloqueada
      </span>
    )
  }
  const ms = msRestantes(evolucion.ventana_edicion_vence, ahora)
  if (ms <= 0) {
    return (
      <span data-testid="BADGE_EVOLUCION_VENCIDA" className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
        <Lock className="h-3 w-3" /> Borrador vencido (72 h): solo puede firmarse
      </span>
    )
  }
  const urgente = ms < 6 * 3_600_000
  return (
    <span
      data-testid="BADGE_EVOLUCION_BORRADOR"
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${
        urgente ? 'border-red-300 bg-red-50 text-red-800' : 'border-amber-300 bg-amber-50 text-amber-900'
      }`}
    >
      <Clock className="h-3 w-3" /> Borrador editable · quedan {textoRestante(ms)}
    </span>
  )
}
