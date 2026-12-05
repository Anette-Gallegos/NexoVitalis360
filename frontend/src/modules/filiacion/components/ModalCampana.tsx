import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { erroresDeCampo, mensajeDeError } from '@/api/errors'
import { useActualizarCampana, useCrearCampana } from '../hooks'
import { campanaSchema, type CampanaForm } from '../schemas'
import type { Campana, CampanaPayload } from '../types'
import { AlertaFormulario, Campo, Modal, btnPrimario, btnSecundario, inputCls, useCierreSeguro } from './ui'

interface Props {
  campana?: Campana
  onClose: () => void
}

const CAMPOS = [
  'nombre',
  'descripcion',
  'especialidad_objetivo',
  'fecha_inicio',
  'fecha_fin',
  'descuento_porcentaje',
  'cupos_totales',
] as const

function valoresIniciales(c?: Campana): CampanaForm {
  return {
    nombre: c?.nombre ?? '',
    descripcion: c?.descripcion ?? '',
    especialidad_objetivo: c?.especialidad_objetivo ?? '',
    fecha_inicio: c?.fecha_inicio ?? '',
    fecha_fin: c?.fecha_fin ?? '',
    descuento_porcentaje: c?.descuento_porcentaje ?? '0',
    cupos_totales: String(c?.cupos_totales ?? 0),
    activo: c?.activo ?? true,
  }
}

export default function ModalCampana({ campana, onClose }: Props) {
  const editando = !!campana
  const crear = useCrearCampana()
  const actualizar = useActualizarCampana()
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<CampanaForm>({
    resolver: zodResolver(campanaSchema),
    defaultValues: valoresIniciales(campana),
    mode: 'onTouched',
  })

  const cerrar = useCierreSeguro(isDirty, isSubmitting, onClose)

  const enviar = handleSubmit(async (v) => {
    setErrorGeneral(null)
    const payload: CampanaPayload = {
      nombre: v.nombre.trim(),
      descripcion: v.descripcion.trim(),
      especialidad_objetivo: v.especialidad_objetivo.trim(),
      fecha_inicio: v.fecha_inicio,
      fecha_fin: v.fecha_fin,
      descuento_porcentaje: v.descuento_porcentaje.trim().replace(',', '.'),
      cupos_totales: Number(v.cupos_totales),
      activo: v.activo,
    }
    try {
      if (campana) await actualizar.mutateAsync({ id: campana.id_campana, payload })
      else await crear.mutateAsync(payload)
      onClose()
    } catch (e) {
      let marcado = false
      for (const [campo, mensaje] of Object.entries(erroresDeCampo(e))) {
        if ((CAMPOS as readonly string[]).includes(campo)) {
          setError(campo as (typeof CAMPOS)[number], { type: 'server', message: mensaje })
          marcado = true
        }
      }
      if (!marcado) setErrorGeneral(mensajeDeError(e))
    }
  })

  return (
    <Modal testid="MDL_CAMPANA_001" titulo={editando ? 'Editar campaña de salud' : 'Nueva campaña de salud'} onClose={cerrar}>
      <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
        <AlertaFormulario mensaje={errorGeneral} testid="MDL_CAMPANA_001_ERROR" />

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo etiqueta="Nombre" htmlFor="FLD_CAMP_NOMBRE_001" requerido error={errors.nombre?.message} className="sm:col-span-2">
            <input id="FLD_CAMP_NOMBRE_001" data-testid="FLD_CAMP_NOMBRE_001" className={inputCls} {...register('nombre')} />
          </Campo>
          <Campo etiqueta="Especialidad objetivo" htmlFor="FLD_CAMP_ESPECIALIDAD_001" error={errors.especialidad_objetivo?.message}>
            <input id="FLD_CAMP_ESPECIALIDAD_001" data-testid="FLD_CAMP_ESPECIALIDAD_001" className={inputCls} {...register('especialidad_objetivo')} />
          </Campo>
          <Campo etiqueta="Descuento (%)" htmlFor="FLD_CAMP_DESCUENTO_001" requerido error={errors.descuento_porcentaje?.message}>
            <input id="FLD_CAMP_DESCUENTO_001" data-testid="FLD_CAMP_DESCUENTO_001" inputMode="decimal" className={inputCls} {...register('descuento_porcentaje')} />
          </Campo>
          <Campo etiqueta="Fecha de inicio" htmlFor="FLD_CAMP_INICIO_001" requerido error={errors.fecha_inicio?.message}>
            <input id="FLD_CAMP_INICIO_001" data-testid="FLD_CAMP_INICIO_001" type="date" className={inputCls} {...register('fecha_inicio')} />
          </Campo>
          <Campo etiqueta="Fecha de fin" htmlFor="FLD_CAMP_FIN_001" requerido error={errors.fecha_fin?.message}>
            <input id="FLD_CAMP_FIN_001" data-testid="FLD_CAMP_FIN_001" type="date" className={inputCls} {...register('fecha_fin')} />
          </Campo>
          <Campo etiqueta="Cupos totales" htmlFor="FLD_CAMP_CUPOS_001" requerido error={errors.cupos_totales?.message}>
            <input id="FLD_CAMP_CUPOS_001" data-testid="FLD_CAMP_CUPOS_001" inputMode="numeric" className={inputCls} {...register('cupos_totales')} />
          </Campo>
          <label className="flex items-center gap-2 self-end pb-2 text-sm">
            <input type="checkbox" data-testid="CHK_CAMP_ACTIVA_001" className="h-4 w-4 accent-teal-600" {...register('activo')} />
            Campaña activa
          </label>
        </div>

        <Campo etiqueta="Descripción" htmlFor="TXA_CAMP_DESCRIPCION_001" error={errors.descripcion?.message}>
          <textarea id="TXA_CAMP_DESCRIPCION_001" data-testid="TXA_CAMP_DESCRIPCION_001" rows={3} className={inputCls} {...register('descripcion')} />
        </Campo>

        <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
          <button type="button" className={btnSecundario} onClick={cerrar} disabled={isSubmitting} data-testid="BTN-CANCELAR_CAMPANA_001">
            Cancelar
          </button>
          <button type="submit" className={btnPrimario} disabled={isSubmitting} data-testid="BTN-GUARDAR_CAMPANA_001">
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {editando ? 'Guardar cambios' : 'Crear campaña'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
