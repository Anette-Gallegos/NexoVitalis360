import { useState } from 'react'
import { interpretarError, type ErrorCitas } from '../errors'
import { Boton, BloqueError, Modal } from './ui'

interface Props {
  testId: string
  titulo: string
  mensaje: string
  textoConfirmar: string
  peligro?: boolean
  onConfirmar: () => Promise<unknown>
  onClose: () => void
}

/** Confirmación genérica. Si la operación falla, el modal sigue abierto mostrando el error y nada cambia. */
export default function ModalConfirmacion({
  testId,
  titulo,
  mensaje,
  textoConfirmar,
  peligro = false,
  onConfirmar,
  onClose,
}: Props) {
  const [enCurso, setEnCurso] = useState(false)
  const [error, setError] = useState<ErrorCitas | null>(null)

  const ejecutar = async () => {
    setEnCurso(true)
    setError(null)
    try {
      await onConfirmar()
    } catch (e) {
      setError(interpretarError(e))
      setEnCurso(false)
    }
  }

  return (
    <Modal
      titulo={titulo}
      testId={testId}
      onClose={onClose}
      ancho="max-w-md"
      pie={
        <>
          <Boton data-testid={`${testId}_CANCELAR`} onClick={onClose} disabled={enCurso}>
            Cancelar
          </Boton>
          <Boton
            data-testid={`${testId}_CONFIRMAR`}
            variante={peligro ? 'peligro' : 'primario'}
            cargando={enCurso}
            onClick={ejecutar}
          >
            {textoConfirmar}
          </Boton>
        </>
      }
    >
      <p className="text-sm text-slate-700">{mensaje}</p>
      <BloqueError error={error} testId={`${testId}_ERROR`} />
    </Modal>
  )
}