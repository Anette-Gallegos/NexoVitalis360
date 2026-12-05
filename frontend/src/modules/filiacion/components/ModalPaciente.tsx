import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { codigoDeError, erroresDeCampo, mensajeDeError } from '@/api/errors'
import { pacienteSchema, type PacienteForm } from '../schemas'
import { useActualizarPaciente, useCrearPaciente } from '../hooks'
import type { EstadoOperativo, Paciente, PacientePayload } from '../types'
import { calcularEdad, edadATexto, fechaMinimaMenor, hoyISO } from '../utils'
import { AlertaFormulario, Campo, Modal, btnPrimario, btnSecundario, inputCls, useCierreSeguro } from './ui'

interface Props {
  /** Si se indica, el modal edita ese paciente; si no, crea uno nuevo. */
  paciente?: Paciente
  onClose: () => void
  onGuardado?: (paciente: Paciente) => void
}

const CAMPOS = [
  'nombres',
  'apellidos',
  'nro_documento',
  'genero',
  'fecha_nacimiento',
  'telefono_principal',
  'telefono_secundario',
  'correo',
  'comorbilidades',
] as const

const TRANSICIONES: Record<EstadoOperativo, EstadoOperativo[]> = {
  Activo: ['Activo', 'Inactivo'],
  Reingreso: ['Reingreso', 'Activo', 'Inactivo'],
  Inactivo: ['Inactivo', 'Reingreso'],
}

function valoresIniciales(p?: Paciente): PacienteForm {
  return {
    nombres: p?.nombres ?? '',
    apellidos: p?.apellidos ?? '',
    nro_documento: p?.nro_documento ?? '',
    genero: p?.genero ?? '',
    fecha_nacimiento: p?.fecha_nacimiento ?? '',
    telefono_principal: p?.telefono_principal ?? '',
    telefono_secundario: p?.telefono_secundario ?? '',
    correo: p?.correo ?? '',
    es_tea: p?.es_tea ?? false,
    es_tdah: p?.es_tdah ?? false,
    caso_psicologico_complejo: p?.caso_psicologico_complejo ? 'SI' : 'NO',
    estado_operativo: p?.estado_operativo ?? 'Activo',
    comorbilidades: p?.comorbilidades ?? '',
  }
}

