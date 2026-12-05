import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { codigoDeError, erroresDeCampo, mensajeDeError } from '@/api/errors'
import { useActualizarApoderado, useRegistrarApoderado } from '../hooks'
import { apoderadoSchema, type ApoderadoForm } from '../schemas'
import type { Apoderado, ApoderadoPayload } from '../types'
import { hoyISO } from '../utils'
import { AlertaFormulario, Campo, Modal, btnPrimario, btnSecundario, inputCls, useCierreSeguro } from './ui'

interface Props {
  pacienteId: string
  /** Si se indica, se edita ese apoderado (documento inmutable). */
  apoderado?: Apoderado
  onClose: () => void
}

const CAMPOS = [
  'tipo_documento',
  'nro_documento',
  'nombres',
  'apellidos',
  'fecha_nacimiento',
  'telefono',
  'correo',
  'vinculo_parentesco',
  'ocupacion',
  'contacto_emergencia',
] as const

function valoresIniciales(a?: Apoderado): ApoderadoForm {
  return {
    tipo_documento: a?.tipo_documento ?? 'DNI',
    nro_documento: a?.nro_documento ?? '',
    nombres: a?.nombres ?? '',
    apellidos: a?.apellidos ?? '',
    fecha_nacimiento: a?.fecha_nacimiento ?? '',
    telefono: a?.telefono ?? '',
    correo: a?.correo ?? '',
    vinculo_parentesco: a?.vinculo_parentesco ?? 'MADRE',
    ocupacion: a?.ocupacion ?? '',
    contacto_emergencia: a?.contacto_emergencia ?? '',
  }
}

