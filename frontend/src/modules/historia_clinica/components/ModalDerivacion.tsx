import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useCrearDerivacion, useEspecialidades } from '../hooks'
import { esquemaDerivacion, type FormDerivacion } from '../schemas'
import type { Evolucion } from '../types'
import { ETIQUETA_AREA } from '../utils'
import { BloqueErrorHC, Boton, Campo, ConfirmarDescarte, Modal, claseInput, useCierreSeguro } from './ui'

interface Props {
  evolucion: Evolucion
  pacienteId: string
  onClose: () => void
}

/** MDL_DERIVACION_001: derivar desde la sesión actual hacia otra especialidad. */
export default function ModalDerivacion({ evolucion, pacienteId, onClose }: Props) {
  const crear = useCrearDerivacion()
  const { data: especialidades = [], isLoading } = useEspecialidades()
  const [error, setError] = useState<ErrorHC | null>(null)

  const form = useForm<FormDerivacion>({
    resolver: zodResolver(esquemaDerivacion),
    defaultValues: { id_especialidad_destino: '', urgencia: 'RUTINA', motivo_derivacion: '' },
  })
  const { register, handleSubmit, formState } = form
  const { errors, isDirty } = formState
  const cierre = useCierreSeguro({ hayCambios: isDirty, enCurso: crear.isPending, onClose })

  const destinos = especialidades.filter((e) => e.id_especialidad !== evolucion.especialidad.id_especialidad)

  const enviar = handleSubmit(async (v) => {
    setError(null)
    try {
      await crear.mutateAsync({
        pacienteId,
        cuerpo: { id_evolucion: evolucion.id_evolucion, id_especialidad_destino: v.id_especialidad_destino, urgencia: v.urgencia, motivo_derivacion: v.motivo_derivacion },
      })
      onClose()
    } catch (e) {
      setError(interpretarErrorHC(e))
    }
  })

  return (
    <>
      <Modal
        titulo="Derivar a otra especialidad"
        testId="MDL_DERIVACION_001"
        onClose={cierre.solicitarCierre}
        ancho="max-w-xl"
        pie={
          <>
            <Boton data-testid="BTN_CANCELAR_DERIVACION_003" onClick={cierre.solicitarCierre} disabled={crear.isPending}>
              Cancelar
            </Boton>
            <Boton data-testid="BTN_GENERAR_DERIVACION_003" variante="primario" cargando={crear.isPending} onClick={() => void enviar()}>
              Generar derivación
            </Boton>
          </>
        }
      >
        <p className="text-sm text-slate-500">
          Desde la sesión #{evolucion.nro_sesion_consecutivo} de {evolucion.especialidad.nombre}. Admisión la validará para agendar la cita.
        </p>
        <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
          <Campo etiqueta="Especialidad de destino" requerido error={errors.id_especialidad_destino?.message}>
            <select data-testid="SEL_ESPECIALIDAD_DESTINO_003" className={claseInput} disabled={isLoading} {...register('id_especialidad_destino')}>
              <option value="">{isLoading ? 'Cargando…' : 'Seleccione…'}</option>
              {destinos.map((e) => (
                <option key={e.id_especialidad} value={e.id_especialidad}>
                  {e.nombre}
                  {e.area_clinica in ETIQUETA_AREA ? ` · ${ETIQUETA_AREA[e.area_clinica]}` : ''}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Urgencia" requerido error={errors.urgencia?.message}>
            <select data-testid="SEL_URGENCIA_003" className={claseInput} {...register('urgencia')}>
              <option value="RUTINA">Rutina</option>
              <option value="PRIORITARIA">Prioritaria</option>
            </select>
          </Campo>
          <Campo etiqueta="Motivo de la derivación" requerido error={errors.motivo_derivacion?.message}>
            <textarea data-testid="TXA_MOTIVO_DERIVACION_003" rows={4} className={claseInput} {...register('motivo_derivacion')} />
          </Campo>
        </form>
        <BloqueErrorHC error={error} testId="ERR_DERIVACION_003" />
      </Modal>
      {cierre.confirmando && <ConfirmarDescarte testId="MDL_DESCARTAR_DERIVACION_001" onDescartar={cierre.descartar} onSeguir={cierre.seguirEditando} />}
    </>
  )
}
