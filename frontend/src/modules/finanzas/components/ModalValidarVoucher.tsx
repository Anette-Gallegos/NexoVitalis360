import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Aviso, BloqueError, Boton, Campo, Cargando, Modal, claseInput, useCierreSeguro } from '../../citas/components/ui'
import { interpretarError, type ErrorFinanzas } from '../errores'
import { useRechazarVoucher, useValidarVoucher, useVoucherBlob } from '../hooks'
import { rechazoSchema, type RechazoForm } from '../schemas'
import type { Pago } from '../types'
import { ETIQUETA_MEDIO, formatoFecha, formatoFechaHora, num, soles } from '../utils'

interface Props {
  pago: Pago
  onClose: () => void
  onResuelto: (resultado: 'validado' | 'rechazado', pago: Pago) => void
}

export default function ModalValidarVoucher({ pago, onClose, onResuelto }: Props) {
  const [rechazando, setRechazando] = useState(false)
  const [errorGlobal, setErrorGlobal] = useState<ErrorFinanzas | null>(null)
  const archivo = useVoucherBlob(pago.id_pago, pago.tiene_voucher)
  const validar = useValidarVoucher()
  const rechazar = useRechazarVoucher()
  const { register, handleSubmit, formState: { errors, isDirty } } = useForm<RechazoForm>({
    resolver: zodResolver(rechazoSchema),
    defaultValues: { motivo: '' },
  })
  const enviando = validar.isPending || rechazar.isPending
  const cerrar = useCierreSeguro(isDirty, enviando, onClose)

  // URL temporal del blob autenticado; se revoca al cambiar o desmontar.
  const url = useMemo(() => (archivo.data ? URL.createObjectURL(archivo.data.blob) : null), [archivo.data])
  useEffect(() => () => { if (url) URL.revokeObjectURL(url) }, [url])
  const esPdf = (pago.mime_type || archivo.data?.blob.type || '').includes('pdf')

  const aprobar = async () => {
    setErrorGlobal(null)
    try {
      onResuelto('validado', await validar.mutateAsync(pago.id_pago))
    } catch (e) {
      setErrorGlobal(interpretarError(e))
    }
  }

  const confirmarRechazo = handleSubmit(async ({ motivo }) => {
    setErrorGlobal(null)
    try {
      await rechazar.mutateAsync({ id: pago.id_pago, motivo: motivo.trim() })
      onResuelto('rechazado', pago)
    } catch (e) {
      setErrorGlobal(interpretarError(e))
    }
  })

  const dato = (etiqueta: string, valor: string) => (
    <div>
      <dt className="text-xs uppercase text-slate-500">{etiqueta}</dt>
      <dd className="text-sm font-medium text-slate-900">{valor || '—'}</dd>
    </div>
  )

  return (
    <Modal
      titulo="Validar voucher"
      testId="MDL_VALIDAR_VOUCHER_001"
      onClose={cerrar}
      ancho="max-w-5xl"
      pie={
        rechazando ? (
          <>
            <Boton data-testid="BTN_CANCELAR_RECHAZO_005" onClick={() => setRechazando(false)} disabled={enviando}>
              Volver
            </Boton>
            <Boton data-testid="BTN_CONFIRMAR_RECHAZO_005" variante="primario" cargando={rechazar.isPending} onClick={confirmarRechazo}>
              Confirmar rechazo
            </Boton>
          </>
        ) : (
          <>
            <Boton data-testid="BTN_CERRAR_VOUCHER_005" onClick={cerrar} disabled={enviando}>
              Cerrar
            </Boton>
            <Boton data-testid="BTN_RECHAZAR_VOUCHER_005" onClick={() => setRechazando(true)} disabled={enviando}>
              Rechazar
            </Boton>
            <Boton data-testid="BTN_APROBAR_VOUCHER_005" variante="primario" cargando={validar.isPending} onClick={() => void aprobar()}>
              Aprobar y validar pago
            </Boton>
          </>
        )
      }
    >
      <div className="grid gap-4 md:grid-cols-[1fr_320px]">
        <div data-testid="VISOR_VOUCHER_005" className="min-h-[360px] overflow-auto rounded-md border border-slate-200 bg-slate-50">
          {archivo.isLoading && <Cargando texto="Cargando voucher…" />}
          {archivo.isError && <BloqueError error={interpretarError(archivo.error)} testId="ERR_VISOR_VOUCHER_005" />}
          {url && (esPdf ? (
            <iframe title="Voucher del pago" src={url} className="h-[480px] w-full" />
          ) : (
            <img src={url} alt="Voucher del pago" className="mx-auto max-h-[480px] object-contain" />
          ))}
          {!pago.tiene_voucher && <p className="p-4 text-sm text-slate-500">Este pago no tiene voucher adjunto.</p>}
        </div>

        <div className="space-y-3">
          <dl className="grid grid-cols-2 gap-3">
            {dato('Paciente', pago.paciente_nombre)}
            {dato('Medio', ETIQUETA_MEDIO[pago.medio_pago])}
            {dato('Entidad', pago.entidad_bancaria)}
            {dato('Fecha operación', formatoFecha(pago.fecha_operacion))}
            <div className="col-span-2">
              <dt className="text-xs uppercase text-slate-500">N.º de operación</dt>
              <dd data-testid="TXT_NRO_OPERACION_005" className="font-mono text-base font-semibold text-slate-900">
                {pago.nro_operacion_bancaria || '—'}
              </dd>
            </div>
            {dato('Registrado', formatoFechaHora(pago.fecha_pago))}
            {dato('Monto base', soles(pago.monto_base))}
            {num(pago.monto_descuento) > 0 && dato(`Descuento (${num(pago.porcentaje_descuento)} %)`, `−${soles(pago.monto_descuento)}`)}
            <div className="col-span-2">
              <dt className="text-xs uppercase text-slate-500">Monto a conciliar</dt>
              <dd data-testid="TXT_MONTO_PAGADO_005" className="text-lg font-bold text-slate-900">{soles(pago.monto_pagado)}</dd>
            </div>
          </dl>
          <Aviso tipo="alerta" testId="AVISO_VERIFICAR_VOUCHER_005">
            Verifique que el monto y el número de operación coincidan con el estado de cuenta antes de aprobar.
          </Aviso>
          {rechazando && (
            <Campo etiqueta="Motivo del rechazo" error={errors.motivo?.message}>
              <textarea rows={3} data-testid="TXA_MOTIVO_RECHAZO_005" className={claseInput} placeholder="Ej.: voucher ilegible o monto distinto" {...register('motivo')} />
            </Campo>
          )}
          <BloqueError error={errorGlobal} testId="ERR_VALIDAR_VOUCHER_005" />
        </div>
      </div>
    </Modal>
  )
}
