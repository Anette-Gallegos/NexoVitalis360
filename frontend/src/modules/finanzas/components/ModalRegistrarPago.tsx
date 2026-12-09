import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import SelectorPaciente from '../../citas/components/SelectorPaciente'
import { Aviso, BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from '../../citas/components/ui'
import type { PacienteOpcion } from '../../citas/types'
import { interpretarError, type ErrorFinanzas } from '../errores'
import { useCampanasVigentes, useCitasDePaciente, useConvenios, usePaquetes, useRegistrarPago } from '../hooks'
import { pagoSchema, type PagoForm } from '../schemas'
import type { MedioPago, Pago, Paquete } from '../types'
import { ETIQUETA_MEDIO, formatoFecha, hoyLima, MEDIOS_CON_VOUCHER, num, soles } from '../utils'

interface Props {
  /** Si viene, el pago se registra para ese paquete (paciente y destino fijos). */
  paqueteInicial?: Paquete | null
  onClose: () => void
  onRegistrado: (p: Pago) => void
}

export default function ModalRegistrarPago({ paqueteInicial = null, onClose, onRegistrado }: Props) {
  const {
    register, handleSubmit, watch, setValue, setError, formState: { errors, isDirty },
  } = useForm<PagoForm>({
    resolver: zodResolver(pagoSchema),
    defaultValues: {
      destino: paqueteInicial ? 'PAQUETE' : 'CITA',
      id_paciente: paqueteInicial?.paciente ?? '',
      id_cita: '',
      id_paquete: paqueteInicial?.id_paquete ?? '',
      medio_pago: 'EFECTIVO',
      monto_base: '',
      convenio_id: '',
      campana_id: '',
      entidad_bancaria: '',
      nro_operacion_bancaria: '',
      fecha_operacion: hoyLima(),
      voucher: null,
    },
  })
  const [paciente, setPaciente] = useState<PacienteOpcion | null>(null)
  const [errorGlobal, setErrorGlobal] = useState<ErrorFinanzas | null>(null)

  const destino = watch('destino')
  const idPaciente = watch('id_paciente')
  const idPaquete = watch('id_paquete')
  const medio = watch('medio_pago') as MedioPago
  const montoBase = watch('monto_base')
  const convenioId = watch('convenio_id')
  const campanaId = watch('campana_id')
  const voucher = watch('voucher')
  const requiereVoucher = MEDIOS_CON_VOUCHER.includes(medio)

  const citas = useCitasDePaciente(destino === 'CITA' && idPaciente ? idPaciente : null)
  const paquetes = usePaquetes(
    { paciente_id: idPaciente, estado: 'PENDIENTE_PAGO', page_size: 100 },
    destino === 'PAQUETE' && !!idPaciente && !paqueteInicial,
  )
  const convenios = useConvenios({ activo: true, page_size: 100 })
  const campanas = useCampanasVigentes()
  const registrar = useRegistrarPago()
  const cerrar = useCierreSeguro(isDirty || !!paciente, registrar.isPending, onClose)

  const conveniosVigentes = useMemo(
    () => (convenios.data?.results ?? []).filter((c) => c.activo && c.fecha_vigencia_hasta >= hoyLima()),
    [convenios.data],
  )
  const paqueteSel = paqueteInicial ?? paquetes.data?.results.find((p) => p.id_paquete === idPaquete) ?? null

  // Vista previa del importe (el backend recalcula y es la autoridad).
  const resumen = useMemo(() => {
    const base = destino === 'PAQUETE' ? (paqueteSel ? num(paqueteSel.precio_lista) : null) : montoBase.trim() ? num(montoBase) : null
    if (base === null) return null
    const pctConv = num(conveniosVigentes.find((c) => c.id_convenio === convenioId)?.porcentaje_descuento)
    const pctCamp = num((campanas.data ?? []).find((c) => c.id_campana === campanaId)?.descuento_porcentaje)
    const pct = Math.max(pctConv, pctCamp)
    const baseCent = Math.round(base * 100)
    const descCent = Math.round((baseCent * pct) / 100)
    return { base: baseCent / 100, pct, descuento: descCent / 100, total: (baseCent - descCent) / 100 }
  }, [destino, paqueteSel, montoBase, convenioId, campanaId, conveniosVigentes, campanas.data])

  const cambiarDestino = (d: 'CITA' | 'PAQUETE') => {
    setValue('destino', d, { shouldDirty: true })
    setValue('id_cita', '')
    setValue('id_paquete', '')
    setValue('monto_base', '')
  }

  const onSubmit = handleSubmit(async (v) => {
    setErrorGlobal(null)
    try {
      const pago = await registrar.mutateAsync({
        cita_id: v.destino === 'CITA' ? v.id_cita : undefined,
        paquete_id: v.destino === 'PAQUETE' ? v.id_paquete : undefined,
        convenio_id: v.convenio_id || undefined,
        campana_id: v.campana_id || undefined,
        medio_pago: v.medio_pago,
        monto_base: v.destino === 'CITA' && v.monto_base.trim() ? v.monto_base.replace(',', '.') : undefined,
        entidad_bancaria: requiereVoucher ? v.entidad_bancaria : undefined,
        nro_operacion_bancaria: requiereVoucher ? v.nro_operacion_bancaria : undefined,
        fecha_operacion: v.fecha_operacion || undefined,
        voucher: requiereVoucher ? v.voucher : undefined,
      })
      onRegistrado(pago)
    } catch (e) {
      const err = interpretarError(e)
      setErrorGlobal(err)
      const mapa: Record<string, keyof PagoForm> = {
        cita_id: 'id_cita', paquete_id: 'id_paquete', monto_base: 'monto_base', medio_pago: 'medio_pago',
        voucher: 'voucher', fecha_operacion: 'fecha_operacion',
      }
      for (const [k, msg] of Object.entries(err.campos)) if (mapa[k]) setError(mapa[k], { message: msg })
    }
  })

  return (
    <Modal
      titulo="Registrar pago"
      testId="MDL_REGISTRAR_PAGO_001"
      onClose={cerrar}
      ancho="max-w-3xl"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_PAGO_005" onClick={cerrar} disabled={registrar.isPending}>
            Cancelar
          </Boton>
          <Boton data-testid="BTN_GUARDAR_PAGO_005" variante="primario" cargando={registrar.isPending} onClick={onSubmit}>
            Registrar pago
          </Boton>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {paqueteInicial ? (
          <p className="text-sm text-slate-700">
            Paciente: <strong>{paqueteInicial.paciente_nombre}</strong> · Paquete: <strong>{paqueteInicial.nombre_plan}</strong>
          </p>
        ) : (
          <>
            <div role="radiogroup" aria-label="Destino del pago" className="flex gap-2">
              {(['CITA', 'PAQUETE'] as const).map((d) => (
                <button
                  key={d}
                  type="button"
                  role="radio"
                  aria-checked={destino === d}
                  data-testid={`BTN_DESTINO_${d}_005`}
                  onClick={() => cambiarDestino(d)}
                  className={`rounded-md border px-3 py-1.5 text-sm font-medium ${
                    destino === d ? 'border-teal-600 bg-teal-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {d === 'CITA' ? 'Pago de una cita' : 'Pago de un paquete'}
                </button>
              ))}
            </div>
            <Campo etiqueta="Paciente" error={errors.id_paciente?.message}>
              <SelectorPaciente
                valor={paciente}
                onChange={(p) => {
                  setPaciente(p)
                  setValue('id_paciente', p?.id_paciente ?? '', { shouldValidate: true, shouldDirty: true })
                  setValue('id_cita', '')
                  setValue('id_paquete', '')
                }}
              />
            </Campo>
          </>
        )}

        {!paqueteInicial && destino === 'CITA' && (
          <div className="grid gap-3 md:grid-cols-2">
            <Campo etiqueta="Cita" error={errors.id_cita?.message}>
              <select data-testid="SEL_CITA_005" className={claseInput} disabled={!idPaciente} {...register('id_cita')}>
                <option value="">{idPaciente ? (citas.isLoading ? 'Cargando…' : 'Seleccione…') : 'Elija un paciente'}</option>
                {(citas.data ?? []).map((c) => (
                  <option key={c.id_cita} value={c.id_cita}>
                    {c.codigo_cita} · {c.estado_cita}
                    {c.fecha ? ` · ${formatoFecha(c.fecha)}` : ''}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Monto base S/ (opcional: tarifa del especialista)" error={errors.monto_base?.message}>
              <input type="text" inputMode="decimal" data-testid="FLD_MONTO_BASE_005" className={claseInput} placeholder="0.00" {...register('monto_base')} />
            </Campo>
          </div>
        )}

        {!paqueteInicial && destino === 'PAQUETE' && (
          <Campo etiqueta="Paquete pendiente de pago" error={errors.id_paquete?.message}>
            <select data-testid="SEL_PAQUETE_005" className={claseInput} disabled={!idPaciente} {...register('id_paquete')}>
              <option value="">{idPaciente ? 'Seleccione…' : 'Elija un paciente'}</option>
              {(paquetes.data?.results ?? []).map((p) => (
                <option key={p.id_paquete} value={p.id_paquete}>
                  {p.nombre_plan} · {p.especialidad_nombre} · {soles(p.precio_lista)}
                </option>
              ))}
            </select>
          </Campo>
        )}

        <div className="grid gap-3 md:grid-cols-3">
          <Campo etiqueta="Medio de pago" error={errors.medio_pago?.message}>
            <select data-testid="SEL_MEDIO_PAGO_005" className={claseInput} {...register('medio_pago')}>
              {(Object.keys(ETIQUETA_MEDIO) as MedioPago[]).map((m) => (
                <option key={m} value={m}>{ETIQUETA_MEDIO[m]}</option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Convenio (opcional)">
            <select data-testid="SEL_CONVENIO_005" className={claseInput} {...register('convenio_id')}>
              <option value="">Sin convenio</option>
              {conveniosVigentes.map((c) => (
                <option key={c.id_convenio} value={c.id_convenio}>
                  {c.institucion_aliada} (−{num(c.porcentaje_descuento)} %)
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Campaña de salud (opcional)">
            <select data-testid="SEL_CAMPANA_005" className={claseInput} {...register('campana_id')}>
              <option value="">Sin campaña</option>
              {(campanas.data ?? []).map((c) => (
                <option key={c.id_campana} value={c.id_campana}>
                  {c.nombre} (−{num(c.descuento_porcentaje)} %)
                </option>
              ))}
            </select>
          </Campo>
        </div>
        {convenioId && campanaId && (
          <Aviso tipo="alerta" testId="AVISO_DESCUENTO_NO_ACUMULABLE_005">
            Convenio y campaña no se acumulan: se aplicará el descuento mayor.
          </Aviso>
        )}

        {requiereVoucher && (
          <fieldset data-testid="GRP_VOUCHER_005" className="space-y-3 rounded-md border border-slate-200 p-3">
            <legend className="px-1 text-sm font-medium text-slate-700">Comprobante de la operación</legend>
            <div className="grid gap-3 md:grid-cols-3">
              <Campo etiqueta="Entidad (BCP, Yape, Plin…)" error={errors.entidad_bancaria?.message}>
                <input type="text" data-testid="FLD_ENTIDAD_BANCARIA_005" className={claseInput} {...register('entidad_bancaria')} />
              </Campo>
              <Campo etiqueta="N.º de operación" error={errors.nro_operacion_bancaria?.message}>
                <input type="text" data-testid="FLD_NRO_OPERACION_005" className={claseInput} {...register('nro_operacion_bancaria')} />
              </Campo>
              <Campo etiqueta="Fecha de la operación" error={errors.fecha_operacion?.message}>
                <input type="date" max={hoyLima()} data-testid="FLD_FECHA_OPERACION_005" className={claseInput} {...register('fecha_operacion')} />
              </Campo>
            </div>
            <Campo etiqueta="Voucher (PDF, JPG o PNG, máx. 10 MB)" error={errors.voucher?.message}>
              <input
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                data-testid="FLD_VOUCHER_ARCHIVO_005"
                className={claseInput}
                onChange={(e) => setValue('voucher', e.target.files?.[0] ?? null, { shouldValidate: true, shouldDirty: true })}
              />
            </Campo>
            {voucher && <p className="text-xs text-slate-500">{voucher.name} · {(voucher.size / 1024).toFixed(0)} KB</p>}
            <p className="text-xs text-slate-500">Quedará pendiente de validación por Caja; el paquete o la cita se habilitan al aprobarlo.</p>
          </fieldset>
        )}

        <div data-testid="RESUMEN_PAGO_005" className="rounded-md bg-slate-50 p-3 text-sm">
          {resumen ? (
            <dl className="grid grid-cols-2 gap-y-1 md:w-1/2">
              <dt className="text-slate-600">Monto base</dt><dd className="text-right">{soles(resumen.base)}</dd>
              <dt className="text-slate-600">Descuento ({resumen.pct} %)</dt><dd className="text-right">−{soles(resumen.descuento)}</dd>
              <dt className="font-semibold">Total a pagar</dt><dd className="text-right font-semibold">{soles(resumen.total)}</dd>
            </dl>
          ) : (
            <p className="text-slate-500">Se cobrará la tarifa base del especialista; el total definitivo lo calcula el sistema.</p>
          )}
        </div>
        {!requiereVoucher && <p className="text-xs text-slate-500">Efectivo y tarjeta nacen validados automáticamente.</p>}
        <BloqueError error={errorGlobal} testId="ERR_REGISTRAR_PAGO_005" />
      </form>
    </Modal>
  )
}
