import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { interpretarError, type ErrorCitas } from '../errors'
import { useCrearEspecialidad } from '../hooks'
import { especialidadSchema, type EspecialidadForm } from '../schemas'
import type { AreaClinica } from '../types'
import { ETIQUETA_AREA } from '../utils'
import { BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from './ui'

interface Props {
  areas: AreaClinica[] // áreas que el rol puede crear (el backend es la autoridad)
  onClose: () => void
  onGuardado: (mensaje: string) => void
}

export default function ModalEspecialidad({ areas, onClose, onGuardado }: Props) {
  const crear = useCrearEspecialidad()
  const [error, setError] = useState<ErrorCitas | null>(null)

  const {
    register,
    handleSubmit,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<EspecialidadForm>({
    resolver: zodResolver(especialidadSchema),
    defaultValues: { nombre: '', area_clinica: areas[0] ?? 'MEDICINA', duracion_default_min: 30 },
  })

  const cerrar = useCierreSeguro(isDirty, isSubmitting, onClose)

  const guardar = handleSubmit(async (v) => {
    setError(null)
    try {
      const nueva = await crear.mutateAsync(v)
      onGuardado(`Especialidad ${nueva.nombre} creada.`)
    } catch (e) {
      setError(interpretarError(e))
    }
  })

  return (
    <Modal
      titulo="Nueva especialidad"
      testId="MDL_ESPECIALIDAD_001"
      onClose={cerrar}
      ancho="max-w-lg"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_ESPECIALIDAD_001" onClick={cerrar} disabled={isSubmitting}>
            Cancelar
          </Boton>
          <Boton data-testid="BTN_GUARDAR_ESPECIALIDAD_001" variante="primario" cargando={isSubmitting} onClick={guardar}>
            Guardar
          </Boton>
        </>
      }
    >
      <form onSubmit={guardar} noValidate className="space-y-3">
        <p className="text-xs text-slate-500">
          <span className="text-red-600">*</span> Campo obligatorio
        </p>
        <Campo etiqueta="Nombre" requerido error={errors.nombre?.message}>
          <input data-testid="FLD_NOMBRE_ESPECIALIDAD_001" className={claseInput} maxLength={100} {...register('nombre')} />
        </Campo>
        <div className="grid gap-3 md:grid-cols-2">
          <Campo etiqueta="Área clínica" requerido error={errors.area_clinica?.message}>
            <select data-testid="SEL_AREA_CLINICA_001" className={claseInput} {...register('area_clinica')}>
              {areas.map((a) => (
                <option key={a} value={a}>
                  {ETIQUETA_AREA[a]}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Duración por defecto" requerido error={errors.duracion_default_min?.message}>
            <select
              data-testid="SEL_DURACION_DEFAULT_001"
              className={claseInput}
              {...register('duracion_default_min', { valueAsNumber: true })}
            >
              {[15, 20, 30, 45, 60, 90].map((m) => (
                <option key={m} value={m}>
                  {m} min
                </option>
              ))}
            </select>
          </Campo>
        </div>
        <BloqueError error={error} testId="ERR_ESPECIALIDAD_001" />
      </form>
    </Modal>
  )
}