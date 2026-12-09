import { AlertTriangle } from 'lucide-react'
import { useState } from 'react'
import { Aviso, Boton, Cargando, claseInput } from '../../citas/components/ui'
import Paginador from '../../finanzas/components/Paginador'
import { EstrellasLectura } from '../components/EstrellasRating'
import { Alerta, BloqueError, Insignia } from '../components/ui'
import { interpretarError } from '../errores'
import { useEspecialidades, useMetricas, useOpcionesEspecialistas, useUsuarioActual } from '../hooks'
import { permisosTele } from '../permisos'
import { schemaFiltrosCalidad } from '../schemas'
import type { FiltrosCalidad } from '../types'
import { formatoFechaHora, tonoCsat, type TonoInsignia } from '../utils'

type FiltrosForm = Omit<FiltrosCalidad, 'page' | 'page_size'>
const VACIOS: FiltrosForm = { desde: '', hasta: '', especialidad: '', especialista: '', solo_alertas: false }

const FONDO: Record<TonoInsignia, string> = {
  neutro: 'border-slate-200 bg-white',
  exito: 'border-emerald-300 bg-emerald-50',
  aviso: 'border-amber-300 bg-amber-50',
  peligro: 'border-rose-300 bg-rose-50',
  info: 'border-sky-300 bg-sky-50',
}

function Kpi({ etiqueta, valor, detalle, tono, testId }: { etiqueta: string; valor: string; detalle?: string; tono: TonoInsignia; testId: string }) {
  return (
    <div data-testid={testId} className={`rounded-lg border p-4 ${FONDO[tono]}`}>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600">{etiqueta}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums text-slate-900">{valor}</p>
      {detalle && <p className="mt-1 text-xs text-slate-600">{detalle}</p>}
    </div>
  )
}

const nota = (v: number | null) => (v === null ? '—' : v.toFixed(1))

