import { Video } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Aviso, Boton, Cargando, claseInput } from '../../citas/components/ui'
import Paginador from '../../finanzas/components/Paginador'
import { Alerta, BloqueError, Insignia } from '../components/ui'
import { interpretarError } from '../errores'
import { useTeleconsultas, useUsuarioActual } from '../hooks'
import { permisosTele } from '../permisos'
import { rutaSala } from '../rutas'
import { etiquetaEstado, formatoFecha, tonoEstado } from '../utils'

const ESTADOS = ['CONFIRMADA', 'EN_ATENCION', 'ATENDIDA', 'PENDIENTE', 'CANCELADA'] as const

export default function TeleconsultaPage() {
  const usuario = useUsuarioActual()
  const [estado, setEstado] = useState('')
  const [pagina, setPagina] = useState(1)
  const permisos = permisosTele(usuario.data?.rol)
  const lista = useTeleconsultas({ estado, page: pagina })

  if (usuario.isLoading) return <Cargando texto="Cargando…" />
  if (usuario.isError || !usuario.data) return <BloqueError error={interpretarError(usuario.error)} testId="ERR_TELECONSULTA_004" />
  if (!permisos.verSala) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="AVISO_SIN_PERMISO_TELECONSULTA_004">Su rol no tiene acceso a Teleconsulta.</Aviso>
      </div>
    )
  }

  const filas = lista.data?.results ?? []

  return (
    <div data-testid="GUI-TELECONSULTA_LISTA_001" className="space-y-4 p-4">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Teleconsulta</h1>
        <p className="text-sm text-slate-500">Citas virtuales. Abra la sala desde 15 minutos antes de la hora de inicio.</p>
      </header>

      <section aria-label="Filtros" className="flex flex-wrap items-end gap-3 rounded-md border border-slate-200 bg-white p-3">
        <label className="text-xs text-slate-600">
          Estado de la cita
          <select
            data-testid="SEL_FILTRO_ESTADO_004"
            className={claseInput}
            value={estado}
            onChange={(e) => {
              setEstado(e.target.value)
              setPagina(1)
            }}
          >
            <option value="">Todos</option>
            {ESTADOS.map((e) => (
              <option key={e} value={e}>{etiquetaEstado(e)}</option>
            ))}
          </select>
        </label>
        <Boton
          data-testid="BTN_LIMPIAR_FILTROS_LISTA_004"
          onClick={() => {
            setEstado('')
            setPagina(1)
          }}
        >
          Limpiar filtros
        </Boton>
      </section>

      {lista.isError && <BloqueError error={interpretarError(lista.error)} testId="ERR_LISTA_TELECONSULTAS_004" />}
      {lista.isSuccess && lista.data.count > 0 && filas.length === 0 && (
        <Alerta tono="info">No hay más resultados en esta página.</Alerta>
      )}

      <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
        <table data-testid="TBL_TELECONSULTAS_004" className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Código</th>
              <th>Fecha</th>
              <th>Hora</th>
              <th>Paciente</th>
              <th>Especialista</th>
              <th>Estado</th>
              <th className="px-3 text-right">Acción</th>
            </tr>
          </thead>
          <tbody>
            {lista.isLoading && (
              <tr>
                <td colSpan={7} className="p-4"><Cargando texto="Cargando teleconsultas…" /></td>
              </tr>
            )}
            {lista.isSuccess && filas.length === 0 && (
              <tr>
                <td colSpan={7} data-testid="SIN_TELECONSULTAS_004" className="p-6 text-center text-slate-500">
                  No hay teleconsultas para los filtros seleccionados.
                </td>
              </tr>
            )}
            {filas.map((c) => (
              <tr key={c.id_cita} data-testid="FILA_TELECONSULTA_004" data-cita-id={c.id_cita} className="border-b border-slate-100">
                <td className="px-3 py-2 font-mono text-xs">{c.codigo_cita}</td>
                <td>{formatoFecha(c.fecha)}</td>
                <td>{c.hora_inicio ? c.hora_inicio.slice(0, 5) : '—'}</td>
                <td>{c.paciente}</td>
                <td>{c.especialista}</td>
                <td><Insignia tono={tonoEstado(c.estado_cita)}>{etiquetaEstado(c.estado_cita)}</Insignia></td>
                <td className="px-3 py-2 text-right">
                  {(c.estado_cita === 'CONFIRMADA' || c.estado_cita === 'EN_ATENCION' || c.estado_cita === 'ATENDIDA') && (
                    <Link
                      to={rutaSala(c.id_cita)}
                      data-testid="BTN_ABRIR_SALA_004"
                      className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md bg-teal-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2"
                    >
                      <Video className="h-4 w-4" aria-hidden="true" />
                      Abrir sala
                    </Link>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Paginador testId="PAG_TELECONSULTAS_004" pagina={pagina} total={lista.data?.count ?? 0} onCambiar={setPagina} cargando={lista.isFetching} />
    </div>
  )
}
