import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { interpretarError, type ErrorCitas } from '../errors'
import { useEspecialistas, useGenerarLote } from '../hooks'
import { DIAS_SEMANA, generarLoteSchema, type GenerarLoteForm } from '../schemas'
import type { DiaSemana } from '../types'
import { hoyLima, minutosDe, sumarDias } from '../utils'
import { Aviso, BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from './ui'

const INDICE_DIA: Record<DiaSemana, number> = { LUN: 1, MAR: 2, MIE: 3, JUE: 4, VIE: 5, SAB: 6, DOM: 0 }
const ETIQUETA_DIA: Record<DiaSemana, string> = {
  LUN: 'Lun',
  MAR: 'Mar',
  MIE: 'Mié',
  JUE: 'Jue',
  VIE: 'Vie',
  SAB: 'Sáb',
  DOM: 'Dom',
}

interface Props {
  idEspecialistaInicial?: string
  onClose: () => void
  onGenerado: (mensaje: string) => void
}

export default function ModalGenerarHorarios({ idEspecialistaInicial = '', onClose, onGenerado }: Props) {
  const hoy = hoyLima()
  const especialistas = useEspecialistas({ activo: true })
  const generar = useGenerarLote()
  const [error, setError] = useState<ErrorCitas | null>(null)

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isDirty },
  } = useForm<GenerarLoteForm>({
    resolver: zodResolver(generarLoteSchema),
    defaultValues: {
      id_especialista: idEspecialistaInicial,
      fecha_inicio: sumarDias(hoy, 1),
      fecha_fin: sumarDias(hoy, 7),
      dias_semana: ['LUN', 'MAR', 'MIE', 'JUE', 'VIE'],
      hora_inicio_jornada: '08:00',
      hora_fin_jornada: '12:00',
      duracion_bloque_min: 30,
      consultorio_ubicacion: '',
    },
  })
  
  const cerrar = useCierreSeguro(isDirty, generar.isPending, onClose)
  const dias = watch('dias_semana')
  const ini = watch('fecha_inicio')
  const fin = watch('fecha_fin')
  const hIni = watch('hora_inicio_jornada')
  const hFin = watch('hora_fin_jornada')
  const dur = watch('duracion_bloque_min')

  const estimado = useMemo(() => {
    if (!ini || !fin || fin < ini || !dur || dur < 10 || !hIni || !hFin) return 0
    const porDia = Math.max(0, Math.floor((minutosDe(hFin) - minutosDe(hIni)) / dur))
    let total = 0
    for (let f = ini; f <= fin && total < 100_000; f = sumarDias(f, 1)) {
      const dow = new Date(`${f}T00:00:00Z`).getUTCDay()
      if ((dias ?? []).some((d) => INDICE_DIA[d] === dow)) total += porDia
    }
    return total
  }, [ini, fin, hIni, hFin, dur, dias])

  const alternarDia = (d: DiaSemana) => {
    const actual = new Set(dias ?? [])
    if (actual.has(d)) actual.delete(d)
    else actual.add(d)
    setValue('dias_semana', DIAS_SEMANA.filter((x) => actual.has(x)), { shouldValidate: true, shouldDirty: true })
  }

  const enviar = handleSubmit(async (v) => {
    setError(null)
    try {
      const r = await generar.mutateAsync({ ...v, consultorio_ubicacion: v.consultorio_ubicacion || undefined })
      onGenerado(`Se generaron ${r.total_creados} franjas.`)
    } catch (e) {
      setError(interpretarError(e))
    }
  })

  return (
    <Modal
      titulo="Generar horarios en lote"
      testId="MDL_GENERAR_HORARIOS_001"
      onClose={onClose}
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_GENERAR_001" onClick={onClose} disabled={generar.isPending}>
            Cancelar
          </Boton>
          <Boton data-testid="BTN_GENERAR_001" variante="primario" cargando={generar.isPending} onClick={enviar}>
            Generar {estimado > 0 ? `${estimado} franjas` : ''}
          </Boton>
        </>
      }
    >
      <form onSubmit={enviar} noValidate className="space-y-3">
        <Campo etiqueta="Especialista" error={errors.id_especialista?.message}>
          <select data-testid="SEL_ESPECIALISTA_GEN_001" className={claseInput} {...register('id_especialista')}>
            <option value="">Seleccione…</option>
            {(especialistas.data ?? []).map((e) => (
              <option key={e.id_especialista} value={e.id_especialista}>
                {e.nombre_completo} · {e.especialidad_nombre}
              </option>
            ))}
          </select>
        </Campo>

        <div className="grid gap-3 md:grid-cols-2">
          <Campo etiqueta="Fecha de inicio" error={errors.fecha_inicio?.message}>
            <input type="date" data-testid="FLD_FECHA_INICIO_001" className={claseInput} {...register('fecha_inicio')} />
          </Campo>
          <Campo etiqueta="Fecha de fin" error={errors.fecha_fin?.message}>
            <input type="date" data-testid="FLD_FECHA_FIN_001" className={claseInput} {...register('fecha_fin')} />
          </Campo>
        </div>

        <div data-testid="CHK_DIAS_SEMANA_001">
          <span className="mb-1 block text-sm font-medium text-slate-700">Días de la semana</span>
          <div className="flex flex-wrap gap-1.5">
            {DIAS_SEMANA.map((d) => {
              const activo = (dias ?? []).includes(d)
              return (
                <button
                  key={d}
                  type="button"
                  aria-pressed={activo}
                  data-testid={`BTN_DIA_${d}_001`}
                  onClick={() => alternarDia(d)}
                  className={`rounded-md border px-3 py-1 text-sm font-medium ${
                    activo ? 'border-sky-600 bg-sky-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {ETIQUETA_DIA[d]}
                </button>
              )
            })}
          </div>
          {errors.dias_semana?.message && (
            <span role="alert" className="mt-1 block text-xs text-rose-600">
              {errors.dias_semana.message}
            </span>
          )}
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <Campo etiqueta="Inicio de jornada" error={errors.hora_inicio_jornada?.message}>
            <input type="time" data-testid="FLD_HORA_INICIO_JORNADA_001" className={claseInput} {...register('hora_inicio_jornada')} />
          </Campo>
          <Campo etiqueta="Fin de jornada" error={errors.hora_fin_jornada?.message}>
            <input type="time" data-testid="FLD_HORA_FIN_JORNADA_001" className={claseInput} {...register('hora_fin_jornada')} />
          </Campo>
          <Campo etiqueta="Duración del bloque" error={errors.duracion_bloque_min?.message}>
            <select
              data-testid="SEL_DURACION_BLOQUE_001"
              className={claseInput}
              {...register('duracion_bloque_min', { valueAsNumber: true })}
            >
              {[15, 20, 30, 45, 60, 90].map((m) => (
                <option key={m} value={m}>
                  {m} min
                </option>
              ))}
            </select>
          </Campo>
        </div>

        <Campo etiqueta="Consultorio / ubicación" error={errors.consultorio_ubicacion?.message}>
          <input data-testid="FLD_CONSULTORIO_001" className={claseInput} maxLength={150} {...register('consultorio_ubicacion')} />
        </Campo>

        <Aviso testId="AVISO_ESTIMADO_001">
          Se generarán aproximadamente <strong>{estimado}</strong> franjas. Si alguna se solapa con un horario existente, no se crea ninguna.
        </Aviso>
        <BloqueError error={error} testId="ERR_GENERAR_001" />
      </form>
    </Modal>
  )
}