export default function CalidadDashboardPage() {
  const usuario = useUsuarioActual()
  const permisos = permisosTele(usuario.data?.rol)
  const [filtros, setFiltros] = useState<FiltrosForm>(VACIOS)
  const [pagina, setPagina] = useState(1)

  const valido = schemaFiltrosCalidad.safeParse(filtros).success
  const habilitado = permisos.verCalidad
  const metricas = useMetricas({ ...filtros, page: pagina, page_size: 25 }, habilitado && valido)
  const especialidades = useEspecialidades(habilitado)
  const especialistas = useOpcionesEspecialistas(habilitado)

  const cambiar = <K extends keyof FiltrosForm>(k: K, v: FiltrosForm[K]) => {
    setFiltros((f) => ({ ...f, [k]: v }))
    setPagina(1)
  }

  if (usuario.isLoading) return <Cargando texto="Cargando…" />
  if (usuario.isError || !usuario.data) return <BloqueError error={interpretarError(usuario.error)} testId="ERR_CALIDAD_USUARIO_004" />
  if (!permisos.verCalidad) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="AVISO_SIN_PERMISO_CALIDAD_004">Su rol no tiene acceso al panel de Calidad y Satisfacción.</Aviso>
      </div>
    )
  }

  const m = metricas.data
  const kpis = m?.kpis

  return (
    <div data-testid="GUI-CALIDAD_DASHBOARD_001" className="space-y-4 p-4">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Calidad y Satisfacción</h1>
        <p className="text-sm text-slate-500">Encuestas post-atención: CSAT de atención y plataforma, tasa de respuesta y comentarios.</p>
      </header>

      <section aria-label="Filtros" data-testid="FILTROS_CALIDAD_004" className="grid gap-3 rounded-md border border-slate-200 bg-white p-3 sm:grid-cols-2 lg:grid-cols-6">
        <label className="text-xs text-slate-600">
          Desde
          <input type="date" data-testid="FLD_FILTRO_DESDE_004" className={claseInput} value={filtros.desde ?? ''} max={filtros.hasta || undefined} onChange={(e) => cambiar('desde', e.target.value)} />
        </label>
        <label className="text-xs text-slate-600">
          Hasta
          <input type="date" data-testid="FLD_FILTRO_HASTA_004" className={claseInput} value={filtros.hasta ?? ''} min={filtros.desde || undefined} onChange={(e) => cambiar('hasta', e.target.value)} />
        </label>
        <label className="text-xs text-slate-600">
          Especialidad
          <select data-testid="SEL_FILTRO_ESPECIALIDAD_004" className={claseInput} value={filtros.especialidad ?? ''} onChange={(e) => cambiar('especialidad', e.target.value)}>
            <option value="">Todas</option>
            {(especialidades.data ?? []).map((o) => (
              <option key={o.id} value={o.id}>{o.nombre}</option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-600">
          Especialista
          <select data-testid="SEL_FILTRO_ESPECIALISTA_004" className={claseInput} value={filtros.especialista ?? ''} onChange={(e) => cambiar('especialista', e.target.value)}>
            <option value="">Todos</option>
            {(especialistas.data ?? []).map((o) => (
              <option key={o.id} value={o.id}>{o.nombre}</option>
            ))}
          </select>
        </label>
        <label className="flex items-end gap-2 pb-2 text-sm text-slate-700">
          <input
            type="checkbox"
            data-testid="CHK_SOLO_ALERTAS_004"
            className="h-5 w-5 rounded border-slate-300 text-rose-600 focus:ring-rose-500"
            checked={!!filtros.solo_alertas}
            onChange={(e) => cambiar('solo_alertas', e.target.checked)}
          />
          Solo calificaciones ≤ 2
        </label>
        <div className="flex items-end">
          <Boton
            data-testid="BTN_LIMPIAR_FILTROS_004"
            onClick={() => {
              setFiltros(VACIOS)
              setPagina(1)
            }}
          >
            Limpiar filtros
          </Boton>
        </div>
      </section>

      {!valido && <Alerta tono="aviso" testId="AVISO_FILTROS_INVALIDOS_004">La fecha «Desde» no puede ser posterior a «Hasta».</Alerta>}
      {especialidades.isError && <Alerta tono="info">No se pudo cargar el catálogo de especialidades; el filtro por especialidad no está disponible.</Alerta>}
      {metricas.isError && <BloqueError error={interpretarError(metricas.error)} testId="ERR_METRICAS_004" />}
      {metricas.isLoading && <Cargando texto="Cargando métricas…" />}

      {kpis && (
        <>
          <section aria-label="Indicadores" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Kpi testId="KPI_CSAT_ATENCION_004" etiqueta="CSAT Atención" valor={`${nota(kpis.csat_atencion)} / 5`} tono={tonoCsat(kpis.csat_atencion)} detalle="Promedio de 1.0 a 5.0" />
            <Kpi testId="KPI_CSAT_PLATAFORMA_004" etiqueta="CSAT Plataforma" valor={`${nota(kpis.csat_plataforma)} / 5`} tono={tonoCsat(kpis.csat_plataforma)} detalle="Puntualidad y facilidad de conexión" />
            <Kpi
              testId="KPI_TASA_RESPUESTA_004"
              etiqueta="Tasa de respuesta"
              valor={`${kpis.tasa_respuesta_pct.toFixed(1)} %`}
              tono="info"
              detalle={`${kpis.encuestas_respondidas} de ${kpis.encuestas_enviadas} encuestas`}
            />
            <Kpi
              testId="KPI_ALERTAS_004"
              etiqueta="Alertas de calidad"
              valor={String(kpis.alertas_calidad)}
              tono={kpis.alertas_calidad > 0 ? 'peligro' : 'exito'}
              detalle="Calificaciones ≤ 2 en atención o plataforma"
            />
          </section>

          <div className="grid gap-4 lg:grid-cols-2">
            <section aria-label="Por especialidad" className="overflow-x-auto rounded-md border border-slate-200 bg-white">
              <h2 className="border-b border-slate-200 px-3 py-2 text-sm font-semibold text-slate-900">Por especialidad</h2>
              <table data-testid="TBL_POR_ESPECIALIDAD_004" className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Especialidad</th><th className="text-right">Resp.</th><th className="text-right">Atención</th><th className="text-right">Plataforma</th><th className="px-3 text-right">Alertas</th></tr>
                </thead>
                <tbody>
                  {m.por_especialidad.length === 0 && <tr><td colSpan={5} className="p-4 text-center text-slate-500">Sin datos para los filtros.</td></tr>}
                  {m.por_especialidad.map((f) => (
                    <tr key={f.especialista__especialidad__nombre} className="border-t border-slate-100">
                      <td className="px-3 py-2">{f.especialista__especialidad__nombre}</td>
                      <td className="text-right tabular-nums">{f.respondidas}/{f.enviadas}</td>
                      <td className="text-right tabular-nums">{nota(f.prom_atencion)}</td>
                      <td className="text-right tabular-nums">{nota(f.prom_plataforma)}</td>
                      <td className={`px-3 text-right tabular-nums ${f.alertas > 0 ? 'font-semibold text-rose-700' : ''}`}>{f.alertas}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <section aria-label="Por especialista" className="overflow-x-auto rounded-md border border-slate-200 bg-white">
              <h2 className="border-b border-slate-200 px-3 py-2 text-sm font-semibold text-slate-900">Por especialista</h2>
              <table data-testid="TBL_POR_ESPECIALISTA_004" className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Especialista</th><th className="text-right">Resp.</th><th className="text-right">Atención</th><th className="text-right">Plataforma</th><th className="px-3 text-right">Alertas</th></tr>
                </thead>
                <tbody>
                  {m.por_especialista.length === 0 && <tr><td colSpan={5} className="p-4 text-center text-slate-500">Sin datos para los filtros.</td></tr>}
                  {m.por_especialista.map((f) => (
                    <tr key={f.especialista_id} className="border-t border-slate-100">
                      <td className="px-3 py-2">{f.especialista__persona__nombres} {f.especialista__persona__apellidos}</td>
                      <td className="text-right tabular-nums">{f.respondidas}/{f.enviadas}</td>
                      <td className="text-right tabular-nums">{nota(f.prom_atencion)}</td>
                      <td className="text-right tabular-nums">{nota(f.prom_plataforma)}</td>
                      <td className={`px-3 text-right tabular-nums ${f.alertas > 0 ? 'font-semibold text-rose-700' : ''}`}>{f.alertas}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>

          <section aria-label="Comentarios recientes" className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Comentarios recientes ({m.comentarios.total})</h2>
            {m.comentarios.resultados.length === 0 ? (
              <p data-testid="SIN_COMENTARIOS_004" className="rounded-md border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
                No hay comentarios para los filtros seleccionados.
              </p>
            ) : (
              <ul data-testid="LST_COMENTARIOS_004" className="space-y-2">
                {m.comentarios.resultados.map((c) => (
                  <li
                    key={c.id_encuesta}
                    data-testid="ITEM_COMENTARIO_004"
                    className={`rounded-md border bg-white p-3 ${c.alerta_calidad ? 'border-rose-300' : 'border-slate-200'}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-medium text-slate-900">
                        {c.especialista} <span className="font-normal text-slate-500">· {c.especialidad}</span>
                      </p>
                      <div className="flex items-center gap-2">
                        {c.alerta_calidad && (
                          <span
                            data-testid="BADGE_ALERTA_CALIDAD_004"
                            className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-2 py-0.5 text-xs font-medium text-white"
                          >
                            <AlertTriangle className="h-3 w-3" aria-hidden="true" /> Calificación baja
                          </span>
                        )}
                        <Insignia tono="neutro">{formatoFechaHora(c.fecha_respuesta)}</Insignia>
                      </div>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                      <span className="flex items-center gap-1">Atención <EstrellasLectura valor={c.puntuacion_atencion} etiqueta="Atención" /></span>
                      <span className="flex items-center gap-1">Plataforma <EstrellasLectura valor={c.puntuacion_plataforma} etiqueta="Plataforma" /></span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap break-words text-sm text-slate-800">{c.comentario}</p>
                  </li>
                ))}
              </ul>
            )}
            <Paginador testId="PAG_COMENTARIOS_004" pagina={pagina} total={m.comentarios.total} onCambiar={setPagina} cargando={metricas.isFetching} />
          </section>
        </>
      )}
    </div>
  )
}
