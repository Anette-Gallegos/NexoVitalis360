import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2, ShieldAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { erroresDeCampo, mensajeDeError } from '@/api/errors'
import { useActualizarPretriaje, useRegistrarPretriaje } from '../hooks'
import { usePermisos } from '../permisos'
import { pretriajeSchema, type PretriajeForm } from '../schemas'
import type { Paciente, Pretriaje, PretriajePayload } from '../types'
import {
  CATALOGO_CONDICIONES,
  aNumero,
  calcularImc,
  esRojoManual,
  etiquetaCondicion,
  motivosAlertaRoja,
} from '../utils'
import { AlertaFormulario, BadgeClasificacion, Campo, Modal, btnPrimario, btnSecundario, inputCls, useCierreSeguro } from './ui'

interface Props {
  paciente: Paciente
  /** Si se indica, se edita ese pre-triaje; si no, se registra uno nuevo. */
  pretriaje?: Pretriaje
  onClose: () => void
}

const CAMPOS = [
  'temperatura_c',
  'presion_arterial',
  'frecuencia_cardiaca',
  'saturacion_o2',
  'peso_kg',
  'talla_cm',
  'antecedentes',
  'observaciones',
] as const

function valoresIniciales(p?: Pretriaje): PretriajeForm {
  return {
    temperatura_c: p?.temperatura_c ?? '',
    presion_arterial: p?.presion_arterial ?? '',
    frecuencia_cardiaca: p?.frecuencia_cardiaca?.toString() ?? '',
    saturacion_o2: p?.saturacion_o2?.toString() ?? '',
    peso_kg: p?.peso_kg ?? '',
    talla_cm: p?.talla_cm ?? '',
    // El nivel manual solo se precarga si el ROJO actual fue elevado a criterio clínico.
    nivel_riesgo: p && esRojoManual(p) ? 'ROJO' : '',
    condiciones_riesgo: p?.condiciones_riesgo ?? [],
    antecedentes: p?.antecedentes ?? '',
    observaciones: p?.observaciones ?? '',
  }
}

const decimal = (v: string): string | null => (v.trim() === '' ? null : v.trim().replace(',', '.'))
const entero = (v: string): number | null => {
  const n = aNumero(v)
  return n === null ? null : Math.round(n)
}

// ───────── Borrador en SessionStorage (solo al registrar un pre-triaje nuevo) ─────────
const claveBorrador = (pacienteId: string) => `filiacion:pretriaje:borrador:${pacienteId}`

function leerBorrador(clave: string): PretriajeForm | null {
  try {
    const crudo = sessionStorage.getItem(clave)
    if (!crudo) return null
    const parsed = pretriajeSchema.safeParse(JSON.parse(crudo))
    return parsed.success ? parsed.data : null
  } catch {
    return null
  }
}

