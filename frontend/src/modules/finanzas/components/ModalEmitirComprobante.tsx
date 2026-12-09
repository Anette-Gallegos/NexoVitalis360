import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from '../../citas/components/ui'
import { interpretarError, type ErrorFinanzas } from '../errores'
import { useEmitirComprobante } from '../hooks'
import { comprobanteSchema, type ComprobanteForm } from '../schemas'
import type { Comprobante, Pago } from '../types'
import { calcularIgv, soles } from '../utils'

interface Props {
  pago: Pago
  onClose: () => void
  onEmitido: (c: Comprobante) => void
}

export default function ModalEmitirComprobante({ pago, onClose, onEmitido }: Props) {
  const { register, handleSubmit, watch, setError, formState: { errors, isDirty } } = useForm<ComprobanteForm>({
    resolver: zodResolver(comprobanteSchema),
    defaultValues: { tipo_comprobante: 'BOLETA', doc_receptor: '', nombre_razon_social: '', simular_fallo: false },
  })
  const [errorGlobal, setErrorGlobal] = useState<ErrorFinanzas | null>(null)
  const emitir = useEmitirComprobante()
  const cerrar = useCierreSeguro(isDirty, emitir.isPending, onClose)
  const tipo = watch('tipo_comprobante')
  const esFactura = tipo === 'FACTURA'
  const { subtotal, igv, total } = calcularIgv(pago.monto_pagado)

  const onSubmit = handleSubmit(async (v) => {
    setErrorGlobal(null)
    try {
      const comp = await emitir.mutateAsync({
        idPago: pago.id_pago,
        datos: {
          tipo_comprobante: v.tipo_comprobante,
          doc_receptor: v.doc_receptor,
          nombre_razon_social: v.nombre_razon_social,
          simular_fallo: import.meta.env.DEV ? v.simular_fallo : false,
        },
      })
      onEmitido(comp)
    } catch (e) {
      const err = interpretarError(e)
      setErrorGlobal(err)
      if (err.campos.doc_receptor) setError('doc_receptor', { message: err.campos.doc_receptor })
      if (err.campos.nombre_razon_social) setError('nombre_razon_social', { message: err.campos.nombre_razon_social })
    }
  })

  return (
    <Modal
      titulo="Emitir comprobante electrónico"
      testId="MDL_EMITIR_COMPROBANTE_001"
      onClose={cerrar}
      ancho="max-w-xl"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_EMISION_005" onClick={cerrar} disabled={emitir.isPending}>
            Cancelar
          </Boton>
          <Boton data-testid="BTN_CONFIRMAR_EMISION_005" variante="primario" cargando={emitir.isPending} onClick={onSubmit}>
            Emitir {esFactura ? 'factura' : 'boleta'}
          </Boton>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <p className="text-sm text-slate-600">
          Paciente: <strong>{pago.paciente_nombre}</strong>
        </p>
        <Campo etiqueta="Tipo de comprobante" error={errors.tipo_comprobante?.message}>
          <select data-testid="SEL_TIPO_COMPROBANTE_005" className={claseInput} {...register('tipo_comprobante')}>
            <option value="BOLETA">Boleta (serie B001)</option>
            <option value="FACTURA">Factura (serie F001)</option>
          </select>
        </Campo>
        <Campo etiqueta={esFactura ? 'RUC (11 dígitos, inicia con 10 o 20)' : 'DNI (8 dígitos)'} error={errors.doc_receptor?.message}>
          <input
            type="text"
            inputMode="numeric"
            maxLength={esFactura ? 11 : 8}
            data-testid="FLD_DOC_RECEPTOR_005"
            className={claseInput}
            placeholder={esFactura ? '20123456789' : 'Vacío: se usa el DNI del apoderado'}
            {...register('doc_receptor')}
          />
        </Campo>
        <Campo etiqueta={esFactura ? 'Razón social' : 'Nombre del receptor'} error={errors.nombre_razon_social?.message}>
          <input
            type="text"
            data-testid="FLD_RAZON_SOCIAL_005"
            className={claseInput}
            placeholder={esFactura ? 'Obligatoria en facturas' : 'Vacío: se usa el nombre del apoderado'}
            {...register('nombre_razon_social')}
          />
        </Campo>

        <dl data-testid="DESGLOSE_IGV_005" className="grid grid-cols-2 gap-y-1 rounded-md bg-slate-50 p-3 text-sm md:w-2/3">
          <dt className="text-slate-600">Subtotal</dt>
          <dd data-testid="TXT_SUBTOTAL_005" className="text-right">{soles(subtotal)}</dd>
          <dt className="text-slate-600">IGV (18%)</dt>
          <dd data-testid="TXT_IGV_005" className="text-right">{soles(igv)}</dd>
          <dt className="font-semibold">Total S/</dt>
          <dd data-testid="TXT_TOTAL_005" className="text-right font-semibold">{soles(total)}</dd>
        </dl>

        {import.meta.env.DEV && (
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" data-testid="CHK_SIMULAR_FALLO_005" {...register('simular_fallo')} />
            Simular fallo de SUNAT (solo desarrollo): queda PENDIENTE y se encola el reintento
          </label>
        )}
        <BloqueError error={errorGlobal} testId="ERR_EMITIR_COMPROBANTE_005" />
      </form>
    </Modal>
  )
}
