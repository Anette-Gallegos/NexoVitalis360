import { ArrowLeft, Pencil, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { mensajeDeError } from '@/api/errors'
import ModalCampana from '../components/ModalCampana'
import { AlertaFormulario, Etiquetas, ModalConfirmar, Paginacion, Spinner, btnIcono, btnPrimario, btnSecundario, inputCls } from '../components/ui'
import { useBajaCampana, useCampanas } from '../hooks'
import { usePermisos } from '../permisos'
import type { Campana, FiltroCampanas } from '../types'
import { formatearFecha, hoyISO } from '../utils'

type Modal = { tipo: 'crear' } | { tipo: 'editar'; campana: Campana } | { tipo: 'baja'; campana: Campana } | null

function estadoCampana(c: Campana): { texto: string; color: string } {
  const hoy = hoyISO()
  if (!c.activo) return { texto: 'Inactiva', color: 'bg-slate-200 text-slate-700' }
  if (c.fecha_fin < hoy) return { texto: 'Finalizada', color: 'bg-slate-200 text-slate-700' }
  if (c.fecha_inicio > hoy) return { texto: 'Programada', color: 'bg-sky-100 text-sky-800' }
  return { texto: 'Vigente', color: 'bg-green-100 text-green-800' }
}

export default function CampanasPage() {
  const permisos = usePermisos()
  const [filtro, setFiltro] = useState<FiltroCampanas>('')
  const [page, setPage] = useState(1)
  const [modal, setModal] = useState<Modal>(null)
  useEffect(() => setPage(1), [filtro])

  const { data, isLoading, error, refetch } = useCampanas(filtro, page)
  const baja = useBajaCampana()

  return (
    <section data-testid="GUI-CAMPANAS_001" className="space-y-4">
      <Link to="/pacientes" className="inline-flex items-center gap-1 text-sm text-slate-600 hover:text-teal-700" data-testid="BTN-VOLVER_PACIENTES_001">
        <ArrowLeft className="h-4 w-4" />
        Pacientes
      </Link>

      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Campañas de salud y descuentos</h1>
          <p className="mt-1 text-sm text-slate-500">Campañas por especialidad con porcentaje de descuento y cupos.</p>
        </div>
        {permisos.gestionarCampanas && (
          <button type="button" className={btnPrimario} onClick={() => setModal({ tipo: 'crear' })} data-testid="BTN-NUEVA_CAMPANA_001">
            <Plus className="h-4 w-4" />
            Nueva campaña
          </button>
        )}
      </header>

      <div className="max-w-xs">
        <select aria-label="Filtrar campañas" value={filtro} onChange={(e) => setFiltro(e.target.value as FiltroCampanas)} data-testid="SEL_FILTRO_CAMPANAS_001" className={inputCls}>
          <option value="">Todas</option>
          <option value="vigente">Vigentes hoy</option>
          <option value="activo">Activas</option>
          <option value="inactivo">Inactivas</option>
        </select>
      </div>

      {error && (
        <div className="space-y-2">
          <AlertaFormulario mensaje={mensajeDeError(error)} testid="GUI-CAMPANAS_001_ERROR" />
          <button type="button" className={btnSecundario} onClick={() => void refetch()}>
            Reintentar
          </button>
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm" data-testid="TBL_CAMPANAS_001">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Campaña</th>
              <th className="px-3 py-2">Especialidad</th>
              <th className="px-3 py-2">Vigencia</th>
              <th className="px-3 py-2">Descuento</th>
              <th className="px-3 py-2">Cupos</th>
              <th className="px-3 py-2">Estado</th>
              {permisos.gestionarCampanas && <th className="px-3 py-2 text-right">Acciones</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && (
              <tr>
                <td colSpan={7} className="px-3 py-8 text-center">
                  <Spinner className="mx-auto h-6 w-6" />
                </td>
              </tr>
            )}
            {data && data.results.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-8 text-center text-slate-500" data-testid="TBL_CAMPANAS_001_VACIO">
                  No hay campañas para el filtro seleccionado.
                </td>
              </tr>
            )}
            {data?.results.map((c) => {
              const est = estadoCampana(c)
              return (
                <tr key={c.id_campana} data-testid={`TBL_CAMPANAS_001_ROW_${c.id_campana}`}>
                  <td className="px-3 py-2">
                    <p className="font-medium text-slate-900">{c.nombre}</p>
                    {c.descripcion && <p className="max-w-md truncate text-xs text-slate-500" title={c.descripcion}>{c.descripcion}</p>}
                  </td>
                  <td className="px-3 py-2 text-slate-600">{c.especialidad_objetivo || 'Todas'}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">
                    {formatearFecha(c.fecha_inicio)} – {formatearFecha(c.fecha_fin)}
                  </td>
                  <td className="px-3 py-2 font-medium">{Number(c.descuento_porcentaje)}%</td>
                  <td className="px-3 py-2">{c.cupos_totales}</td>
                  <td className="px-3 py-2">
                    <Etiquetas texto={est.texto} color={est.color} />
                  </td>
                  {permisos.gestionarCampanas && (
                    <td className="px-3 py-2">
                      <div className="flex justify-end gap-1">
                        <button type="button" className={btnIcono} onClick={() => setModal({ tipo: 'editar', campana: c })} aria-label="Editar campaña" data-testid="BTN-EDITAR_CAMPANA_001">
                          <Pencil className="h-4 w-4" />
                        </button>
                        <button type="button" className={`${btnIcono} text-red-600`} onClick={() => setModal({ tipo: 'baja', campana: c })} aria-label="Dar de baja la campaña" data-testid="BTN-BAJA_CAMPANA_001">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
        <Paginacion testid="TBL_CAMPANAS_001_PAG" page={page} count={data?.count ?? 0} onCambiar={setPage} />
      </div>

      {modal?.tipo === 'crear' && <ModalCampana onClose={() => setModal(null)} />}
      {modal?.tipo === 'editar' && <ModalCampana campana={modal.campana} onClose={() => setModal(null)} />}
      {modal?.tipo === 'baja' && (
        <ModalConfirmar
          testid="MDL_BAJA_CAMPANA_001"
          titulo="Dar de baja la campaña"
          mensaje={`Se dará de baja lógica la campaña "${modal.campana.nombre}". El registro se conserva en auditoría.`}
          textoConfirmar="Dar de baja"
          onConfirmar={() => baja.mutateAsync(modal.campana.id_campana)}
          onClose={() => setModal(null)}
        />
      )}
    </section>
  )
}
