import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useActualizarResumenBasal } from '../hooks'
import { esquemaResumenBasal, type FormResumenBasal } from '../schemas'
import { BloqueErrorHC, Boton, Campo, ConfirmarDescarte, Modal, claseInput, useCierreSeguro } from './ui'

interface Props {
  pacienteId: string
  resumenActual: string
  onClose: () => void
}

export default function ModalResumenBasal({ pacienteId, resumenActual, onClose }: Props) {
  const actualizar = useActualizarResumenBasal()
  const [error, setError] = useState<ErrorHC | null>(null)
  const form = useForm<FormResumenBasal>({ resolver: zodResolver(esquemaResumenBasal), defaultValues: { resumen_basal: resumenActual } })
  const { register, handleSubmit, formState } = form
  const cierre = useCierreSeguro({ hayCambios: formState.isDirty, enCurso: actualizar.isPending, onClose })

  const enviar = handleSubmit(async (v) => {
    setError(null)
    try {
      await actualizar.mutateAsync({ pacienteId, resumen: v.resumen_basal })
      onClose()
    } catch (e) {
      setError(interpretarErrorHC(e))
    }
  })

  return (
    <>
      <Modal
        titulo="Resumen basal del expediente"
        testId="MDL_RESUMEN_BASAL_001"
        onClose={cierre.solicitarCierre}
        ancho="max-w-2xl"
        pie={
          <>
            <Boton data-testid="BTN_CANCELAR_RESUMEN_003" onClick={cierre.solicitarCierre} disabled={actualizar.isPending}>
              Cancelar
            </Boton>
            <Boton data-testid="BTN_GUARDAR_RESUMEN_003" variante="primario" cargando={actualizar.isPending} onClick={() => void enviar()}>
              Guardar resumen
            </Boton>
          </>
        }
      >
        <form onSubmit={(e) => void enviar(e)} noValidate>
          <Campo etiqueta="Resumen basal (antecedentes y situación clínica de base)" error={formState.errors.resumen_basal?.message}>
            <textarea data-testid="TXA_RESUMEN_BASAL_003" rows={8} className={claseInput} {...register('resumen_basal')} />
          </Campo>
        </form>
        <BloqueErrorHC error={error} testId="ERR_RESUMEN_003" />
      </Modal>
      {cierre.confirmando && <ConfirmarDescarte testId="MDL_DESCARTAR_RESUMEN_001" onDescartar={cierre.descartar} onSeguir={cierre.seguirEditando} />}
    </>
  )
}
