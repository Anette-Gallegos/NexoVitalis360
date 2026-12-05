import { Eye, Megaphone, Pencil, Plus, Search, ShieldAlert, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { mensajeDeError } from '@/api/errors'
import { BadgeEstado, AlertaFormulario, Etiquetas, ModalConfirmar, Paginacion, Spinner, btnIcono, btnPrimario, btnSecundario, inputCls } from '../components/ui'
import ModalPaciente from '../components/ModalPaciente'
import { useBajaPaciente, useDebounce, usePacientes } from '../hooks'
import { usePermisos } from '../permisos'
import type { EstadoOperativo, Etiqueta, Paciente } from '../types'

type Modal = { tipo: 'crear' } | { tipo: 'editar'; paciente: Paciente } | { tipo: 'baja'; paciente: Paciente } | null

export default function PacientesPage() {
  const permisos = usePermisos()
  const navigate = useNavigate()

  const [busqueda, setBusqueda] = useState('')
  const [estado, setEstado] = useState<EstadoOperativo | ''>('')
  const [etiqueta, setEtiqueta] = useState<Etiqueta | ''>('')
  const [page, setPage] = useState(1)
  const [modal, setModal] = useState<Modal>(null)

  const search = useDebounce(busqueda.trim(), 350)
  useEffect(() => setPage(1), [search, estado, etiqueta])

  const { data, isLoading, isFetching, error, refetch } = usePacientes({ search, estado, etiqueta, page })
  const baja = useBajaPaciente()

  return (
    <section data-testid="GUI-0007" className="space-y-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Pacientes y Pre-Triaje</h1>
          <p className="mt-1 text-sm text-slate-500">
            Filiación de pacientes pediátricos, apoderados, pre-triaje y consentimiento informado.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/pacientes/campanas" className={btnSecundario} data-testid="BTN-CAMPANAS_001">
            <Megaphone className="h-4 w-4" />
            Campañas de salud
          </Link>
          {permisos.gestionar && (
            <button type="button" className={btnPrimario} onClick={() => setModal({ tipo: 'crear' })} data-testid="BTN-NUEVO_PACIENTE_001">
              <Plus className="h-4 w-4" />
              Nuevo paciente
            </button>
          )}
        </div>
      </header>

      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-3 sm:grid-cols-[1fr_auto_auto]">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por nombres, apellidos, DNI o código"
            aria-label="Buscar pacientes"
            data-testid="FLD_BUSCAR_PACIENTE_001"
            className={`${inputCls} pl-9`}
          />
        </div>
        <select aria-label="Filtrar por estado" value={estado} onChange={(e) => setEstado(e.target.value as EstadoOperativo | '')} data-testid="SEL_FILTRO_ESTADO_001" className={inputCls}>
          <option value="">Todos los estados</option>
          <option value="Activo">Activo</option>
          <option value="Reingreso">Reingreso</option>
          <option value="Inactivo">Inactivo</option>
        </select>
        <select aria-label="Filtrar por etiqueta clínica" value={etiqueta} onChange={(e) => setEtiqueta(e.target.value as Etiqueta | '')} data-testid="SEL_FILTRO_ETIQUETA_001" className={inputCls}>
          <option value="">Todas las etiquetas</option>
          <option value="TEA">TEA</option>
          <option value="TDAH">TDAH</option>
          <option value="COMPLEJO">Caso Psicológico Complejo</option>
        </select>
      </div>

      {error && (
        <div className="space-y-2">
          <AlertaFormulario mensaje={mensajeDeError(error)} testid="GUI-0007_ERROR" />
          <button type="button" className={btnSecundario} onClick={() => void refetch()}>
            Reintentar
          </button>
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm" data-testid="TBL_PACIENTES_001" aria-busy={isFetching}>
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Código</th>
              <th className="px-3 py-2">Paciente</th>
              <th className="px-3 py-2">DNI</th>
              <th className="px-3 py-2">Edad</th>
              <th className="px-3 py-2">Estado</th>
              <th className="px-3 py-2">Apoderado</th>
              <th className="px-3 py-2 text-right">Acciones</th>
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
                <td colSpan={7} className="px-3 py-8 text-center text-slate-500" data-testid="TBL_PACIENTES_001_VACIO">
                  No se encontraron pacientes con los filtros indicados.
                </td>
              </tr>
            )}
            {data?.results.map((p) => (
              <tr
                key={p.id_paciente}
                data-testid={`TBL_PACIENTES_001_ROW_${p.id_paciente}`}
                className="cursor-pointer hover:bg-slate-50"
                onClick={() => navigate(`/pacientes/${p.id_paciente}`)}
              >
                <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-slate-600">{p.codigo_paciente}</td>
                <td className="px-3 py-2">
                  <p className="font-medium text-slate-900">
                    {p.apellidos}, {p.nombres}
                  </p>
                  <div className="mt-0.5 flex flex-wrap gap-1">
                    {p.alerta_roja && (
                      <span data-testid="BADGE-ALERTA_ROJA_001" className="inline-flex items-center gap-1 rounded bg-red-600 px-1.5 py-0.5 text-[11px] font-bold uppercase text-white">
                        <ShieldAlert className="h-3 w-3" />
                        Alerta roja
                      </span>
                    )}
                    {p.es_tea && <Etiquetas texto="TEA" />}
                    {p.es_tdah && <Etiquetas texto="TDAH" />}
                    {p.caso_psicologico_complejo && <Etiquetas texto="Caso complejo" color="bg-purple-100 text-purple-800" />}
                  </div>
                </td>
                <td className="whitespace-nowrap px-3 py-2">{p.nro_documento}</td>
                <td className="whitespace-nowrap px-3 py-2 text-slate-600">{p.edad_calculada}</td>
                <td className="px-3 py-2">
                  <BadgeEstado estado={p.estado_operativo} />
                </td>
                <td className="px-3 py-2 text-slate-600">
                  {p.apoderado ? (
                    `${p.apoderado.nombres} ${p.apoderado.apellidos}`
                  ) : (
                    <span className="text-amber-700">Sin apoderado</span>
                  )}
                </td>
                <td className="px-3 py-2" onClick={(e) => e.stopPropagation()}>
                  <div className="flex justify-end gap-1">
                    <Link to={`/pacientes/${p.id_paciente}`} className={btnIcono} aria-label="Ver expediente" data-testid="BTN-VER_PACIENTE_001">
                      <Eye className="h-4 w-4" />
                    </Link>
                    {permisos.gestionar && (
                      <>
                        <button type="button" className={btnIcono} onClick={() => setModal({ tipo: 'editar', paciente: p })} aria-label="Editar paciente" data-testid="BTN-EDITAR_PACIENTE_001">
                          <Pencil className="h-4 w-4" />
                        </button>
                        <button type="button" className={`${btnIcono} text-red-600`} onClick={() => setModal({ tipo: 'baja', paciente: p })} aria-label="Dar de baja al paciente" data-testid="BTN-BAJA_PACIENTE_001">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Paginacion testid="TBL_PACIENTES_001_PAG" page={page} count={data?.count ?? 0} onCambiar={setPage} />
      </div>

      {modal?.tipo === 'crear' && (
        <ModalPaciente onClose={() => setModal(null)} onGuardado={(p) => navigate(`/pacientes/${p.id_paciente}`)} />
      )}
      {modal?.tipo === 'editar' && <ModalPaciente paciente={modal.paciente} onClose={() => setModal(null)} />}
      {modal?.tipo === 'baja' && (
        <ModalConfirmar
          testid="MDL_BAJA_PACIENTE_001"
          titulo="Dar de baja al paciente"
          mensaje={`Se dará de baja lógica a ${modal.paciente.nombres} ${modal.paciente.apellidos}. El registro no se elimina físicamente y la acción queda auditada.`}
          textoConfirmar="Dar de baja"
          onConfirmar={() => baja.mutateAsync(modal.paciente.id_paciente)}
          onClose={() => setModal(null)}
        />
      )}
    </section>
  )
}
