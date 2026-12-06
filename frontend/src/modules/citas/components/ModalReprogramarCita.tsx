import { useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, Clock } from 'lucide-react'
import { interpretarError, type ErrorCitas } from '../errors'
import { useAhora, useEspecialistas, useHorarios, useReprogramarCita } from '../hooks'
import { evaluarVentana } from '../permisos'
import { reprogramarSchema } from '../schemas'
import type { CitaDetalle, CitaLista, Horario } from '../types'
import { formatoFechaCorta, formatoHora, hoyLima, sumarDias } from '../utils'
import { BloqueError, Boton, Campo, Cargando, Modal, claseInput, useCierreSeguro } from './ui'

interface Props {
  cita: CitaLista
  rol: string
  onClose: () => void
  onReprogramada: (nueva: CitaDetalle) => void
}

/** MDL_REPROGRAMAR_CITA_001: valida en vivo la ventana ≥ 24 h o la excepción < 08:00 a. m. */
export default function ModalReprogramarCita({ cita, rol, onClose, onReprogramada }: Props) {
  const hoy = hoyLima()
  const ahora = useAhora(30_000)
  const ventana = useMemo(
    () => evaluarVentana(cita.fecha, cita.hora_inicio, rol, ahora),
    [cita.fecha, cita.hora_inicio, rol, ahora],
  )

  const todos = useEspecialistas({ activo: true })
  const actual = todos.data?.find((e) => e.id_especialista === cita.id_especialista)
  const mismaEspecialidad = useMemo(
    () => (todos.data ?? []).filter((e) => actual && e.id_especialidad === actual.id_especialidad),
    [todos.data, actual],
  )

  const [idEspecialista, setIdEspecialista] = useState(cita.id_especialista)
  const [idHorario, setIdHorario] = useState('')
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState<{ horario?: string; motivo?: string }>({})
  const [error, setError] = useState<ErrorCitas | null>(null)

  const horarios = useHorarios({
    especialista_id: idEspecialista,
    solo_libres: true,
    fecha_desde: hoy,
    fecha_hasta: sumarDias(hoy, 45),
    page_size: 100,
  })
  const reprogramar = useReprogramarCita()

  const sucio = idHorario !== '' || motivo.trim() !== '' || idEspecialista !== cita.id_especialista
  const cerrar = useCierreSeguro(sucio, reprogramar.isPending, onClose)

  const franjas = useMemo(() => {
    const grupos = new Map<string, Horario[]>()
    for (const h of horarios.data ?? []) {
      if (h.id_horario === cita.id_horario) continue
      grupos.set(h.fecha, [...(grupos.get(h.fecha) ?? []), h])
    }
    return [...grupos.entries()].sort(([a], [b]) => a.localeCompare(b))
  }, [horarios.data, cita.id_horario])

  const bloqueada = ventana.estado === 'BLOQUEADA'

  const confirmar = async () => {
    const r = reprogramarSchema(ventana.minMotivo).safeParse({ id_nuevo_horario: idHorario, motivo_cambio: motivo })
    if (!r.success) {
      const campos: { horario?: string; motivo?: string } = {}
      for (const i of r.error.issues) {
        if (i.path[0] === 'id_nuevo_horario') campos.horario = i.message
        if (i.path[0] === 'motivo_cambio') campos.motivo = i.message
      }
      setErrores(campos)
      return
    }
    setErrores({})
    setError(null)
    try {
      const nueva = await reprogramar.mutateAsync({ id: cita.id_cita, payload: r.data })
      onReprogramada(nueva)
    } catch (e) {
      const err = interpretarError(e)
      setError(err)
      if (err.esConcurrencia) {
        setIdHorario('')
        void horarios.refetch()
      }
    }
  }

  return (
    <Modal
      titulo={`Reprogramar cita ${cita.codigo_cita}`}
      testId="MDL_REPROGRAMAR_CITA_001"
      onClose={cerrar}
      ancho="max-w-3xl"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_REPROGRAMAR_001" onClick={onClose} disabled={reprogramar.isPending}>
            Volver
          </Boton>
          <Boton
            data-testid="BTN_CONFIRMAR_REPROGRAMAR_001"
            variante="primario"
            disabled={bloqueada}
            cargando={reprogramar.isPending}
            onClick={confirmar}
          >
            Reprogramar
          </Boton>
        </>
      }
    >
      <p className="text-sm text-slate-700">
        {cita.paciente_nombre} · actualmente {cita.fecha} {formatoHora(cita.hora_inicio)} con {cita.especialista_nombre}.
      </p>

      <div
        data-testid="VENTANA_24H_001"
        data-estado={ventana.estado}
        className={`flex items-start gap-2 rounded-md border px-3 py-2 text-sm ${
          ventana.estado === 'NORMAL'
            ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
            : ventana.estado === 'EXCEPCION'
              ? 'border-amber-300 bg-amber-50 text-amber-900'
              : 'border-rose-300 bg-rose-50 text-rose-800'
        }`}
      >
        {ventana.estado === 'NORMAL' ? (
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
        ) : (
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
        )}
        {ventana.mensaje}
      </div>

      <Campo etiqueta="Especialista destino (misma especialidad)">
        <select
          data-testid="SEL_ESPECIALISTA_REPROG_001"
          className={claseInput}
          value={idEspecialista}
          disabled={bloqueada || todos.isLoading}
          onChange={(e) => {
            setIdEspecialista(e.target.value)
            setIdHorario('')
          }}
        >
          {mismaEspecialidad.length === 0 && <option value={cita.id_especialista}>{cita.especialista_nombre}</option>}
          {mismaEspecialidad.map((e) => (
            <option key={e.id_especialista} value={e.id_especialista}>
              {e.nombre_completo}
            </option>
          ))}
        </select>
      </Campo>

      <div data-testid="GRID_SLOTS_REPROG_001" className="space-y-2">
        <span className="text-sm font-medium text-slate-700">Nueva franja (próximos 45 días)</span>
        {horarios.isLoading && <Cargando texto="Cargando franjas…" />}
        {horarios.isError && <BloqueError error={interpretarError(horarios.error)} testId="ERR_SLOTS_REPROG_001" />}
        {!horarios.isLoading && franjas.length === 0 && !horarios.isError && (
          <p className="text-sm text-slate-500">No hay franjas libres para este especialista.</p>
        )}
        <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
          {franjas.map(([fecha, lista]) => (
            <div key={fecha}>
              <p className="mb-1 text-xs font-semibold capitalize text-slate-600">{formatoFechaCorta(fecha)}</p>
              <div className="flex flex-wrap gap-1.5">
                {lista.map((h) => {
                  const elegido = idHorario === h.id_horario
                  return (
                    <button
                      key={h.id_horario}
                      type="button"
                      data-testid={`SLOT_REPROG_${h.id_horario}`}
                      aria-pressed={elegido}
                      disabled={bloqueada}
                      onClick={() => setIdHorario(h.id_horario)}
                      className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium ${
                        elegido
                          ? 'border-sky-600 bg-sky-600 text-white'
                          : 'border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100'
                      } disabled:opacity-50`}
                    >
                      <Clock className="h-3 w-3" />
                      {formatoHora(h.hora_inicio)}–{formatoHora(h.hora_fin)}
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
        {errores.horario && (
          <p role="alert" className="text-xs text-rose-600">
            {errores.horario}
          </p>
        )}
      </div>

      <Campo
        etiqueta={`Motivo del cambio (mínimo ${ventana.minMotivo} caracteres)`}
        error={errores.motivo}
      >
        <textarea
          rows={3}
          data-testid="FLD_MOTIVO_CAMBIO_002"
          className={claseInput}
          value={motivo}
          disabled={bloqueada}
          onChange={(e) => setMotivo(e.target.value)}
        />
      </Campo>

      <BloqueError error={error} testId="ERR_REPROGRAMAR_001" />
    </Modal>
  )
}