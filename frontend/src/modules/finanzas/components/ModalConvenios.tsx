import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from '../../citas/components/ui'
import { interpretarError, type ErrorFinanzas } from '../errores'
import { useActualizarConvenio, useConvenios, useCrearConvenio } from '../hooks'
import { convenioSchema, type ConvenioForm } from '../schemas'
import { formatoFecha, hoyLima, num } from '../utils'

export default function ModalConvenios({ onClose }: { onClose: () => void }) {
  const { register, handleSubmit, reset, formState: { errors, isDirty } } = useForm<ConvenioForm>({
    resolver: zodResolver(convenioSchema),
    defaultValues: { institucion_aliada: '', porcentaje_descuento: '', fecha_vigencia_hasta: '' },
  })
  const convenios = useConvenios({ page_size: 100 })
  const crear = useCrearConvenio()
  const actualizar = useActualizarConvenio()
  const [error, setError] = useState<ErrorFinanzas | null>(null)
  const cerrar = useCierreSeguro(isDirty, crear.isPending, onClose)

  const onSubmit = handleSubmit(async (v) => {
    setError(null)
    try {
      await crear.mutateAsync({
        institucion_aliada: v.institucion_aliada.trim(),
        porcentaje_descuento: String(num(v.porcentaje_descuento)),
        fecha_vigencia_hasta: v.fecha_vigencia_hasta,
        activo: true,
      })
      reset()
    } catch (e) {
      setError(interpretarError(e))
    }
  })

  const alternar = async (id: string, activo: boolean) => {
    setError(null)
    try {
      await actualizar.mutateAsync({ id, datos: { activo: !activo } })
    } catch (e) {
      setError(interpretarError(e))
    }
  }

  return (
    <Modal
      titulo="Convenios institucionales"
      testId="MDL_CONVENIOS_001"
      onClose={cerrar}
      ancho="max-w-3xl"
      pie={<Boton data-testid="BTN_CERRAR_CONVENIOS_005" onClick={cerrar}>Cerrar</Boton>}
    >
      <div className="space-y-4">
        <form onSubmit={onSubmit} noValidate className="grid gap-3 md:grid-cols-4">
          <Campo etiqueta="Institución aliada" error={errors.institucion_aliada?.message}>
            <input type="text" data-testid="FLD_CONVENIO_INSTITUCION_005" className={claseInput} {...register('institucion_aliada')} />
          </Campo>
          <Campo etiqueta="Descuento (%)" error={errors.porcentaje_descuento?.message}>
            <input type="text" inputMode="decimal" data-testid="FLD_CONVENIO_PORCENTAJE_005" className={claseInput} {...register('porcentaje_descuento')} />
          </Campo>
          <Campo etiqueta="Vigente hasta" error={errors.fecha_vigencia_hasta?.message}>
            <input type="date" min={hoyLima()} data-testid="FLD_CONVENIO_VIGENCIA_005" className={claseInput} {...register('fecha_vigencia_hasta')} />
          </Campo>
          <div className="flex items-end">
            <Boton type="submit" data-testid="BTN_GUARDAR_CONVENIO_005" variante="primario" cargando={crear.isPending}>
              Agregar convenio
            </Boton>
          </div>
        </form>
        <BloqueError error={error} testId="ERR_CONVENIOS_005" />
        <table data-testid="TBL_CONVENIOS_005" className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr><th className="py-2">Institución</th><th>Descuento</th><th>Vigencia</th><th>Estado</th><th /></tr>
          </thead>
          <tbody>
            {(convenios.data?.results ?? []).map((c) => {
              const vencido = c.fecha_vigencia_hasta < hoyLima()
              return (
                <tr key={c.id_convenio} className="border-b border-slate-100">
                  <td className="py-2">{c.institucion_aliada}</td>
                  <td>{num(c.porcentaje_descuento)} %</td>
                  <td>{formatoFecha(c.fecha_vigencia_hasta)}</td>
                  <td>{vencido ? 'Vencido' : c.activo ? 'Activo' : 'Inactivo'}</td>
                  <td className="text-right">
                    <Boton data-testid="BTN_ALTERNAR_CONVENIO_005" disabled={actualizar.isPending} onClick={() => void alternar(c.id_convenio, c.activo)}>
                      {c.activo ? 'Desactivar' : 'Activar'}
                    </Boton>
                  </td>
                </tr>
              )
            })}
            {convenios.isSuccess && convenios.data.results.length === 0 && (
              <tr><td colSpan={5} className="py-4 text-center text-slate-500">No hay convenios registrados.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </Modal>
  )
}
