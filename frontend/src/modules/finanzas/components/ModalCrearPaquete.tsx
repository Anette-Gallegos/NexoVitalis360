import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import SelectorPaciente from '../../citas/components/SelectorPaciente'
import { BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from '../../citas/components/ui'
import type { PacienteOpcion } from '../../citas/types'
import { interpretarError, type ErrorFinanzas } from '../errores'
import { useCrearPaquete, useEspecialidades } from '../hooks'
import { paqueteSchema, type PaqueteForm } from '../schemas'
import type { Paquete } from '../types'

interface Props {
  onClose: () => void
  onCreado: (p: Paquete) => void
}

export default function ModalCrearPaquete({ onClose, onCreado }: Props) {
  const {
    register, handleSubmit, setValue, setError, formState: { errors, isDirty },
  } = useForm<PaqueteForm>({
    resolver: zodResolver(paqueteSchema),
    defaultValues: { id_paciente: '', id_especialidad: '', nombre_plan: '', sesiones_totales: '', precio_lista: '', fecha_vencimiento: '' },
  })
  const [paciente, setPaciente] = useState<PacienteOpcion | null>(null)
  const [errorGlobal, setErrorGlobal] = useState<ErrorFinanzas | null>(null)
  const especialidades = useEspecialidades()
  const crear = useCrearPaquete()
  const cerrar = useCierreSeguro(isDirty || !!paciente, crear.isPending, onClose)

  const onSubmit = handleSubmit(async (v) => {
    setErrorGlobal(null)
    try {
      const p = await crear.mutateAsync({
        paciente_id: v.id_paciente,
        especialidad_id: v.id_especialidad,
        nombre_plan: v.nombre_plan.trim(),
        sesiones_totales: Number(v.sesiones_totales),
        precio_lista: v.precio_lista.replace(',', '.'),
        fecha_vencimiento: v.fecha_vencimiento || null,
      })
      onCreado(p)
    } catch (e) {
      const err = interpretarError(e)
      setErrorGlobal(err)
      const mapa: Record<string, keyof PaqueteForm> = {
        paciente_id: 'id_paciente', especialidad_id: 'id_especialidad', nombre_plan: 'nombre_plan',
        sesiones_totales: 'sesiones_totales', precio_lista: 'precio_lista', fecha_vencimiento: 'fecha_vencimiento',
      }
      for (const [k, msg] of Object.entries(err.campos)) if (mapa[k]) setError(mapa[k], { message: msg })
    }
  })

  return (
    <Modal
      titulo="Adquirir paquete de sesiones"
      testId="MDL_CREAR_PAQUETE_001"
      onClose={cerrar}
      ancho="max-w-2xl"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_PAQUETE_005" onClick={cerrar} disabled={crear.isPending}>
            Cancelar
          </Boton>
          <Boton data-testid="BTN_GUARDAR_PAQUETE_005" variante="primario" cargando={crear.isPending} onClick={onSubmit}>
            Crear paquete
          </Boton>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Campo etiqueta="Paciente" error={errors.id_paciente?.message}>
          <SelectorPaciente
            valor={paciente}
            onChange={(p) => {
              setPaciente(p)
              setValue('id_paciente', p?.id_paciente ?? '', { shouldValidate: true, shouldDirty: true })
            }}
          />
        </Campo>
        <div className="grid gap-3 md:grid-cols-2">
          <Campo etiqueta="Especialidad" error={errors.id_especialidad?.message}>
            <select data-testid="SEL_ESPECIALIDAD_005" className={claseInput} {...register('id_especialidad')}>
              <option value="">Seleccione…</option>
              {(especialidades.data ?? []).map((e) => (
                <option key={e.id_especialidad} value={e.id_especialidad}>
                  {e.nombre}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Nombre del plan" error={errors.nombre_plan?.message}>
            <input type="text" data-testid="FLD_NOMBRE_PLAN_005" className={claseInput} placeholder="Paquete 8 sesiones Terapia de Lenguaje" {...register('nombre_plan')} />
          </Campo>
          <Campo etiqueta="Sesiones totales" error={errors.sesiones_totales?.message}>
            <input type="text" inputMode="numeric" data-testid="FLD_SESIONES_TOTALES_005" className={claseInput} {...register('sesiones_totales')} />
          </Campo>
          <Campo etiqueta="Precio de lista (S/)" error={errors.precio_lista?.message}>
            <input type="text" inputMode="decimal" data-testid="FLD_PRECIO_LISTA_005" className={claseInput} placeholder="0.00" {...register('precio_lista')} />
          </Campo>
          <Campo etiqueta="Fecha de vencimiento (opcional: 90 días por defecto)" error={errors.fecha_vencimiento?.message}>
            <input type="date" data-testid="FLD_FECHA_VENCIMIENTO_005" className={claseInput} {...register('fecha_vencimiento')} />
          </Campo>
        </div>
        <p className="text-xs text-slate-500">
          El paquete queda <strong>pendiente de pago</strong> y se activa al validarse su pago en Caja. No es transferible entre especialidades.
        </p>
        <BloqueError error={errorGlobal} testId="ERR_CREAR_PAQUETE_005" />
      </form>
    </Modal>
  )
}
