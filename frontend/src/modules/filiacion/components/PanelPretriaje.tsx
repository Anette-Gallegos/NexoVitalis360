import { Eye, Pencil, Plus } from 'lucide-react'
import { useState } from 'react'
import { mensajeDeError } from '@/api/errors'
import { usePretriajes } from '../hooks'
import { usePermisos } from '../permisos'
import type { Paciente, Pretriaje } from '../types'
import { etiquetaCondicion, formatearFechaHora, motivoBloqueoClinico } from '../utils'
import ModalPretriaje from './ModalPretriaje'
import ModalPretriajeAuditado from './ModalPretriajeAuditado'
import { AlertaFormulario, BadgeClasificacion, Etiquetas, Paginacion, Spinner, btnIcono, btnPrimario } from './ui'

type Modal =
  | { tipo: 'crear' }
  | { tipo: 'editar'; pretriaje: Pretriaje }
  | { tipo: 'ver'; id: string }
  | null

export default function PanelPretriaje({ paciente }: { paciente: Paciente }) {
  const permisos = usePermisos()
  const [page, setPage] = useState(1)
  const { data, isLoading, error } = usePretriajes(paciente.id_paciente, page)
  const [modal, setModal] = useState<Modal>(null)
  const bloqueo = motivoBloqueoClinico(paciente)

  return (
    <section data-testid="GUI-TRIAJE_001" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-slate-900">Pre-triaje clínico</h2>
        {permisos.registrarPretriaje && (
          <button
            type="button"
            className={btnPrimario}
            disabled={!!bloqueo}
            title={bloqueo ?? undefined}
            onClick={() => setModal({ tipo: 'crear' })}
            data-testid="BTN-NUEVO_PRETRIAJE_001"
          >
            <Plus className="h-4 w-4" />
            Registrar pre-triaje
          </button>
        )}
      </div>

      {bloqueo && (
        <div data-testid="MSG-PRETRIAJE_BLOQUEADO_001" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {bloqueo}
        </div>
      )}

      {isLoading && <Spinner />}
      <AlertaFormulario mensaje={error ? mensajeDeError(error) : null} />

      {data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-left text-sm" data-testid="TBL_PRETRIAJE_001">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Fecha</th>
                <th className="px-3 py-2">Clasificación</th>
                <th className="px-3 py-2">T° / SpO₂ / FC / PA</th>
                <th className="px-3 py-2">IMC</th>
                <th className="px-3 py-2">Condiciones</th>
                <th className="px-3 py-2">Registró</th>
                <th className="px-3 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.results.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-8 text-center text-slate-500" data-testid="TBL_PRETRIAJE_001_VACIO">
                    Aún no hay pre-triajes registrados.
                  </td>
                </tr>
              )}
              {data.results.map((p) => (
                <tr key={p.id_pretriaje} data-testid={`TBL_PRETRIAJE_001_ROW_${p.id_pretriaje}`}>
                  <td className="whitespace-nowrap px-3 py-2">{formatearFechaHora(p.fecha_registro)}</td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5">
                      <BadgeClasificacion valor={p.clasificacion_urgencia} />
                      {p.alerta_roja && <span className="text-[11px] font-bold uppercase text-red-700">Alerta</span>}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">
                    {p.temperatura_c ?? '—'} / {p.saturacion_o2 ?? '—'} / {p.frecuencia_cardiaca ?? '—'} /{' '}
                    {p.presion_arterial || '—'}
                  </td>
                  <td className="px-3 py-2">{p.imc ?? '—'}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {p.condiciones_riesgo.length === 0 && <span className="text-slate-400">—</span>}
                      {p.condiciones_riesgo.map((c) => (
                        <Etiquetas
                          key={c}
                          texto={etiquetaCondicion(c)}
                          color={p.condiciones_criticas.includes(c) ? 'bg-red-100 text-red-800' : 'bg-slate-100 text-slate-700'}
                        />
                      ))}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-slate-600">{p.usuario_responsable ?? '—'}</td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end gap-1">
                      <button type="button" className={btnIcono} onClick={() => setModal({ tipo: 'ver', id: p.id_pretriaje })} aria-label="Ver pre-triaje" data-testid="BTN-VER_TRIAJE_001">
                        <Eye className="h-4 w-4" />
                      </button>
                      {permisos.registrarPretriaje && (
                        <button type="button" className={btnIcono} onClick={() => setModal({ tipo: 'editar', pretriaje: p })} aria-label="Editar pre-triaje" data-testid="BTN-EDITAR_TRIAJE_001">
                          <Pencil className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion testid="TBL_PRETRIAJE_001_PAG" page={page} count={data.count} onCambiar={setPage} />
        </div>
      )}

      {modal?.tipo === 'crear' && <ModalPretriaje paciente={paciente} onClose={() => setModal(null)} />}
      {modal?.tipo === 'editar' && <ModalPretriaje paciente={paciente} pretriaje={modal.pretriaje} onClose={() => setModal(null)} />}
      {modal?.tipo === 'ver' && <ModalPretriajeAuditado idPretriaje={modal.id} onClose={() => setModal(null)} />}
    </section>
  )
}