export default function ModalPaciente({ paciente, onClose, onGuardado }: Props) {
  const editando = !!paciente
  const crear = useCrearPaciente()
  const actualizar = useActualizarPaciente(paciente?.id_paciente ?? '')
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    watch,
    setError,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<PacienteForm>({
    resolver: zodResolver(pacienteSchema),
    defaultValues: valoresIniciales(paciente),
    mode: 'onTouched',
  })

  const cerrar = useCierreSeguro(isDirty, isSubmitting, onClose)
  const fechaNac = watch('fecha_nacimiento')
  const edadCalculada = edadATexto(calcularEdad(fechaNac ?? ''))
  const estadosDisponibles = editando ? TRANSICIONES[paciente.estado_operativo] : (['Activo'] as EstadoOperativo[])

  const enviar = handleSubmit(async (v) => {
    setErrorGeneral(null)
    const base: PacientePayload = {
      nombres: v.nombres.trim(),
      apellidos: v.apellidos.trim(),
      nro_documento: v.nro_documento.trim(),
      genero: v.genero,
      fecha_nacimiento: v.fecha_nacimiento,
      telefono_principal: v.telefono_principal.trim(),
      telefono_secundario: v.telefono_secundario.trim(),
      correo: v.correo.trim(),
      es_tea: v.es_tea,
      es_tdah: v.es_tdah,
      caso_psicologico_complejo: v.caso_psicologico_complejo === 'SI',
      comorbilidades: v.comorbilidades.trim(),
    }
    try {
      let guardado: Paciente
      if (paciente) {
        // El estado solo se envía si cambió: la transición la valida el backend.
        const payload: Partial<PacientePayload> =
          v.estado_operativo !== paciente.estado_operativo ? { ...base, estado_operativo: v.estado_operativo } : base
        guardado = await actualizar.mutateAsync(payload)
      } else {
        guardado = await crear.mutateAsync(base)
      }
      onGuardado?.(guardado)
      onClose()
    } catch (e) {
      const porCampo = erroresDeCampo(e)
      const codigo = codigoDeError(e)
      const detalle = mensajeDeError(e)
      let marcado = false
      for (const [campo, mensaje] of Object.entries(porCampo)) {
        if ((CAMPOS as readonly string[]).includes(campo)) {
          setError(campo as (typeof CAMPOS)[number], { type: 'server', message: mensaje })
          marcado = true
        }
      }
      if (codigo === 'DOCUMENTO_DUPLICADO' || codigo === 'DOCUMENTO_EN_BAJA') {
        setError('nro_documento', { type: 'server', message: detalle })
        marcado = true
      } else if (codigo === 'NOMBRE_DUPLICADO') {
        setError('nombres', { type: 'server', message: detalle })
        marcado = true
      }
      if (!marcado) setErrorGeneral(detalle)
    }
  })

  return (
    <Modal
      testid="MOD_CREAR_PACIENTE_001"
      titulo={editando ? 'Editar paciente' : 'Nuevo paciente'}
      onClose={cerrar}
      ancho="max-w-3xl"
    >
      <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
        <AlertaFormulario mensaje={errorGeneral} testid="MOD_CREAR_PACIENTE_001_ERROR" />

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo etiqueta="Nombres" htmlFor="FLD_NOMBRES_001" requerido error={errors.nombres?.message}>
            <input id="FLD_NOMBRES_001" data-testid="FLD_NOMBRES_001" className={inputCls} autoComplete="off" {...register('nombres')} />
          </Campo>
          <Campo etiqueta="Apellidos" htmlFor="FLD_APELLIDOS_001" requerido error={errors.apellidos?.message}>
            <input id="FLD_APELLIDOS_001" data-testid="FLD_APELLIDOS_001" className={inputCls} autoComplete="off" {...register('apellidos')} />
          </Campo>
          <Campo etiqueta="DNI" htmlFor="FLD_DNI_001" requerido error={errors.nro_documento?.message} ayuda="8 dígitos, único entre pacientes activos">
            <input
              id="FLD_DNI_001"
              data-testid="FLD_DNI_001"
              className={inputCls}
              inputMode="numeric"
              maxLength={8}
              autoComplete="off"
              {...register('nro_documento')}
            />
          </Campo>
          <Campo etiqueta="Género" htmlFor="SEL_GENERO_001" error={errors.genero?.message}>
            <select id="SEL_GENERO_001" data-testid="SEL_GENERO_001" className={inputCls} {...register('genero')}>
              <option value="">Sin especificar</option>
              <option value="Masculino">Masculino</option>
              <option value="Femenino">Femenino</option>
              <option value="Otro">Otro</option>
            </select>
          </Campo>
          <Campo etiqueta="Fecha de nacimiento" htmlFor="FLD_FEC_NAC_001" requerido error={errors.fecha_nacimiento?.message} ayuda="Debe ser menor de 18 años">
            <input
              id="FLD_FEC_NAC_001"
              data-testid="FLD_FEC_NAC_001"
              type="date"
              min={fechaMinimaMenor()}
              max={hoyISO()}
              className={inputCls}
              {...register('fecha_nacimiento')}
            />
          </Campo>
          <Campo etiqueta="Edad calculada" htmlFor="FLD_EDAD_CALCULADA_001">
            <input
              id="FLD_EDAD_CALCULADA_001"
              data-testid="FLD_EDAD_CALCULADA_001"
              className={inputCls}
              value={edadCalculada}
              readOnly
              tabIndex={-1}
              placeholder="X años, Y meses"
            />
          </Campo>
          <Campo etiqueta="Teléfono principal" htmlFor="FLD_TEL_PRINCIPAL_001" requerido error={errors.telefono_principal?.message}>
            <input id="FLD_TEL_PRINCIPAL_001" data-testid="FLD_TEL_PRINCIPAL_001" type="tel" className={inputCls} {...register('telefono_principal')} />
          </Campo>
          <Campo etiqueta="Teléfono secundario" htmlFor="FLD_TEL_SECUNDARIO_001" error={errors.telefono_secundario?.message}>
            <input id="FLD_TEL_SECUNDARIO_001" data-testid="FLD_TEL_SECUNDARIO_001" type="tel" className={inputCls} {...register('telefono_secundario')} />
          </Campo>
          <Campo etiqueta="Correo electrónico" htmlFor="FLD_CORREO_001" error={errors.correo?.message} className="sm:col-span-2">
            <input id="FLD_CORREO_001" data-testid="FLD_CORREO_001" type="email" className={inputCls} {...register('correo')} />
          </Campo>
        </div>

        <fieldset className="grid gap-4 rounded-md border border-slate-200 p-3 sm:grid-cols-4">
          <legend className="px-1 text-sm font-medium text-slate-700">Etiquetas clínicas</legend>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" data-testid="CHK_TEA_001" className="h-4 w-4 accent-teal-600" {...register('es_tea')} />
            TEA
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" data-testid="CHK_TDAH_001" className="h-4 w-4 accent-teal-600" {...register('es_tdah')} />
            TDAH
          </label>
          <Campo etiqueta="Caso psicológico complejo" htmlFor="SEL_RIESGO_001" className="sm:col-span-2">
            <select id="SEL_RIESGO_001" data-testid="SEL_RIESGO_001" className={inputCls} {...register('caso_psicologico_complejo')}>
              <option value="NO">No</option>
              <option value="SI">Sí</option>
            </select>
          </Campo>
        </fieldset>

        <Campo
          etiqueta="Estado operativo"
          htmlFor="SEL_ESTADO_OPERATIVO_001"
          error={errors.estado_operativo?.message}
          ayuda={
            editando
              ? 'Inactivo → Reingreso → Activo. Consolidar el Reingreso exige pre-triaje y consentimiento actualizados.'
              : 'Todo paciente nuevo ingresa como Activo.'
          }
        >
          <select
            id="SEL_ESTADO_OPERATIVO_001"
            data-testid="SEL_ESTADO_OPERATIVO_001"
            className={inputCls}
            {...register('estado_operativo')}
          >
            {estadosDisponibles.map((e) => (
              <option key={e} value={e}>
                {e}
              </option>
            ))}
          </select>
        </Campo>

        <Campo etiqueta="Comorbilidades" htmlFor="TXA_COMORBILIDADES_001" error={errors.comorbilidades?.message}>
          <textarea id="TXA_COMORBILIDADES_001" data-testid="TXA_COMORBILIDADES_001" rows={3} className={inputCls} {...register('comorbilidades')} />
        </Campo>

        <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
          <button type="button" className={btnSecundario} onClick={cerrar} disabled={isSubmitting} data-testid="BTN-CANCELAR_PACIENTE_001">
            Cancelar
          </button>
          <button type="submit" className={btnPrimario} disabled={isSubmitting} data-testid="BTN-GUARDAR_PACIENTE_001">
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {editando ? 'Guardar cambios' : 'Registrar paciente'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
