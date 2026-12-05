import { useState } from 'react'
import { Search, UserRound } from 'lucide-react'
import { interpretarError } from '../errors'
import { useBuscarPacientes, useDebounced } from '../hooks'
import type { PacienteOpcion } from '../types'
import { Boton, claseInput } from './ui'

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

interface Props {
  valor: PacienteOpcion | null
  onChange: (p: PacienteOpcion | null) => void
  error?: string
}

/** SEL_PACIENTE_002: autocomplete por DNI/nombre. El semáforo PKG-01 se muestra en PanelSemaforo. */
export default function SelectorPaciente({ valor, onChange, error }: Props) {
  const [texto, setTexto] = useState('')
  const [abierto, setAbierto] = useState(false)
  const q = useDebounced(texto.trim(), 350)
  const esUuid = UUID_RE.test(q)
  const busqueda = useBuscarPacientes(q, q.length >= 2 && !esUuid)

  if (valor) {
    return (
      <div
        data-testid="SEL_PACIENTE_002"
        className="flex items-center justify-between rounded-md border border-slate-300 bg-slate-50 px-3 py-2"
      >
        <span className="flex items-center gap-2 text-sm">
          <UserRound className="h-4 w-4 text-slate-500" />
          <span className="font-medium text-slate-900">{valor.nombre}</span>
          {valor.documento && <span className="text-slate-500">· {valor.documento}</span>}
        </span>
        <Boton variante="fantasma" data-testid="BTN_CAMBIAR_PACIENTE_002" onClick={() => onChange(null)}>
          Cambiar
        </Boton>
      </div>
    )
  }

  const resultados = busqueda.data ?? []
  return (
    <div className="relative" data-testid="SEL_PACIENTE_002">
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
        <input
          type="text"
          data-testid="FLD_BUSCAR_PACIENTE_002"
          className={`${claseInput} pl-9`}
          placeholder="Buscar por DNI o nombre (o pegue el ID del paciente)"
          value={texto}
          onChange={(e) => {
            setTexto(e.target.value)
            setAbierto(true)
          }}
          onFocus={() => setAbierto(true)}
          autoComplete="off"
        />
      </div>
      {error && (
        <span role="alert" className="mt-1 block text-xs text-rose-600">
          {error}
        </span>
      )}
      {abierto && q.length >= 2 && (
        <ul
          role="listbox"
          data-testid="LST_PACIENTES_002"
          className="absolute z-10 mt-1 max-h-56 w-full overflow-auto rounded-md border border-slate-200 bg-white shadow-lg"
        >
          {esUuid && (
            <li>
              <button
                type="button"
                className="w-full px-3 py-2 text-left text-sm hover:bg-sky-50"
                onClick={() => {
                  onChange({ id_paciente: q, nombre: `Paciente ${q.slice(0, 8)}…`, documento: '' })
                  setAbierto(false)
                }}
              >
                Usar paciente con ID <span className="font-mono text-xs">{q}</span>
              </button>
            </li>
          )}
          {busqueda.isFetching && <li className="px-3 py-2 text-sm text-slate-500">Buscando…</li>}
          {busqueda.isError && (
            <li className="px-3 py-2 text-xs text-rose-600" data-testid="ERR_BUSCAR_PACIENTE_002">
              {interpretarError(busqueda.error).titulo} (verifique la ruta de pacientes en api.ts)
            </li>
          )}
          {!busqueda.isFetching && !busqueda.isError && !esUuid && resultados.length === 0 && (
            <li className="px-3 py-2 text-sm text-slate-500">Sin resultados</li>
          )}
          {resultados.map((p) => (
            <li key={p.id_paciente}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                data-testid={`OPC_PACIENTE_${p.id_paciente}`}
                className="w-full px-3 py-2 text-left text-sm hover:bg-sky-50"
                onClick={() => {
                  onChange(p)
                  setAbierto(false)
                  setTexto('')
                }}
              >
                <span className="font-medium">{p.nombre}</span>
                {p.documento && <span className="text-slate-500"> · {p.documento}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}