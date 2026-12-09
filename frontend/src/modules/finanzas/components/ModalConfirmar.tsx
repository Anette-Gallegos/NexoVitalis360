import type { ReactNode } from 'react'
import { BloqueError, Boton, Modal } from '../../citas/components/ui'
import type { ErrorFinanzas } from '../errores'

interface Props {
  titulo: string
  testId: string
  confirmarTestId: string
  cancelarTestId: string
  confirmarTexto: string
  enviando: boolean
  error: ErrorFinanzas | null
  onConfirmar: () => void
  onClose: () => void
  children: ReactNode
}

export default function ModalConfirmar(p: Props) {
  return (
    <Modal
      titulo={p.titulo}
      testId={p.testId}
      onClose={p.enviando ? () => undefined : p.onClose}
      ancho="max-w-md"
      pie={
        <>
          <Boton data-testid={p.cancelarTestId} onClick={p.onClose} disabled={p.enviando}>
            Cancelar
          </Boton>
          <Boton data-testid={p.confirmarTestId} variante="primario" cargando={p.enviando} onClick={p.onConfirmar}>
            {p.confirmarTexto}
          </Boton>
        </>
      }
    >
      <div className="space-y-3 text-sm text-slate-700">
        {p.children}
        <BloqueError error={p.error} testId={`${p.testId}_ERR`} />
      </div>
    </Modal>
  )
}
