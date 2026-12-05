import { useEffect, useMemo, useRef, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Clock, Lock } from 'lucide-react'
import { citasApi } from '../api'
import { interpretarError, type ErrorCitas } from '../errors'
import {
  useBloquearSlotTemporal,
  useCuentaRegresiva,
  useDebounced,
  useEspecialidades,
  useEspecialistas,
  useHorarios,
  usePrecondiciones,
  useReservarCita,
} from '../hooks'
import { reservaSchema, type ReservaForm } from '../schemas'
import type { CitaDetalle, Horario, Modalidad, PacienteOpcion } from '../types'
import { ETIQUETA_MODALIDAD, formatoFechaCorta, formatoHora, formatoMmSs, hoyLima, sumarDias } from '../utils'
import PanelSemaforo from './PanelSemaforo'
import SelectorPaciente from './SelectorPaciente'
import { Aviso, BloqueError, Boton, Campo, Modal, claseInput, useCierreSeguro } from './ui'

const TTL_TOTAL_S = 600

interface SlotBloqueado {
  horario: Horario
  expiraEnMs: number
}

interface Props {
  onClose: () => void
  onReservada: (cita: CitaDetalle) => void
}

export default function ModalReservarCita({ onClose, onReservada }: Props) {
  const hoy = hoyLima()
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isDirty },
  } = useForm<ReservaForm>({
    resolver: zodResolver(reservaSchema),
    defaultValues: {
      id_paciente: '',
      id_especialidad: '',
      id_especialista: '',
      modalidad: 'PRESENCIAL',
      direccion_domicilio: '',
      motivo_consulta: '',
    },
  })

  const [paciente, setPaciente] = useState<PacienteOpcion | null>(null)
  const [slotSel, setSlotSel] = useState<SlotBloqueado | null>(null)
  const [expirado, setExpirado] = useState(false)
  const [bloqueando, setBloqueando] = useState<string | null>(null)
  const [errorGlobal, setErrorGlobal] = useState<ErrorCitas | null>(null)

  // Al desmontar (cerrar, Esc, cambio de ruta) se libera el lock salvo que la franja ya no sea nuestra
  // (reserva confirmada: el backend lo libera; o franja perdida por concurrencia).
  const slotRef = useRef<SlotBloqueado | null>(null)
  const noLiberarRef = useRef(false)
  slotRef.current = slotSel
  useEffect(
    () => () => {
      const s = slotRef.current
      if (s && !noLiberarRef.current) {
        void citasApi.liberarSlotTemporal(s.horario.id_horario).catch(() => undefined)
      }
    },
    [],
  )

  const idEspecialidad = watch('id_especialidad')
  const idEspecialista = watch('id_especialista')
  const modalidad = watch('modalidad')
  const direccion = watch('direccion_domicilio')
  const direccionDeb = useDebounced(direccion, 500)

  const especialidades = useEspecialidades()
  const especialistas = useEspecialistas({ especialidad_id: idEspecialidad, activo: true }, !!idEspecialidad)
  const horarios = useHorarios(
    {
      especialista_id: idEspecialista,
      solo_libres: true,
      fecha_desde: hoy,
      fecha_hasta: sumarDias(hoy, 30),
      page_size: 100,
    },
    !!idEspecialista,
  )
  const bloquear = useBloquearSlotTemporal()
  const reservar = useReservarCita()

  // ───────── Cierre seguro: protege el bloqueo de la franja y el borrador ─────────
  const sucio = !!slotSel || !!paciente || isDirty
  const cerrar = useCierreSeguro(sucio, reservar.isPending, onClose)

  // ───────── Contador del lock Redis (TTL 600 s) ─────────
  const restante = useCuentaRegresiva(slotSel ? slotSel.expiraEnMs : null)
  useEffect(() => {
    if (slotSel && restante === 0) {
      setSlotSel(null)
      setExpirado(true)
    }
  }, [restante, slotSel])

  // ───────── Semáforo PKG-01 ─────────
  const payloadSemaforo = useMemo(() => {
    if (!paciente || !slotSel) return null
    if (modalidad === 'DOMICILIO' && !direccionDeb.trim()) return null
    return {
      id_paciente: paciente.id_paciente,
      id_horario: slotSel.horario.id_horario,
      modalidad,
      direccion_domicilio: modalidad === 'DOMICILIO' ? direccionDeb : '',
    }
  }, [paciente, slotSel, modalidad, direccionDeb])
  const semaforo = usePrecondiciones(payloadSemaforo)
  const alertaRoja = semaforo.data?.alerta_roja === true

  useEffect(() => {
    if (alertaRoja && modalidad !== 'PRESENCIAL') setValue('modalidad', 'PRESENCIAL')
  }, [alertaRoja, modalidad, setValue])

  // ───────── Franjas agrupadas por fecha ─────────
  const franjasPorDia = useMemo(() => {
    const lista: Horario[] = [...(horarios.data ?? [])]
    if (slotSel && !lista.some((h) => h.id_horario === slotSel.horario.id_horario)) lista.push(slotSel.horario)
    lista.sort((a, b) => (a.fecha + a.hora_inicio).localeCompare(b.fecha + b.hora_inicio))
    const grupos = new Map<string, Horario[]>()
    for (const h of lista) grupos.set(h.fecha, [...(grupos.get(h.fecha) ?? []), h])
    return [...grupos.entries()]
  }, [horarios.data, slotSel])

  const liberarSlotActual = () => {
    if (slotSel) void citasApi.liberarSlotTemporal(slotSel.horario.id_horario).catch(() => undefined)
    setSlotSel(null)
  }

  const elegirSlot = async (h: Horario) => {
    if (slotSel?.horario.id_horario === h.id_horario || bloqueando) return
    setErrorGlobal(null)
    setExpirado(false)
    setBloqueando(h.id_horario)
    const previo = slotSel
    try {
      const lock = await bloquear.mutateAsync(h.id_horario)
      noLiberarRef.current = false // nueva franja bajo nuestro lock: sí hay que liberarla al cerrar
      setSlotSel({ horario: h, expiraEnMs: Date.now() + lock.ttl_segundos * 1000 })
      if (previo) void citasApi.liberarSlotTemporal(previo.horario.id_horario).catch(() => undefined)
    } catch (e) {
      setErrorGlobal(interpretarError(e))
      void horarios.refetch()
    } finally {
      setBloqueando(null)
    }
  }

  const cambiarEspecialidad = (valor: string) => {
    setValue('id_especialidad', valor, { shouldValidate: true, shouldDirty: true })
    setValue('id_especialista', '')
    liberarSlotActual()
  }

  const cambiarEspecialista = (valor: string) => {
    setValue('id_especialista', valor, { shouldValidate: true, shouldDirty: true })
    liberarSlotActual()
  }

  const onSubmit = handleSubmit(async (v) => {
    if (!slotSel || expirado) {
      setErrorGlobal({
        status: null,
        codigo: 'SIN_SLOT',
        titulo: 'Seleccione una franja: el bloqueo temporal es obligatorio para reservar.',
        detalles: [],
        esConcurrencia: false,
      })
      return
    }
    setErrorGlobal(null)
    try {
      const cita = await reservar.mutateAsync({
        id_paciente: v.id_paciente,
        id_horario: slotSel.horario.id_horario,
        modalidad: v.modalidad,
        direccion_domicilio: v.modalidad === 'DOMICILIO' ? v.direccion_domicilio : '',
        motivo_consulta: v.motivo_consulta,
        id_paquete: null,
        id_pago: null,
      })
      noLiberarRef.current = true // el backend libera el lock al confirmar la transacción
      onReservada(cita)
    } catch (e) {
      const err = interpretarError(e)
      setErrorGlobal(err)
      const perdidaSlot = ['HORARIO_NO_DISPONIBLE', 'HORARIO_OCUPADO', 'HORARIO_LOCK_AJENO', 'HORARIO_PASADO'].includes(
        err.codigo ?? '',
      )
      if (perdidaSlot) {
        noLiberarRef.current = true // la franja ya no es nuestra: nada que liberar
        setSlotSel(null)
        void horarios.refetch()
      }
    }
  })

  const semaforoOk = semaforo.data?.ok === true && !semaforo.isFetching
  const puedeReservar = !!slotSel && !expirado && semaforoOk && !reservar.isPending
  const urgente = restante !== null && restante <= 60

  return (
    <Modal
      titulo="Reservar cita"
      testId="MDL_RESERVAR_CITA_001"
      onClose={cerrar}
      ancho="max-w-4xl"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_RESERVA_002" onClick={cerrar} disabled={reservar.isPending}>
            Cancelar
          </Boton>
          <Boton
            data-testid="BTN_CONFIRMAR_RESERVA_002"
            variante="primario"
            disabled={!puedeReservar}
            cargando={reservar.isPending}
            onClick={onSubmit}
          >
            Reservar cita
          </Boton>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Campo etiqueta="Paciente" error={errors.id_paciente?.message}>
          <SelectorPaciente
            valor={paciente}
            onChange={(p) => {
              setPaciente(p)
              setValue('id_paciente', p?.id_paciente ?? '', { shouldValidate: true })
            }}
          />
        </Campo>

        <PanelSemaforo
          hayPaciente={!!paciente}
          haySlot={!!slotSel}
          cargando={semaforo.isFetching}
          datos={semaforo.data}
          error={semaforo.isError ? interpretarError(semaforo.error) : null}
        />

        <div className="grid gap-3 md:grid-cols-3">
          <Campo etiqueta="Especialidad" error={errors.id_especialidad?.message}>
            <select
              data-testid="SEL_ESPECIALIDAD_002"
              className={claseInput}
              value={idEspecialidad}
              onChange={(e) => cambiarEspecialidad(e.target.value)}
            >
              <option value="">Seleccione…</option>
              {(especialidades.data ?? []).map((e) => (
                <option key={e.id_especialidad} value={e.id_especialidad}>
                  {e.nombre}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Especialista" error={errors.id_especialista?.message}>
            <select
              data-testid="SEL_ESPECIALISTA_002"
              className={claseInput}
              value={idEspecialista}
              disabled={!idEspecialidad}
              onChange={(e) => cambiarEspecialista(e.target.value)}
            >
              <option value="">{idEspecialidad ? 'Seleccione…' : 'Elija una especialidad'}</option>
              {(especialistas.data ?? []).map((e) => (
                <option key={e.id_especialista} value={e.id_especialista}>
                  {e.nombre_completo}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Modalidad" error={errors.modalidad?.message}>
            <select data-testid="SEL_MODALIDAD_002" className={claseInput} {...register('modalidad')}>
              <option value="PRESENCIAL">{ETIQUETA_MODALIDAD.PRESENCIAL}</option>
              <option value="VIRTUAL" disabled={alertaRoja}>
                {ETIQUETA_MODALIDAD.VIRTUAL}
                {alertaRoja ? ' (no disponible: Alerta Roja)' : ''}
              </option>
              <option value="DOMICILIO" disabled={alertaRoja}>
                {ETIQUETA_MODALIDAD.DOMICILIO}
                {alertaRoja ? ' (no disponible: Alerta Roja)' : ''}
              </option>
            </select>
          </Campo>
        </div>

        {(modalidad as Modalidad) === 'DOMICILIO' && (
          <Campo etiqueta="Dirección del domicilio" error={errors.direccion_domicilio?.message}>
            <input
              type="text"
              data-testid="FLD_DIRECCION_DOMICILIO_002"
              className={claseInput}
              placeholder="Calle, número y distrito (debe tener cobertura)"
              {...register('direccion_domicilio')}
            />
          </Campo>
        )}

        {/* ───────── Franjas disponibles + contador del bloqueo ───────── */}
        <div data-testid="GRID_SLOTS_DISPONIBLES_002" className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-slate-700">Franjas disponibles (próximos 30 días)</span>
            {slotSel && restante !== null && (
              <span
                data-testid="TEMPORIZADOR_LOCK_002"
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-semibold ${
                  urgente ? 'border-red-300 bg-red-50 text-red-700' : 'border-teal-300 bg-teal-50 text-teal-800'
                }`}
              >
                <Lock className="h-3.5 w-3.5" />
                Bloqueo expira en {formatoMmSs(restante)}
              </span>
            )}
          </div>
          {slotSel && restante !== null && (
            <div className="h-1.5 w-full overflow-hidden rounded bg-slate-200">
              <div
                className={`h-full transition-all ${urgente ? 'bg-red-500' : 'bg-teal-500'}`}
                style={{ width: `${Math.min(100, (restante / TTL_TOTAL_S) * 100)}%` }}
              />
            </div>
          )}
          {expirado && (
            <Aviso tipo="alerta" testId="AVISO_LOCK_EXPIRADO_002">
              El bloqueo temporal expiró. Seleccione la franja otra vez para continuar.
            </Aviso>
          )}
          {!idEspecialista && <p className="text-sm text-slate-500">Elija especialidad y especialista para ver franjas.</p>}
          {idEspecialista && horarios.isLoading && <p className="text-sm text-slate-500">Cargando franjas…</p>}
          {idEspecialista && horarios.isError && (
            <BloqueError error={interpretarError(horarios.error)} testId="ERR_SLOTS_002" />
          )}
          {idEspecialista && !horarios.isLoading && franjasPorDia.length === 0 && !horarios.isError && (
            <p className="text-sm text-slate-500" data-testid="SIN_SLOTS_002">
              No hay franjas libres para este especialista en los próximos 30 días.
            </p>
          )}
          <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
            {franjasPorDia.map(([fecha, lista]) => (
              <div key={fecha}>
                <p className="mb-1 text-xs font-semibold capitalize text-slate-600">{formatoFechaCorta(fecha)}</p>
                <div className="flex flex-wrap gap-1.5">
                  {lista.map((h) => {
                    const elegido = slotSel?.horario.id_horario === h.id_horario
                    return (
                      <button
                        key={h.id_horario}
                        type="button"
                        data-testid={`SLOT_${h.id_horario}`}
                        aria-pressed={elegido}
                        disabled={bloqueando !== null}
                        onClick={() => void elegirSlot(h)}
                        className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                          elegido
                            ? 'border-teal-600 bg-teal-600 text-white'
                            : 'border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100'
                        } disabled:opacity-60`}
                      >
                        <Clock className="h-3 w-3" />
                        {formatoHora(h.hora_inicio)}–{formatoHora(h.hora_fin)}
                        {bloqueando === h.id_horario && '…'}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <Campo etiqueta="Paquete de sesiones">
            <select data-testid="SEL_PAQUETE_SESIONES_002" className={claseInput} disabled value="">
              <option value="">Respaldo financiero: se valida al reservar (módulo de pagos pendiente)</option>
            </select>
          </Campo>
          <Campo etiqueta="Motivo de consulta" error={errors.motivo_consulta?.message}>
            <textarea
              rows={3}
              data-testid="TXA_MOTIVO_CONSULTA_002"
              className={claseInput}
              placeholder="Describa brevemente el motivo"
              {...register('motivo_consulta')}
            />
          </Campo>
        </div>

        <BloqueError error={errorGlobal} testId="ERR_RESERVA_002" />
      </form>
    </Modal>
  )
}