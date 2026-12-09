import { ExternalLink, ShieldAlert } from 'lucide-react'
import { interpretarError } from '../errors'
import { useCitaDetalle } from '../hooks'
import { formatoFechaHora, formatoFechaLarga, formatoHora } from '../utils'
import type { CitaLista, EstadoCita } from '../types'
import { ETIQUETA_ESTADO, ETIQUETA_MODALIDAD } from '../utils'
import AccionesCita, { type AccionCita } from './AccionesCita'
import BotonAbrirSala from '../../telemedicina/components/BotonAbrirSala'
import { BloqueError, Boton, Cargando, InsigniaEstado, Modal } from './ui'

interface Props {
  cita: CitaLista
  rol: string
  onAccion: (accion: AccionCita) => void
  onClose: () => void
}

export default function ModalDetalleCita({ cita, rol, onAccion, onClose }: Props) {
  const { data, isLoading, isError, error } = useCitaDetalle(cita.id_cita)
  const d = data

  return (
    <Modal
      titulo={`Cita ${cita.codigo_cita}`}
      testId="MDL_DETALLE_CITA_001"
      onClose={onClose}
      ancho="max-w-3xl"
      pie={
        <Boton data-testid="BTN_CERRAR_DETALLE_001" onClick={onClose}>
          Cerrar
        </Boton>
      }
    >
      {isLoading && <Cargando />}
      {isError && <BloqueError error={interpretarError(error)} testId="ERR_DETALLE_001" />}
      {d && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <InsigniaEstado estado={d.estado_cita} testId="ESTADO_DETALLE_001" />
            {d.alerta_roja_activa && (
              <span
                data-testid="ALERTA_ROJA_DETALLE_001"
                className="inline-flex items-center gap-1 rounded-full border border-rose-400 bg-rose-50 px-2 py-0.5 text-xs font-semibold text-rose-700"
              >
                <ShieldAlert className="h-3.5 w-3.5" /> Alerta Roja
              </span>
            )}
          </div>

          <dl className="grid gap-x-6 gap-y-2 text-sm md:grid-cols-2">
            <Dato t="Paciente" v={d.paciente_nombre} />
            <Dato t="Especialista" v={`${d.especialista_nombre} · ${d.especialidad}`} />
            <Dato t="Fecha" v={<span className="capitalize">{formatoFechaLarga(d.fecha)}</span>} />
            <Dato t="Horario" v={`${formatoHora(d.hora_inicio)} – ${formatoHora(d.hora_fin)}`} />
            <Dato t="Modalidad" v={ETIQUETA_MODALIDAD[d.modalidad]} />
            <Dato t="Consultorio" v={d.consultorio_ubicacion || '—'} />
            {d.direccion_domicilio && <Dato t="Dirección" v={d.direccion_domicilio} />}
            <Dato t="Motivo de consulta" v={d.motivo_consulta} />
            {d.id_cita_origen && <Dato t="Reprogramada desde" v={<span className="font-mono text-xs">{d.id_cita_origen}</span>} />}
          </dl>

          {d.modalidad === 'VIRTUAL' && (
            <div data-testid="ENLACE_MEET_001" className="rounded-md border border-sky-200 bg-sky-50 px-3 py-2 text-sm">
              {d.enlace && !d.enlace.pendiente_aprovisionamiento ? (
                <>
                  <a
                    href={d.enlace.url_enlace_meet}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-medium text-sky-700 underline"
                  >
                    Unirse a la videollamada <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                  <p className="mt-1 text-xs text-slate-600">
                    Sala {d.enlace.codigo_sala} · PIN {d.enlace.pin_acceso}
                  </p>
                </>
              ) : (
                <p className="text-slate-600">El enlace de videollamada se está generando. Se enviará por notificación.</p>
              )}
            </div>
          )}

          <section data-testid="HISTORIAL_CAMBIOS_001">
            <h3 className="mb-2 text-sm font-semibold text-slate-800">Historial de cambios</h3>
            <ol className="space-y-2 border-l-2 border-slate-200 pl-4">
              {d.historial.map((h) => (
                <li key={h.id_historial_cita} data-testid={`HISTORIAL_${h.id_historial_cita}`} className="text-sm">
                  <p className="font-medium text-slate-800">
                    {h.estado_anterior ? `${ETIQUETA_ESTADO[h.estado_anterior as EstadoCita] ?? h.estado_anterior} → ` : 'Creada → '}
                    {ETIQUETA_ESTADO[h.estado_nuevo as EstadoCita] ?? h.estado_nuevo}
                  </p>
                  <p className="text-xs text-slate-500">
                    {formatoFechaHora(h.fecha_cambio)} · {h.usuario ?? 'sistema'}
                  </p>
                  {h.motivo_cambio && <p className="text-xs text-slate-600">{h.motivo_cambio}</p>}
                </li>
              ))}
            </ol>
          </section>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3">
            <AccionesCita cita={d} rol={rol} onAccion={onAccion} ocultarDetalle />
            <BotonAbrirSala citaId={d.id_cita} modalidad={d.modalidad} estado={d.estado_cita} />
          </div>
        </>
      )}
    </Modal>
  )
}

function Dato({ t, v }: { t: string; v: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-500">{t}</dt>
      <dd className="text-slate-900">{v}</dd>
    </div>
  )
}