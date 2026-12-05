import { useEffect, useMemo, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, Home, Plus, ShieldAlert, Video, Building2 } from 'lucide-react'
import { interpretarError } from '../errors'
import AccionesCita, { type AccionCita } from '../components/AccionesCita'
import ModalCambioEstado from '../components/ModalCambioEstado'
import ModalDetalleCita from '../components/ModalDetalleCita'
import ModalReprogramarCita from '../components/ModalReprogramarCita'
import ModalReservarCita from '../components/ModalReservarCita'
import { Aviso, BloqueError, Boton, Cargando, InsigniaEstado, claseInput } from '../components/ui'
import { useCitasPagina, useCitasRango, useEspecialidades, useEspecialistas } from '../hooks'
import { permisosDe } from '../permisos'
import { ESTADOS_CITA, MODALIDADES, type CitaLista, type EstadoCita, type Modalidad } from '../types'
import {
  CLASE_ESTADO,
  ETIQUETA_ESTADO,
  ETIQUETA_MODALIDAD,
  formatoFechaCorta,
  formatoFechaLarga,
  formatoHora,
  hoyLima,
  lunesDe,
  sumarDias,
} from '../utils'

type Vista = 'DIA' | 'SEMANA' | 'LISTA'
type ModalAgenda =
  | null
  | { tipo: 'reservar' }
  | { tipo: 'detalle'; cita: CitaLista }
  | { tipo: 'estado'; cita: CitaLista; estado: EstadoCita }
  | { tipo: 'reprogramar'; cita: CitaLista }

const ICONO_MODALIDAD: Record<Modalidad, typeof Home> = { PRESENCIAL: Building2, VIRTUAL: Video, DOMICILIO: Home }

const porFechaHora = (a: CitaLista, b: CitaLista) =>
  (a.fecha + a.hora_inicio).localeCompare(b.fecha + b.hora_inicio)

function ChipModalidad({ modalidad }: { modalidad: Modalidad }) {
  const Icono = ICONO_MODALIDAD[modalidad]
  return (
    <span className="inline-flex items-center gap-1 text-xs text-slate-600" title={ETIQUETA_MODALIDAD[modalidad]}>
      <Icono className="h-3.5 w-3.5" />
      {ETIQUETA_MODALIDAD[modalidad]}
    </span>
  )
}

function IndicadorAlertaRoja({ cita }: { cita: CitaLista }) {
  if (!cita.alerta_roja_activa) return null
  return (
    <span
      data-testid={`ICON_ALERTA_ROJA_${cita.id_cita}`}
      title="Alerta Roja"
      className="inline-flex items-center text-rose-600"
    >
      <ShieldAlert className="h-4 w-4" />
    </span>
  )
}