export default function ModalApoderado({ pacienteId, apoderado, onClose }: Props) {
  const editando = !!apoderado
  const registrar = useRegistrarApoderado(pacienteId)
  const actualizar = useActualizarApoderado(pacienteId)
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<ApoderadoForm>({
    resolver: zodResolver(apoderadoSchema),
    defaultValues: valoresIniciales(apoderado),
    mode: 'onTouched',
  })

  const cerrar = useCierreSeguro(isDirty, isSubmitting, onClose)

  const enviar = handleSubmit(async (v) => {
    setErrorGeneral(null)
    const comun = {
      nombres: v.nombres.trim(),
      apellidos: v.apellidos.trim(),
      telefono: v.telefono.trim(),
      correo: v.correo.trim(),
      vinculo_parentesco: v.vinculo_parentesco,
      ocupacion: v.ocupacion.trim(),
      contacto_emergencia: v.contacto_emergencia.trim(),
      ...(v.fecha_nacimiento ? { fecha_nacimiento: v.fecha_nacimiento } : {}),
    }
    try {
      if (apoderado) {
        await actualizar.mutateAsync({ id: apoderado.id_apoderado, payload: comun })
      } else {
        const payload: ApoderadoPayload = {
          ...comun,
          tipo_documento: v.tipo_documento,
          nro_documento: v.nro_documento.trim(),
        }
        await registrar.mutateAsync(payload)
      }
      onClose()
    } catch (e) {
      const detalle = mensajeDeError(e)
      let marcado = false
      for (const [campo, mensaje] of Object.entries(erroresDeCampo(e))) {
        if ((CAMPOS as readonly string[]).includes(campo)) {
          setError(campo as (typeof CAMPOS)[number], { type: 'server', message: mensaje })
          marcado = true
        }
      }
      if (codigoDeError(e) === 'DOCUMENTO_EN_BAJA') {
        setError('nro_documento', { type: 'server', message: detalle })
        marcado = true
      }
      if (!marcado) setErrorGeneral(detalle)
    }
  })

  return (
    <Modal
      testid="MDL_APODERADO_001"
      titulo={editando ? 'Editar apoderado' : 'Vincular apoderado legal'}
      onClose={cerrar}
      ancho="max-w-3xl"
    >
      <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
        {!editando && (
          <p className="rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-600">
            Si el documento ya pertenece a un apoderado registrado (por ejemplo, de un hermano) se reutiliza y se
            vincula a este paciente. Reemplaza al apoderado actual, si lo hubiera.
          </p>
        )}
        <AlertaFormulario mensaje={errorGeneral} testid="MDL_APODERADO_001_ERROR" />

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo etiqueta="Tipo de documento" htmlFor="FLD_APO_TIPO_DOC_001" error={errors.tipo_documento?.message}>
            {editando ? (
              <input
                id="FLD_APO_TIPO_DOC_001"
                data-testid="FLD_APO_TIPO_DOC_001"
                className={inputCls}
                readOnly
                {...register('tipo_documento')}
              />
            ) : (
              <select
                id="FLD_APO_TIPO_DOC_001"
                data-testid="FLD_APO_TIPO_DOC_001"
                className={inputCls}
                {...register('tipo_documento')}
              >
                <option value="DNI">DNI</option>
                <option value="CE">Carné de extranjería</option>
                <option value="PASAPORTE">Pasaporte</option>
              </select>
            )}
          </Campo>
          <Campo etiqueta="N.º de documento" htmlFor="FLD_APO_DNI_001" requerido error={errors.nro_documento?.message}>
            <input
              id="FLD_APO_DNI_001"
              data-testid="FLD_APO_DNI_001"
              className={inputCls}
              readOnly={editando}
              autoComplete="off"
              maxLength={12}
              {...register('nro_documento')}
            />
          </Campo>
          <Campo etiqueta="Nombres" htmlFor="FLD_APO_NOMBRES_001" requerido error={errors.nombres?.message}>
            <input id="FLD_APO_NOMBRES_001" data-testid="FLD_APO_NOMBRES_001" className={inputCls} {...register('nombres')} />
          </Campo>
          <Campo etiqueta="Apellidos" htmlFor="FLD_APO_APELLIDOS_001" requerido error={errors.apellidos?.message}>
            <input id="FLD_APO_APELLIDOS_001" data-testid="FLD_APO_APELLIDOS_001" className={inputCls} {...register('apellidos')} />
          </Campo>
          <Campo etiqueta="Vínculo" htmlFor="SEL_APO_VINCULO_001" requerido error={errors.vinculo_parentesco?.message}>
            <select id="SEL_APO_VINCULO_001" data-testid="SEL_APO_VINCULO_001" className={inputCls} {...register('vinculo_parentesco')}>
              <option value="MADRE">Madre</option>
              <option value="PADRE">Padre</option>
              <option value="TUTOR_LEGAL">Tutor legal</option>
            </select>
          </Campo>
          <Campo etiqueta="Fecha de nacimiento" htmlFor="FLD_APO_FEC_NAC_001" error={errors.fecha_nacimiento?.message} ayuda="Opcional; debe ser mayor de edad">
            <input id="FLD_APO_FEC_NAC_001" data-testid="FLD_APO_FEC_NAC_001" type="date" max={hoyISO()} className={inputCls} {...register('fecha_nacimiento')} />
          </Campo>
          <Campo etiqueta="Teléfono" htmlFor="FLD_APO_TELEFONO_001" requerido error={errors.telefono?.message}>
            <input id="FLD_APO_TELEFONO_001" data-testid="FLD_APO_TELEFONO_001" type="tel" className={inputCls} {...register('telefono')} />
          </Campo>
          <Campo etiqueta="Correo electrónico" htmlFor="FLD_APO_CORREO_001" error={errors.correo?.message}>
            <input id="FLD_APO_CORREO_001" data-testid="FLD_APO_CORREO_001" type="email" className={inputCls} {...register('correo')} />
          </Campo>
          <Campo etiqueta="Ocupación" htmlFor="FLD_APO_OCUPACION_001" error={errors.ocupacion?.message}>
            <input id="FLD_APO_OCUPACION_001" data-testid="FLD_APO_OCUPACION_001" className={inputCls} {...register('ocupacion')} />
          </Campo>
          <Campo etiqueta="Contacto de emergencia" htmlFor="FLD_APO_EMERGENCIA_001" error={errors.contacto_emergencia?.message}>
            <input id="FLD_APO_EMERGENCIA_001" data-testid="FLD_APO_EMERGENCIA_001" className={inputCls} {...register('contacto_emergencia')} />
          </Campo>
        </div>

        <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
          <button type="button" className={btnSecundario} onClick={cerrar} disabled={isSubmitting} data-testid="BTN-CANCELAR_APODERADO_001">
            Cancelar
          </button>
          <button type="submit" className={btnPrimario} disabled={isSubmitting} data-testid="BTN-GUARDAR_APODERADO_001">
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {editando ? 'Guardar cambios' : 'Vincular apoderado'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
