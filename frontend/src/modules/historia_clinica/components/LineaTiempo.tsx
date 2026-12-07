import { useState } from 'react'
import { ChevronLeft, ChevronRight, FileText, Share2 } from 'lucide-react'
import { useEspecialidades, useEvoluciones } from '../hooks'
import type { PermisosHC } from '../permisos'
import type { Evolucion, FiltrosEvolucion } from '../types'
import { ETIQUETA_AREA, formatoFechaCivil, formatoFechaHora } from '../utils'
import { Aviso, Boton, Campo, EstadoEvolucion, claseInput } from './ui'
import { Cargando } from '@/modules/citas/components/ui'

interface Props {
  pacienteId: string
  permisos: PermisosHC
  personaId: string | null
  onAbrir: (e: Evolucion, soloLectura: boolean) => void
  onReceta: (e: Evolucion) => void
  onDerivar: (e: Evolucion) => void
}

/** GUI-TIMELINE_TERAPIA_001: cronología server-side (25 por página) filtrable por especialidad, sesión, especialista, CIE-10 y estado. */
export default function LineaTiempo({ pacienteId, permisos, personaId, onAbrir, onReceta, onDerivar }: Props) {
  const [filtros, setFiltros] = useState<FiltrosEvolucion>({})
  const [pagina, setPagina] = useState(1)
  const { data, isLoading, isError, isFetching } = useEvoluciones(pacienteId, filtros, pagina)
  const { data: especialidades = [] } = useEspecialidades()

  const cambiar = (parcial: Partial<FiltrosEvolucion>) => {
    setFiltros((f) => ({ ...f, ...parcial }))
    setPagina(1)
  }

  const filas = data?.results ?? []
  const especialistas = Array.from(new Map(filas.map((e) => [e.id_especialista, e.especialista])).entries())
  if (filtros.especialista && !especialistas.some(([id]) => id === filtros.especialista)) {
    especialistas.push([filtros.especialista, 'Especialista seleccionado'])
  }
  const totalPaginas = data ? Math.max(1, Math.ceil(data.count / 25)) : 1

  return (
    <section data-testid="GUI-TIMELINE_TERAPIA_001" className="space-y-3">
      <div className="grid gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 sm:grid-cols-5">
        <Campo etiqueta="Especialidad">
          <select data-testid="SEL_FILTRO_ESPECIALIDAD_001" className={claseInput} value={filtros.especialidad ?? ''} onChange={(e) => cambiar({ especialidad: e.target.value })}>
            <option value="">Todas</option>
            {especialidades.map((e) => (
              <option key={e.id_especialidad} value={e.id_especialidad}>
                {e.nombre}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Especialista">
          <select data-testid="SEL_FILTRO_ESPECIALISTA_001" className={claseInput} value={filtros.especialista ?? ''} onChange={(e) => cambiar({ especialista: e.target.value })}>
            <option value="">Todos</option>
            {especialistas.map(([id, nombre]) => (
              <option key={id} value={id}>
                {nombre}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Estado">
          <select data-testid="SEL_FILTRO_ESTADO_001" className={claseInput} value={filtros.estado ?? ''} onChange={(e) => cambiar({ estado: e.target.value as FiltrosEvolucion['estado'] })}>
            <option value="">Todos</option>
            <option value="borrador">Borrador</option>
            <option value="cerrada">Cerrada / firmada</option>
          </select>
        </Campo>
        <Campo etiqueta="Sesión N.º">
          <input data-testid="FLD_FILTRO_SESION_001" inputMode="numeric" className={claseInput} value={filtros.nro_sesion ?? ''} onChange={(e) => cambiar({ nro_sesion: e.target.value.replace(/\D/g, '') })} />
        </Campo>
        {permisos.veContenidoClinico && (
          <Campo etiqueta="CIE-10">
            <input data-testid="FLD_FILTRO_CIE10_001" placeholder="F84" className={claseInput} value={filtros.cie10 ?? ''} onChange={(e) => cambiar({ cie10: e.target.value })} />
          </Campo>
        )}
      </div>

      {isLoading && <Cargando texto="Cargando evoluciones…" />}
      {isError && <Aviso tipo="alerta" testId="ERR_TIMELINE_001">No se pudo cargar la línea de tiempo.</Aviso>}
      {!isLoading && !isError && filas.length === 0 && (
        <p data-testid="MSG_TIMELINE_VACIA_001" className="py-6 text-center text-sm text-slate-500">
          No hay evoluciones que coincidan con los filtros.
        </p>
      )}

      <ol className={`space-y-3 ${isFetching ? 'opacity-70' : ''}`}>
        {filas.map((e) => {
          const esAutor = personaId ? e.id_especialista === personaId : true
          const puedeEscribir = permisos.esEspecialista && esAutor
          return (
            <li key={e.id_evolucion} data-testid={`ITM_EVOLUCION_${e.nro_sesion_consecutivo}_${e.especialidad.area_clinica}`} className="rounded-md border border-slate-200 bg-white p-3 shadow-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-md bg-teal-600 px-2 py-0.5 text-xs font-semibold text-white">Sesión #{e.nro_sesion_consecutivo}</span>
                <span className="text-sm font-medium text-slate-800">{e.especialidad.nombre}</span>
                <span className="text-xs text-slate-500">{ETIQUETA_AREA[e.especialidad.area_clinica]}</span>
                <EstadoEvolucion evolucion={e} />
                {e.id_evolucion_origen && (
                  <span data-testid="BADGE_ACLARATORIA_001" className="rounded-full border border-blue-300 bg-blue-50 px-2 py-0.5 text-xs text-blue-800">
                    Nota aclaratoria
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {formatoFechaCivil(e.fecha_atencion)} · {e.especialista} · Cita {e.codigo_cita}
                {e.firmado_cerrado && ` · Cerrada ${formatoFechaHora(e.fecha_cierre)}`}
              </p>

              {e.contenido === 'COMPLETO' && e.anamnesis && <p className="mt-2 line-clamp-2 text-sm text-slate-700">{e.anamnesis}</p>}
              {e.contenido === 'RESUMEN_EJECUTIVO' && (
                <p data-testid="MSG_RESUMEN_EJECUTIVO_001" className="mt-2 text-xs italic text-purple-800">
                  Resumen ejecutivo: las notas detalladas están restringidas.
                </p>
              )}
              {e.diagnosticos && e.diagnosticos.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {e.diagnosticos.map((d) => (
                    <li key={d.id_diagnostico} title={d.descripcion_cie10} className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700">
                      {d.codigo_cie10}
                    </li>
                  ))}
                </ul>
              )}

              <div className="mt-3 flex flex-wrap gap-2">
                {e.contenido !== 'SOLO_METADATOS' && (
                  <Boton data-testid={`BTN_ABRIR_EVOLUCION_${e.nro_sesion_consecutivo}_${e.especialidad.area_clinica}`} onClick={() => onAbrir(e, !puedeEscribir)}>
                    {puedeEscribir && !e.firmado_cerrado ? 'Abrir / editar' : 'Ver detalle'}
                  </Boton>
                )}
                {puedeEscribir && !e.firmado_cerrado && e.editable && (
                  <Boton data-testid={`BTN_EMITIR_RECETA_${e.nro_sesion_consecutivo}_${e.especialidad.area_clinica}`} onClick={() => onReceta(e)}>
                    <FileText className="h-4 w-4" /> Emitir receta
                  </Boton>
                )}
                {puedeEscribir && (
                  <Boton data-testid={`BTN_DERIVAR_${e.nro_sesion_consecutivo}_${e.especialidad.area_clinica}`} onClick={() => onDerivar(e)}>
                    <Share2 className="h-4 w-4" /> Derivar
                  </Boton>
                )}
              </div>
            </li>
          )
        })}
      </ol>

      {data && data.count > 25 && (
        <nav aria-label="Paginación de evoluciones" className="flex items-center justify-between text-sm text-slate-600">
          <span>
            Página {pagina} de {totalPaginas} · {data.count} evoluciones
          </span>
          <span className="flex gap-2">
            <Boton data-testid="BTN_PAG_ANTERIOR_001" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)}>
              <ChevronLeft className="h-4 w-4" /> Anterior
            </Boton>
            <Boton data-testid="BTN_PAG_SIGUIENTE_001" disabled={!data.next} onClick={() => setPagina((p) => p + 1)}>
              Siguiente <ChevronRight className="h-4 w-4" />
            </Boton>
          </span>
        </nav>
      )}
    </section>
  )
}
