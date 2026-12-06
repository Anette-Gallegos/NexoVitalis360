import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { interpretarError, type ErrorCitas } from '../errors'
import { useActualizarEspecialista, useCrearEspecialista, useEspecialidades } from '../hooks'
import { especialistaSchema, type EspecialistaForm } from '../schemas'
import type { Especialista } from '../types'
import { BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from './ui'

interface Props {
  especialista: Especialista | null // null = alta
  onClose: () => void
  onGuardado: (mensaje: string) => void
}

export default function ModalEspecialista({ especialista, onClose, onGuardado }: Props) {
  const modo = especialista ? 'editar' : 'crear'
  const especialidades = useEspecialidades()
  const crear = useCrearEspecialista()
  const actualizar = useActualizarEspecialista()
  const [error, setError] = useState<ErrorCitas | null>(null)

  const {
    register,
    handleSubmit,
    watch,
    trigger,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<EspecialistaForm>({
    resolver: zodResolver(especialistaSchema(modo)),
    defaultValues: {
      tipo_documento: 'DNI',
      nro_documento: '',
      nombres: '',
      apellidos: '',
      email: '',
      telefono: '',
      id_especialidad: especialista?.id_especialidad ?? '',
      nro_colegiatura_cmp: especialista?.nro_colegiatura_cmp ?? '',
      rne_subespecialidad: especialista?.rne_subespecialidad ?? '',
      tarifa_base_consulta: especialista?.tarifa_base_consulta ?? '',
      porcentaje_honorario: especialista?.porcentaje_honorario ?? '',
      activo: especialista?.activo ?? true,
    },
  })

  const tipoDocumento = watch('tipo_documento')
  const cerrar = useCierreSeguro(isDirty, isSubmitting, onClose)

  const guardar = handleSubmit(async (v) => {
    setError(null)
    try {
      if (especialista) {
        await actualizar.mutateAsync({
          id: especialista.id_especialista,
          payload: {
            id_especialidad: v.id_especialidad,
            nro_colegiatura_cmp: v.nro_colegiatura_cmp, // '' lo deja sin CMP
            rne_subespecialidad: v.rne_subespecialidad,
            tarifa_base_consulta: v.tarifa_base_consulta,
            porcentaje_honorario: v.porcentaje_honorario,
            activo: v.activo,
          },
        })
        onGuardado(`Especialista ${especialista.nombre_completo} actualizado.`)
      } else {
        const nuevo = await crear.mutateAsync({
          persona: {
            tipo_documento: v.tipo_documento,
            nro_documento: v.nro_documento,
            nombres: v.nombres,
            apellidos: v.apellidos,
            email: v.email,
            telefono: v.telefono,
          },
          id_especialidad: v.id_especialidad,
          ...(v.nro_colegiatura_cmp ? { nro_colegiatura_cmp: v.nro_colegiatura_cmp } : {}),
          rne_subespecialidad: v.rne_subespecialidad,
          tarifa_base_consulta: v.tarifa_base_consulta,
          porcentaje_honorario: v.porcentaje_honorario,
        })
        onGuardado(`Especialista ${nuevo.nombre_completo} registrado.`)
      }
    } catch (e) {
      setError(interpretarError(e))
    }
  })

  return (
    <Modal
      titulo={especialista ? 'Editar especialista' : 'Nuevo especialista'}
      testId="MDL_ESPECIALISTA_001"
      onClose={cerrar}
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_ESPECIALISTA_001" onClick={cerrar} disabled={isSubmitting}>
            Cancelar
          </Boton>
          <Boton data-testid="BTN_GUARDAR_ESPECIALISTA_001" variante="primario" cargando={isSubmitting} onClick={guardar}>
            Guardar
          </Boton>
        </>
      }
    >
      <form onSubmit={guardar} noValidate className="space-y-4">
        <p className="text-xs text-slate-500">
          <span className="text-red-600">*</span> Campo obligatorio
        </p>

        {modo === 'crear' && (
          <fieldset className="grid gap-3 md:grid-cols-2">
            <legend className="mb-1 text-sm font-semibold text-slate-800">Datos personales</legend>
            <Campo etiqueta="Tipo de documento" requerido>
              <select
                data-testid="SEL_TIPO_DOCUMENTO_001"
                className={claseInput}
                {...register('tipo_documento', {
                  onChange: () => {
                    if (errors.nro_documento) void trigger('nro_documento')
                  },
                })}
              >
                <option value="DNI">DNI</option>
                <option value="CE">Carné de extranjería</option>
                <option value="PASAPORTE">Pasaporte</option>
              </select>
            </Campo>
            <Campo etiqueta="N° de documento" requerido error={errors.nro_documento?.message}>
              <input
                data-testid="FLD_NRO_DOCUMENTO_001"
                className={claseInput}
                inputMode={tipoDocumento === 'DNI' ? 'numeric' : 'text'}
                maxLength={tipoDocumento === 'DNI' ? 8 : 12}
                autoComplete="off"
                {...register('nro_documento')}
              />
            </Campo>
            <Campo etiqueta="Nombres" requerido error={errors.nombres?.message}>
              <input data-testid="FLD_NOMBRES_001" className={claseInput} {...register('nombres')} />
            </Campo>
            <Campo etiqueta="Apellidos" requerido error={errors.apellidos?.message}>
              <input data-testid="FLD_APELLIDOS_001" className={claseInput} {...register('apellidos')} />
            </Campo>
            <Campo etiqueta="Correo (para notificaciones)" requerido error={errors.email?.message}>
              <input data-testid="FLD_EMAIL_001" type="email" className={claseInput} {...register('email')} />
            </Campo>
            <Campo etiqueta="Teléfono" requerido error={errors.telefono?.message}>
              <input
                data-testid="FLD_TELEFONO_001"
                type="tel"
                inputMode="tel"
                className={claseInput}
                {...register('telefono')}
              />
            </Campo>
          </fieldset>
        )}

        <fieldset className="grid gap-3 md:grid-cols-2">
          <legend className="mb-1 text-sm font-semibold text-slate-800">Datos profesionales y tarifas</legend>
          <Campo etiqueta="Especialidad" requerido error={errors.id_especialidad?.message}>
            <select data-testid="SEL_ESPECIALIDAD_001" className={claseInput} {...register('id_especialidad')}>
              <option value="">Seleccione…</option>
              {(especialidades.data ?? []).map((e) => (
                <option key={e.id_especialidad} value={e.id_especialidad}>
                  {e.nombre}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="N° colegiatura" opcional error={errors.nro_colegiatura_cmp?.message}>
            <input
              data-testid="FLD_NRO_COLEGIATURA_CMP_001"
              className={claseInput}
              maxLength={20}
              {...register('nro_colegiatura_cmp')}
            />
          </Campo>
          <Campo etiqueta="RNE subespecialidad" opcional error={errors.rne_subespecialidad?.message}>
            <input
              data-testid="FLD_RNE_SUBESPECIALIDAD_001"
              className={claseInput}
              maxLength={20}
              {...register('rne_subespecialidad')}
            />
          </Campo>
          <Campo etiqueta="Tarifa base de consulta (S/)" requerido error={errors.tarifa_base_consulta?.message}>
            <input
              data-testid="FLD_TARIFA_BASE_001"
              inputMode="decimal"
              className={claseInput}
              {...register('tarifa_base_consulta')}
            />
          </Campo>
          <Campo etiqueta="Porcentaje de honorario (1–100)" requerido error={errors.porcentaje_honorario?.message}>
            <input
              data-testid="FLD_PORCENTAJE_HONORARIO_001"
              inputMode="decimal"
              className={claseInput}
              {...register('porcentaje_honorario')}
            />
          </Campo>
          <label className="flex items-center gap-2 self-end pb-2 text-sm text-slate-700">
            <input type="checkbox" data-testid="CHK_ACTIVO_001" {...register('activo')} />
            Especialista activo
          </label>
        </fieldset>

        <BloqueError error={error} testId="ERR_ESPECIALISTA_001" />
      </form>
    </Modal>
  )
}