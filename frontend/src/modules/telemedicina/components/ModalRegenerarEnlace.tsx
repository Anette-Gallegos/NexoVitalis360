import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Boton } from '../../citas/components/ui'
import { interpretarError, type ErrorTele } from '../errores'
import { useRegenerarEnlace } from '../hooks'
import { schemaRegenerar, type DatosRegenerar } from '../schemas'
import type { DetalleSala } from '../types'
import { Alerta, BloqueError, BotonEnvio, Modal, ModalConfirmacion, useCierreSeguro } from './ui'

interface Props {
  citaId: string
  onClose: () => void
  onRegenerado: (detalle: DetalleSala) => void
}

/** ILA-0053: reemisión del enlace por caída técnica. Invalida el enlace anterior y queda auditada. */
export default function ModalRegenerarEnlace({ citaId, onClose, onRegenerado }: Props) {
  const mutacion = useRegenerarEnlace()
  const [error, setError] = useState<ErrorTele | null>(null)
  const {
    register,
    handleSubmit,
    setError: setErrorCampo,
    watch,
    formState: { errors, isDirty },
  } = useForm<DatosRegenerar>({ resolver: zodResolver(schemaRegenerar), defaultValues: { motivo: '' } })

  const motivo = watch('motivo') ?? ''
  const cierre = useCierreSeguro({ hayCambios: isDirty, enviando: mutacion.isPending, onClose })

  const enviar = handleSubmit((datos) => {
    setError(null)
    mutacion.mutate(
      { citaId, motivo: datos.motivo },
      {
        onSuccess: (detalle) => onRegenerado(detalle),
        onError: (e) => {
          const err = interpretarError(e)
          if (err.campos.motivo?.[0]) setErrorCampo('motivo', { message: err.campos.motivo[0] })
          else setError(err)
        },
      },
    )
  })

  return (
    <>
      <Modal titulo="Regenerar enlace por contingencia" onClose={cierre.solicitarCierre} testId="MDL_REGENERAR_ENLACE_004" cerrarConFondo={false}>
        <form onSubmit={enviar} noValidate className="space-y-4">
          <Alerta tono="aviso" titulo="Esta acción invalida el enlace actual">
            Se creará una sala nueva con otro código y PIN. El enlace anterior dejará de funcionar y deberá compartirse el nuevo con el apoderado.
            Quedará registrada en la auditoría con su usuario y el motivo.
          </Alerta>

          <div>
            <label htmlFor="motivo-contingencia" className="mb-1 block text-sm font-medium text-slate-800">
              Motivo de la contingencia <span className="text-rose-600" aria-hidden="true">*</span>
            </label>
            <textarea
              id="motivo-contingencia"
              data-testid="TXA_MOTIVO_CONTINGENCIA_004"
              rows={4}
              maxLength={500}
              aria-required="true"
              aria-invalid={!!errors.motivo}
              aria-describedby="motivo-ayuda motivo-error"
              disabled={mutacion.isPending}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 disabled:bg-slate-50"
              placeholder="Ej.: la sala dejó de responder durante la llamada y el apoderado no puede ingresar."
              {...register('motivo')}
            />
            <div className="mt-1 flex justify-between text-xs">
              <span id="motivo-ayuda" className="text-slate-500">Mínimo 10 caracteres.</span>
              <span className="text-slate-500">{motivo.length}/500</span>
            </div>
            {errors.motivo && (
              <p id="motivo-error" role="alert" data-testid="ERR_MOTIVO_CONTINGENCIA_004" className="mt-1 text-xs text-rose-700">
                {errors.motivo.message}
              </p>
            )}
          </div>

          <BloqueError error={error} testId="ERR_REGENERAR_004" />

          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Boton data-testid="BTN_CANCELAR_REGENERAR_004" disabled={mutacion.isPending} onClick={cierre.solicitarCierre}>
              Cancelar
            </Boton>
            <BotonEnvio data-testid="BTN_CONFIRMAR_REGENERAR_004" cargando={mutacion.isPending} tono="peligro">
              Regenerar enlace
            </BotonEnvio>
          </div>
        </form>
      </Modal>

      {cierre.confirmando && (
        <ModalConfirmacion
          titulo="¿Descartar el motivo?"
          mensaje="Tiene texto sin enviar. Si cierra ahora se perderá."
          textoConfirmar="Descartar"
          textoCancelar="Seguir editando"
          tono="peligro"
          onConfirmar={cierre.descartar}
          onCancelar={cierre.seguirEditando}
          testId="MDL_DESCARTAR_REGENERAR_004"
        />
      )}
    </>
  )
}