export default function ModalPretriaje({ paciente, pretriaje, onClose }: Props) {
  const permisos = usePermisos()
  const editando = !!pretriaje
  // Alerta roja activa + rol no autorizado: no puede tocar condiciones críticas ni signos que la determinan.
  const bloqueado = !!pretriaje?.alerta_roja && !permisos.editarAlertaRoja
  const clave = claveBorrador(paciente.id_paciente)

  const registrar = useRegistrarPretriaje(paciente.id_paciente)
  const actualizar = useActualizarPretriaje(paciente.id_paciente)
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null)

  const borrador = useMemo(() => (editando ? null : leerBorrador(clave)), [editando, clave])
  const [borradorRecuperado, setBorradorRecuperado] = useState(!!borrador)

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    setError,
    reset,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<PretriajeForm>({
    resolver: zodResolver(pretriajeSchema),
    defaultValues: borrador ?? valoresIniciales(pretriaje),
    mode: 'onTouched',
  })

  const descartarBorrador = () => {
    try {
      sessionStorage.removeItem(clave)
    } catch {
      /* sessionStorage no disponible */
    }
  }

  // Autoguardado del borrador (solo registro nuevo).
  useEffect(() => {
    if (editando) return
    const suscripcion = watch((valores) => {
      try {
        sessionStorage.setItem(clave, JSON.stringify(valores))
      } catch {
        /* cuota excedida: se ignora */
      }
    })
    return () => suscripcion.unsubscribe()
  }, [editando, clave, watch])

  const cerrar = useCierreSeguro(isDirty || borradorRecuperado, isSubmitting, onClose, descartarBorrador)

  const v = watch()
  const condiciones = v.condiciones_riesgo ?? []
  const imc = calcularImc(v.peso_kg ?? '', v.talla_cm ?? '')
  const motivos = motivosAlertaRoja({
    temperatura: v.temperatura_c ?? '',
    saturacion: v.saturacion_o2 ?? '',
    condiciones,
    riesgoManual: v.nivel_riesgo,
  })

  // Condiciones ya guardadas que no estén en el catálogo se conservan como casillas adicionales.
  const extras = condiciones.filter((c) => !CATALOGO_CONDICIONES.some((k) => k.clave === c))

  const alternarCondicion = (clave: string, marcada: boolean) => {
    const siguiente = marcada ? [...condiciones, clave] : condiciones.filter((c) => c !== clave)
    setValue('condiciones_riesgo', siguiente, { shouldDirty: true })
  }

  const enviar = handleSubmit(async (valores) => {
    setErrorGeneral(null)
    const payload: PretriajePayload = {
      peso_kg: decimal(valores.peso_kg),
      talla_cm: decimal(valores.talla_cm),
      presion_arterial: valores.presion_arterial.trim(),
      frecuencia_cardiaca: entero(valores.frecuencia_cardiaca),
      antecedentes: valores.antecedentes.trim(),
      observaciones: valores.observaciones.trim(),
    }
    if (!bloqueado) {
      payload.temperatura_c = decimal(valores.temperatura_c)
      payload.saturacion_o2 = entero(valores.saturacion_o2)
      payload.condiciones_riesgo = valores.condiciones_riesgo
      if (valores.nivel_riesgo) payload.nivel_riesgo = valores.nivel_riesgo
    }
    try {
      if (pretriaje) await actualizar.mutateAsync({ id: pretriaje.id_pretriaje, payload })
      else await registrar.mutateAsync(payload)
      descartarBorrador()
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

  const descartarYLimpiar = () => {
    descartarBorrador()
    setBorradorRecuperado(false)
    reset(valoresIniciales(undefined))
  }

  return (
    <Modal
      testid="MDL_TRIAJE_001"
      titulo={editando ? 'Editar pre-triaje clínico' : 'Registrar pre-triaje clínico'}
      onClose={cerrar}
      ancho="max-w-3xl"
    >
      <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
        <AlertaFormulario mensaje={errorGeneral} testid="MDL_TRIAJE_001_ERROR" />

        {borradorRecuperado && (
          <div
            data-testid="MSG-TRIAJE_BORRADOR_001"
            className="flex items-center justify-between gap-2 rounded-md bg-sky-50 px-3 py-2 text-sm text-sky-800"
          >
            <span>Se recuperó un borrador sin enviar de esta sesión.</span>
            <button type="button" onClick={descartarYLimpiar} className="text-xs font-medium underline" data-testid="BTN-DESCARTAR_BORRADOR_001">
              Descartar borrador
            </button>
          </div>
        )}

        {bloqueado && (
          <div
            data-testid="MSG-ALERTA_BLOQUEADA_001"
            className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800"
          >
            Alerta roja activa: solo un Especialista tratante o un Administrador puede editar o desmarcar las
            condiciones críticas y los signos que la determinan. Puede completar los demás campos.
          </div>
        )}

        {!editando && paciente.alerta_roja && (
          <div className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            El paciente tiene una alerta roja vigente. Si su rol no puede desactivarla, el sistema conservará las
            condiciones críticas ya registradas.
          </div>
        )}

        {editando && (
          <p className="flex items-center gap-2 text-sm text-slate-600">
            Clasificación actual: <BadgeClasificacion valor={pretriaje.clasificacion_urgencia} />
          </p>
        )}

        <div className="grid gap-4 sm:grid-cols-3">
          <Campo etiqueta="Temperatura (°C)" htmlFor="FLD_TEMP_001" error={errors.temperatura_c?.message} ayuda="Crítica ≥ 38.5">
            <input id="FLD_TEMP_001" data-testid="FLD_TEMP_001" inputMode="decimal" className={inputCls} readOnly={bloqueado} {...register('temperatura_c')} />
          </Campo>
          <Campo etiqueta="Presión arterial (SYS/DIA)" htmlFor="FLD_BP_001" error={errors.presion_arterial?.message}>
            <input id="FLD_BP_001" data-testid="FLD_BP_001" placeholder="110/70" className={inputCls} {...register('presion_arterial')} />
          </Campo>
          <Campo etiqueta="Frecuencia cardíaca (lpm)" htmlFor="FLD_HEART_RATE_001" error={errors.frecuencia_cardiaca?.message}>
            <input id="FLD_HEART_RATE_001" data-testid="FLD_HEART_RATE_001" inputMode="numeric" className={inputCls} {...register('frecuencia_cardiaca')} />
          </Campo>
          <Campo etiqueta="Saturación O₂ (%)" htmlFor="FLD_SAT_O2_001" error={errors.saturacion_o2?.message} ayuda="Crítica < 92">
            <input id="FLD_SAT_O2_001" data-testid="FLD_SAT_O2_001" inputMode="numeric" className={inputCls} readOnly={bloqueado} {...register('saturacion_o2')} />
          </Campo>
          <Campo etiqueta="Peso (kg)" htmlFor="FLD_PESO_001" error={errors.peso_kg?.message}>
            <input id="FLD_PESO_001" data-testid="FLD_PESO_001" inputMode="decimal" className={inputCls} {...register('peso_kg')} />
          </Campo>
          <Campo etiqueta="Talla (cm)" htmlFor="FLD_TALLA_001" error={errors.talla_cm?.message}>
            <input id="FLD_TALLA_001" data-testid="FLD_TALLA_001" inputMode="decimal" className={inputCls} {...register('talla_cm')} />
          </Campo>
          <Campo etiqueta="IMC (calculado)" htmlFor="FLD_IMC_001">
            <input id="FLD_IMC_001" data-testid="FLD_IMC_001" className={inputCls} value={imc} readOnly tabIndex={-1} />
          </Campo>
          <Campo
            etiqueta="Nivel de riesgo (criterio clínico)"
            htmlFor="FLD_RISK_LEVEL_001"
            className="sm:col-span-2"
            ayuda="El sistema calcula la clasificación; este criterio solo puede elevarla."
          >
            <select id="FLD_RISK_LEVEL_001" data-testid="FLD_RISK_LEVEL_001" className={inputCls} disabled={bloqueado} {...register('nivel_riesgo')}>
              <option value="">Automático (según umbrales)</option>
              <option value="VERDE">Verde — Bajo</option>
              <option value="AMARILLO">Amarillo — Moderado</option>
              <option value="ROJO">Rojo — Crítico</option>
            </select>
          </Campo>
        </div>

        <fieldset className="rounded-md border border-slate-200 p-3" data-testid="CHK_RIESGO_GRUPO_001" disabled={bloqueado}>
          <legend className="px-1 text-sm font-medium text-slate-700">Condiciones de riesgo</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {CATALOGO_CONDICIONES.map((c) => (
              <label key={c.clave} className={`flex items-center gap-2 text-sm ${c.critica ? 'font-medium text-red-700' : ''}`}>
                <input
                  type="checkbox"
                  data-testid={`CHK_RIESGO_${c.clave.toUpperCase()}_001`}
                  className="h-4 w-4 accent-red-600"
                  checked={condiciones.includes(c.clave)}
                  onChange={(e) => alternarCondicion(c.clave, e.target.checked)}
                />
                {c.etiqueta}
                {c.critica && <span className="rounded bg-red-100 px-1 text-[10px] uppercase text-red-700">crítica</span>}
              </label>
            ))}
            {extras.map((clave) => (
              <label key={clave} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  data-testid={`CHK_RIESGO_${clave.toUpperCase()}_001`}
                  className="h-4 w-4 accent-teal-600"
                  checked
                  onChange={(e) => alternarCondicion(clave, e.target.checked)}
                />
                {etiquetaCondicion(clave)}
              </label>
            ))}
          </div>
        </fieldset>

        {motivos.length > 0 && (
          <div
            role="status"
            data-testid="MSG-ALERTA_PREVIA_001"
            className="flex items-start gap-2 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800"
          >
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Al guardar se activará la ALERTA ROJA</p>
              <p>{motivos.join(' · ')}</p>
              <p className="mt-1 text-xs">Se bloqueará la atención virtual y se notificará al especialista.</p>
            </div>
          </div>
        )}

        <Campo etiqueta="Antecedentes" htmlFor="TXA_ANTECEDENTES_001" error={errors.antecedentes?.message}>
          <textarea id="TXA_ANTECEDENTES_001" data-testid="TXA_ANTECEDENTES_001" rows={2} className={inputCls} {...register('antecedentes')} />
        </Campo>
        <Campo etiqueta="Observaciones" htmlFor="FLD_OBS_001" error={errors.observaciones?.message}>
          <textarea id="FLD_OBS_001" data-testid="FLD_OBS_001" rows={3} className={inputCls} {...register('observaciones')} />
        </Campo>

        <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
          <button type="button" className={btnSecundario} onClick={cerrar} disabled={isSubmitting} data-testid="BTN-CANCELAR_TRIAJE_001">
            Cancelar
          </button>
          <button type="submit" className={btnPrimario} disabled={isSubmitting} data-testid="BTN-GUARDAR_TRIAJE_001">
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {editando ? 'Guardar cambios' : 'Registrar pre-triaje'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
