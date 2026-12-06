import { useEffect, useState } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { interpretarError } from '../errors'
import ModalConfirmacion from '../components/ModalConfirmacion'
import ModalEspecialidad from '../components/ModalEspecialidad'
import ModalEspecialista from '../components/ModalEspecialista'
import { Aviso, BloqueError, Boton, Cargando, claseInput } from '../components/ui'
import { useBajaEspecialista, useEspecialidades, useEspecialistas } from '../hooks'
import { areasPermitidas } from '../permisos'
import type { Especialista } from '../types'
import { ETIQUETA_AREA } from '../utils'

type Modal =
  | null
  | { tipo: 'form'; especialista: Especialista | null }
  | { tipo: 'baja'; especialista: Especialista }
  | { tipo: 'especialidad' }

interface Props {
  puedeGestionar: boolean
  rol: string
}

export default function EspecialistasPage({ puedeGestionar, rol }: Props) {
  const [idEspecialidad, setIdEspecialidad] = useState('')
  const [estado, setEstado] = useState<'' | 'true' | 'false'>('')
  const [modal, setModal] = useState<Modal>(null)
  const [aviso, setAviso] = useState<string | null>(null)

  const especialidades = useEspecialidades()
  const especialistas = useEspecialistas({
    especialidad_id: idEspecialidad || undefined,
    activo: estado === '' ? undefined : estado === 'true',
  })
  const baja = useBajaEspecialista()
  const areas = areasPermitidas(rol)

  useEffect(() => {
    if (!aviso) return undefined
    const t = setTimeout(() => setAviso(null), 7000)
    return () => clearTimeout(t)
  }, [aviso])

  const mostrarHonorario = (especialistas.data ?? []).some((e) => e.porcentaje_honorario !== undefined)

  return (
    <section data-testid="GUI-0009" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Filtrar por especialidad"
            data-testid="SEL_FILTRO_ESPECIALIDAD_001"
            className={`${claseInput} w-56`}
            value={idEspecialidad}
            onChange={(e) => setIdEspecialidad(e.target.value)}
          >
            <option value="">Todas las especialidades</option>
            {(especialidades.data ?? []).map((e) => (
              <option key={e.id_especialidad} value={e.id_especialidad}>
                {e.nombre}
              </option>
            ))}
          </select>
          <select
            aria-label="Filtrar por estado"
            data-testid="SEL_FILTRO_ACTIVO_001"
            className={`${claseInput} w-40`}
            value={estado}
            onChange={(e) => setEstado(e.target.value as '' | 'true' | 'false')}
          >
            <option value="">Todos</option>
            <option value="true">Activos</option>
            <option value="false">Inactivos</option>
          </select>
        </div>
        {puedeGestionar && (
          <div className="flex flex-wrap gap-2">
            {areas.length > 0 && (
              <Boton data-testid="BTN_NUEVA_ESPECIALIDAD_001" onClick={() => setModal({ tipo: 'especialidad' })}>
                <Plus className="h-4 w-4" /> Nueva especialidad
              </Boton>
            )}
            <Boton
              data-testid="BTN_NUEVO_ESPECIALISTA_001"
              variante="primario"
              onClick={() => setModal({ tipo: 'form', especialista: null })}
            >
              <Plus className="h-4 w-4" /> Nuevo especialista
            </Boton>
          </div>
        )}
      </div>

      {(especialidades.data ?? []).length > 0 && (
        <ul data-testid="LST_ESPECIALIDADES_001" className="flex flex-wrap gap-1.5" aria-label="Especialidades registradas">
          {(especialidades.data ?? []).map((e) => (
            <li
              key={e.id_especialidad}
              className="rounded-full border border-slate-300 bg-white px-2.5 py-0.5 text-xs text-slate-700"
            >
              {e.nombre} · {ETIQUETA_AREA[e.area_clinica]}
            </li>
          ))}
        </ul>
      )}

      {aviso && (
        <Aviso tipo="exito" testId="AVISO_ESPECIALISTAS_001">
          {aviso}
        </Aviso>
      )}
      {especialistas.isLoading && <Cargando texto="Cargando especialistas…" />}
      {especialistas.isError && <BloqueError error={interpretarError(especialistas.error)} testId="ERR_ESPECIALISTAS_001" />}

      {especialistas.data && (
        <div className="overflow-x-auto rounded-md border border-slate-200">
          <table data-testid="TBL_ESPECIALISTAS_001" className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2">Especialista</th>
                <th className="px-3 py-2">Especialidad</th>
                <th className="px-3 py-2">N° colegiatura</th>
                <th className="px-3 py-2">RNE</th>
                <th className="px-3 py-2 text-right">Tarifa (S/)</th>
                {mostrarHonorario && <th className="px-3 py-2 text-right">Honorario %</th>}
                <th className="px-3 py-2">Estado</th>
                {puedeGestionar && <th className="px-3 py-2">Acciones</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {especialistas.data.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-3 py-6 text-center text-slate-500">
                    No hay especialistas con los filtros actuales.
                  </td>
                </tr>
              )}
              {especialistas.data.map((e) => (
                <tr key={e.id_especialista} data-testid={`FILA_ESPECIALISTA_${e.id_especialista}`}>
                  <td className="px-3 py-2 font-medium text-slate-900">{e.nombre_completo}</td>
                  <td className="px-3 py-2">{e.especialidad_nombre}</td>
                  <td className="px-3 py-2 font-mono text-xs">{e.nro_colegiatura_cmp || '—'}</td>
                  <td className="px-3 py-2 font-mono text-xs">{e.rne_subespecialidad || '—'}</td>
                  <td className="px-3 py-2 text-right">{e.tarifa_base_consulta}</td>
                  {mostrarHonorario && <td className="px-3 py-2 text-right">{e.porcentaje_honorario ?? '—'}</td>}
                  <td className="px-3 py-2">
                    <span
                      className={`rounded-full border px-2 py-0.5 text-xs ${
                        e.activo ? 'border-green-200 bg-green-50 text-green-800' : 'border-slate-300 bg-slate-100 text-slate-600'
                      }`}
                    >
                      {e.activo ? 'Activo' : 'Inactivo'}
                    </span>
                  </td>
                  {puedeGestionar && (
                    <td className="px-3 py-2">
                      <div className="flex gap-1.5">
                        <Boton
                          data-testid={`BTN_EDITAR_ESPECIALISTA_${e.id_especialista}`}
                          onClick={() => setModal({ tipo: 'form', especialista: e })}
                        >
                          <Pencil className="h-3.5 w-3.5" /> Editar
                        </Boton>
                        <Boton
                          data-testid={`BTN_BAJA_ESPECIALISTA_${e.id_especialista}`}
                          variante="peligro"
                          onClick={() => setModal({ tipo: 'baja', especialista: e })}
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Baja
                        </Boton>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {modal?.tipo === 'form' && (
        <ModalEspecialista
          especialista={modal.especialista}
          onClose={() => setModal(null)}
          onGuardado={(m) => {
            setModal(null)
            setAviso(m)
          }}
        />
      )}
      {modal?.tipo === 'especialidad' && (
        <ModalEspecialidad
          areas={areas}
          onClose={() => setModal(null)}
          onGuardado={(m) => {
            setModal(null)
            setAviso(m)
          }}
        />
      )}
      {modal?.tipo === 'baja' && (
        <ModalConfirmacion
          testId="MDL_BAJA_ESPECIALISTA_001"
          titulo="Dar de baja al especialista"
          mensaje={`Se dará de baja lógica a ${modal.especialista.nombre_completo}. Su historial se conserva. No podrá hacerse si tiene citas vigentes.`}
          textoConfirmar="Dar de baja"
          peligro
          onClose={() => setModal(null)}
          onConfirmar={async () => {
            await baja.mutateAsync(modal.especialista.id_especialista)
            setAviso(`${modal.especialista.nombre_completo} fue dado de baja.`)
            setModal(null)
          }}
        />
      )}
    </section>
  )
}