import { useState } from 'react'
import { Search } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Aviso, Cargando } from '@/modules/citas/components/ui'
import { claseInput, Boton } from '../components/ui'
import { useBuscarPacientes, useContextoUsuario } from '../hooks'
import { rutaExpediente } from '../rutas'
import { useDebounce } from '../utils'

/** GUI-0004: buscador de expediente por paciente (DNI o nombre). */
export default function HistoriaClinicaPage() {
  const navigate = useNavigate()
  const ctx = useContextoUsuario()
  const [termino, setTermino] = useState('')
  const q = useDebounce(termino.trim(), 350)
  const { data = [], isFetching, isError } = useBuscarPacientes(q)

  if (ctx.cargando) return <Cargando />
  if (!ctx.permisos.puedeAcceder) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="MSG_SIN_ACCESO_HC_001">Su rol no tiene acceso a la Historia Clínica.</Aviso>
      </div>
    )
  }

  return (
    <div data-testid="GUI-0004" className="space-y-4 p-4">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Historia Clínica</h1>
        <p className="text-sm text-slate-500">Busque al paciente por DNI o nombre para abrir su expediente.</p>
      </header>

      <div className="relative max-w-xl">
        <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
        <input
          data-testid="FLD_BUSCAR_PACIENTE_001"
          type="search"
          autoFocus
          placeholder="DNI o nombre del paciente (mín. 3 caracteres)"
          className={`${claseInput} pl-8`}
          value={termino}
          onChange={(e) => setTermino(e.target.value)}
        />
      </div>

      {isFetching && <Cargando texto="Buscando…" />}
      {isError && <Aviso tipo="alerta" testId="ERR_BUSCAR_PACIENTE_001">No se pudo realizar la búsqueda.</Aviso>}
      {q.length >= 3 && !isFetching && !isError && data.length === 0 && (
        <p data-testid="MSG_SIN_RESULTADOS_001" className="text-sm text-slate-500">No se encontraron pacientes para “{q}”.</p>
      )}

      {data.length > 0 && (
        <div className="overflow-x-auto rounded-md border border-slate-200">
          <table data-testid="TBL_BUSCAR_PACIENTE_001" className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Paciente</th>
                <th className="px-3 py-2">Documento</th>
                <th className="px-3 py-2">Edad</th>
                <th className="px-3 py-2 text-right">Acción</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.slice(0, 25).map((p) => (
                <tr key={p.id_paciente} data-testid={`FILA_PACIENTE_${p.id_paciente.slice(0, 8)}`}>
                  <td className="px-3 py-2 font-medium text-slate-800">{p.nombre_completo}</td>
                  <td className="px-3 py-2">{p.nro_documento || '—'}</td>
                  <td className="px-3 py-2">{p.edad || '—'}</td>
                  <td className="px-3 py-2 text-right">
                    <Boton data-testid={`BTN_ABRIR_EXPEDIENTE_${p.id_paciente.slice(0, 8)}`} variante="primario" onClick={() => navigate(rutaExpediente(p.id_paciente))}>
                      Abrir expediente
                    </Boton>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