export default function AgendaPage({ rol }: { rol: string }) {
  const permisos = permisosDe(rol)
  const [vista, setVista] = useState<Vista>('SEMANA')
  const [ancla, setAncla] = useState(hoyLima())
  const [pagina, setPagina] = useState(1)
  const [filtros, setFiltros] = useState({ especialidad: '', especialista: '', modalidad: '', estado: '' })
  const [modal, setModal] = useState<ModalAgenda>(null)
  const [aviso, setAviso] = useState<string | null>(null)

  useEffect(() => {
    if (!aviso) return undefined
    const t = setTimeout(() => setAviso(null), 7000)
    return () => clearTimeout(t)
  }, [aviso])

  const especialidades = useEspecialidades()
  const especialistas = useEspecialistas({ especialidad_id: filtros.especialidad || undefined, activo: true })

  const desde = vista === 'SEMANA' ? lunesDe(ancla) : ancla
  const hasta = vista === 'SEMANA' ? sumarDias(desde, 6) : ancla
  const base = {
    especialidad_id: filtros.especialidad || undefined,
    especialista_id: filtros.especialista || undefined,
    modalidad: filtros.modalidad || undefined,
    estado: filtros.estado || undefined,
  }
  const rango = useCitasRango({ ...base, fecha_desde: desde, fecha_hasta: hasta }, vista !== 'LISTA')
  const lista = useCitasPagina({ ...base, page: pagina }, vista === 'LISTA')

  const citasRango = useMemo(() => [...(rango.data ?? [])].sort(porFechaHora), [rango.data])
  const dias = useMemo(() => Array.from({ length: 7 }, (_, i) => sumarDias(desde, i)), [desde])
  const totalPaginas = Math.max(1, Math.ceil((lista.data?.count ?? 0) / 25))

  const cambiarFiltro = (campo: keyof typeof filtros, valor: string) => {
    setFiltros((f) => ({ ...f, [campo]: valor, ...(campo === 'especialidad' ? { especialista: '' } : {}) }))
    setPagina(1)
  }
  const mover = (dir: -1 | 1) => setAncla((a) => sumarDias(a, dir * (vista === 'SEMANA' ? 7 : 1)))

  const alAccion = (cita: CitaLista, accion: AccionCita) => {
    if (accion === 'DETALLE') setModal({ tipo: 'detalle', cita })
    else if (accion === 'REPROGRAMAR') setModal({ tipo: 'reprogramar', cita })
    else setModal({ tipo: 'estado', cita, estado: accion })
  }

  const hecho = (mensaje: string) => {
    setModal(null)
    setAviso(mensaje)
  }

  const cargando = vista === 'LISTA' ? lista.isLoading : rango.isLoading
  const errorConsulta = vista === 'LISTA' ? lista.error : rango.error
  const hayError = vista === 'LISTA' ? lista.isError : rango.isError

  return (
    <section data-testid="GUI-0002" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2" role="group" aria-label="Vista de la agenda">
          {(['DIA', 'SEMANA', 'LISTA'] as const).map((v) => (
            <Boton
              key={v}
              data-testid={`BTN_VISTA_${v}_002`}
              variante={vista === v ? 'primario' : 'secundario'}
              aria-pressed={vista === v}
              onClick={() => {
                setVista(v)
                setPagina(1)
              }}
            >
              {v === 'DIA' ? 'Día' : v === 'SEMANA' ? 'Semana' : 'Lista'}
            </Boton>
          ))}
        </div>

        {vista !== 'LISTA' && (
          <div className="flex items-center gap-2">
            <Boton data-testid="BTN_PERIODO_ANTERIOR_002" aria-label="Anterior" onClick={() => mover(-1)}>
              <ChevronLeft className="h-4 w-4" />
            </Boton>
            <Boton data-testid="BTN_HOY_002" onClick={() => setAncla(hoyLima())}>
              <CalendarDays className="h-4 w-4" /> Hoy
            </Boton>
            <Boton data-testid="BTN_PERIODO_SIGUIENTE_002" aria-label="Siguiente" onClick={() => mover(1)}>
              <ChevronRight className="h-4 w-4" />
            </Boton>
            <span data-testid="ETIQUETA_PERIODO_002" className="text-sm font-medium capitalize text-slate-700">
              {vista === 'DIA' ? formatoFechaLarga(ancla) : `${formatoFechaCorta(desde)} – ${formatoFechaCorta(hasta)}`}
            </span>
          </div>
        )}

        {permisos.puedeAgendar && (
          <Boton data-testid="BTN_NUEVA_CITA_002" variante="primario" onClick={() => setModal({ tipo: 'reservar' })}>
            <Plus className="h-4 w-4" /> Nueva cita
          </Boton>
        )}
      </div>

      <div className="grid gap-2 md:grid-cols-4" data-testid="FILTROS_AGENDA_002">
        <select
          aria-label="Filtrar por especialidad"
          data-testid="SEL_FILTRO_ESPECIALIDAD_002"
          className={claseInput}
          value={filtros.especialidad}
          onChange={(e) => cambiarFiltro('especialidad', e.target.value)}
        >
          <option value="">Todas las especialidades</option>
          {(especialidades.data ?? []).map((e) => (
            <option key={e.id_especialidad} value={e.id_especialidad}>
              {e.nombre}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por especialista"
          data-testid="SEL_FILTRO_ESPECIALISTA_002"
          className={claseInput}
          value={filtros.especialista}
          onChange={(e) => cambiarFiltro('especialista', e.target.value)}
        >
          <option value="">Todos los especialistas</option>
          {(especialistas.data ?? []).map((e) => (
            <option key={e.id_especialista} value={e.id_especialista}>
              {e.nombre_completo}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por modalidad"
          data-testid="SEL_FILTRO_MODALIDAD_002"
          className={claseInput}
          value={filtros.modalidad}
          onChange={(e) => cambiarFiltro('modalidad', e.target.value)}
        >
          <option value="">Todas las modalidades</option>
          {MODALIDADES.map((m) => (
            <option key={m} value={m}>
              {ETIQUETA_MODALIDAD[m]}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por estado"
          data-testid="SEL_FILTRO_ESTADO_002"
          className={claseInput}
          value={filtros.estado}
          onChange={(e) => cambiarFiltro('estado', e.target.value)}
        >
          <option value="">Todos los estados</option>
          {ESTADOS_CITA.map((s) => (
            <option key={s} value={s}>
              {ETIQUETA_ESTADO[s]}
            </option>
          ))}
        </select>
      </div>

      <ul data-testid="LEYENDA_ESTADOS_002" className="flex flex-wrap gap-1.5">
        {ESTADOS_CITA.map((s) => (
          <li key={s} className={`rounded-full border px-2 py-0.5 text-xs ${CLASE_ESTADO[s]}`}>
            {ETIQUETA_ESTADO[s]}
          </li>
        ))}
        <li className="inline-flex items-center gap-1 text-xs text-rose-600">
          <ShieldAlert className="h-3.5 w-3.5" /> Alerta Roja
        </li>
      </ul>

      {aviso && (
        <Aviso tipo="exito" testId="AVISO_AGENDA_002">
          {aviso}
        </Aviso>
      )}
      {hayError && <BloqueError error={interpretarError(errorConsulta)} testId="ERR_AGENDA_002" />}
      {cargando && <Cargando texto="Cargando agenda…" />}

      <div data-testid="GUI-AGENDA_ESPECIALISTA_001">
        {/* ───────── Vista Día ───────── */}
        {vista === 'DIA' && !cargando && (
          <div data-testid="VISTA_DIA_002" className="space-y-2">
            {citasRango.length === 0 && <p className="py-6 text-center text-sm text-slate-500">No hay citas para este día.</p>}
            {citasRango.map((c) => (
              <article
                key={c.id_cita}
                data-testid={`CITA_${c.id_cita}`}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-md border px-3 py-2 ${CLASE_ESTADO[c.estado_cita]}`}
              >
                <div className="space-y-0.5">
                  <p className="flex items-center gap-2 text-sm font-semibold">
                    {formatoHora(c.hora_inicio)}–{formatoHora(c.hora_fin)} · {c.paciente_nombre}
                    <IndicadorAlertaRoja cita={c} />
                  </p>
                  <p className="text-xs">
                    {c.especialista_nombre} · {c.especialidad} · <ChipModalidad modalidad={c.modalidad} />
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <InsigniaEstado estado={c.estado_cita} />
                  <AccionesCita cita={c} rol={rol} onAccion={(a) => alAccion(c, a)} />
                </div>
              </article>
            ))}
          </div>
        )}

        {/* ───────── Vista Semana ───────── */}
        {vista === 'SEMANA' && !cargando && (
          <div data-testid="VISTA_SEMANA_002" className="grid gap-2 overflow-x-auto md:grid-cols-7">
            {dias.map((dia) => {
              const delDia = citasRango.filter((c) => c.fecha === dia)
              return (
                <div
                  key={dia}
                  data-testid={`DIA_${dia}`}
                  className={`min-w-[9rem] rounded-md border p-2 ${dia === hoyLima() ? 'border-sky-400 bg-sky-50' : 'border-slate-200 bg-white'}`}
                >
                  <p className="mb-2 text-xs font-semibold capitalize text-slate-600">{formatoFechaCorta(dia)}</p>
                  <div className="space-y-1.5">
                    {delDia.length === 0 && <p className="text-xs text-slate-400">—</p>}
                    {delDia.map((c) => (
                      <button
                        key={c.id_cita}
                        type="button"
                        data-testid={`CITA_${c.id_cita}`}
                        onClick={() => setModal({ tipo: 'detalle', cita: c })}
                        className={`w-full rounded border px-2 py-1 text-left text-xs hover:brightness-95 ${CLASE_ESTADO[c.estado_cita]}`}
                      >
                        <span className="flex items-center justify-between gap-1 font-semibold">
                          {formatoHora(c.hora_inicio)}
                          <IndicadorAlertaRoja cita={c} />
                        </span>
                        <span className="block truncate">{c.paciente_nombre}</span>
                        <span className="block truncate opacity-80">{c.especialista_nombre}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
        )}

        {/* ───────── Vista Lista (paginación server-side, máx. 25 filas) ───────── */}
        {vista === 'LISTA' && !cargando && (
          <div data-testid="VISTA_LISTA_002" className="space-y-2">
            <div className="overflow-x-auto rounded-md border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    {['Código', 'Fecha', 'Hora', 'Paciente', 'Especialista', 'Modalidad', 'Estado', 'Acciones'].map((h) => (
                      <th key={h} className="px-3 py-2">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {(lista.data?.results ?? []).length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-3 py-6 text-center text-slate-500">
                        No hay citas con los filtros actuales.
                      </td>
                    </tr>
                  )}
                  {(lista.data?.results ?? []).map((c) => (
                    <tr key={c.id_cita} data-testid={`FILA_CITA_${c.id_cita}`}>
                      <td className="whitespace-nowrap px-3 py-2 font-mono text-xs">
                        <span className="inline-flex items-center gap-1">
                          {c.codigo_cita}
                          <IndicadorAlertaRoja cita={c} />
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2">{c.fecha}</td>
                      <td className="whitespace-nowrap px-3 py-2">{formatoHora(c.hora_inicio)}</td>
                      <td className="px-3 py-2">{c.paciente_nombre}</td>
                      <td className="px-3 py-2">{c.especialista_nombre}</td>
                      <td className="px-3 py-2">
                        <ChipModalidad modalidad={c.modalidad} />
                      </td>
                      <td className="px-3 py-2">
                        <InsigniaEstado estado={c.estado_cita} />
                      </td>
                      <td className="px-3 py-2">
                        <AccionesCita cita={c} rol={rol} onAccion={(a) => alAccion(c, a)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between text-sm text-slate-600" data-testid="PAGINADOR_002">
              <span>
                {lista.data?.count ?? 0} citas · página {pagina} de {totalPaginas}
              </span>
              <div className="flex gap-2">
                <Boton
                  data-testid="BTN_PAGINA_ANTERIOR_002"
                  disabled={pagina <= 1 || lista.isFetching}
                  onClick={() => setPagina((p) => p - 1)}
                >
                  Anterior
                </Boton>
                <Boton
                  data-testid="BTN_PAGINA_SIGUIENTE_002"
                  disabled={pagina >= totalPaginas || lista.isFetching}
                  onClick={() => setPagina((p) => p + 1)}
                >
                  Siguiente
                </Boton>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* ───────── Modales ───────── */}
      {modal?.tipo === 'reservar' && (
        <ModalReservarCita
          onClose={() => setModal(null)}
          onReservada={(c) => hecho(`Cita ${c.codigo_cita} reservada para ${c.paciente_nombre} (${c.fecha} ${formatoHora(c.hora_inicio)}).`)}
        />
      )}
      {modal?.tipo === 'detalle' && (
        <ModalDetalleCita
          cita={modal.cita}
          rol={rol}
          onClose={() => setModal(null)}
          onAccion={(a) => alAccion(modal.cita, a)}
        />
      )}
      {modal?.tipo === 'estado' && (
        <ModalCambioEstado cita={modal.cita} estadoNuevo={modal.estado} onClose={() => setModal(null)} onHecho={hecho} />
      )}
      {modal?.tipo === 'reprogramar' && (
        <ModalReprogramarCita
          cita={modal.cita}
          rol={rol}
          onClose={() => setModal(null)}
          onReprogramada={(n) => hecho(`Cita reprogramada: nueva cita ${n.codigo_cita} el ${n.fecha} a las ${formatoHora(n.hora_inicio)}.`)}
        />
      )}
    </section>
  )
}