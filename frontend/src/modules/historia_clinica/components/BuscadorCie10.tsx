import { useState } from 'react'
import { Plus, Search } from 'lucide-react'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useCatalogoCie10 } from '../hooks'
import type { CuerpoDiagnostico, ResultadoCie10, TipoDiagnostico } from '../types'
import { useDebounce } from '../utils'
import { BloqueErrorHC, Boton, claseInput } from './ui'

const RE_CODIGO = /^[A-Za-z]\d{2}(\.[0-9A-Za-z]{1,4})?$/

interface Props {
  onAgregar: (d: CuerpoDiagnostico) => Promise<unknown>
  codigosExistentes: string[]
  deshabilitado?: boolean
}

/** CMP_BUSCADOR_CIE10_001: autocomplete del catálogo + selector de tipo de diagnóstico. */
export default function BuscadorCie10({ onAgregar, codigosExistentes, deshabilitado = false }: Props) {
  const [q, setQ] = useState('')
  const [tipo, setTipo] = useState<TipoDiagnostico>('PRESUNTIVO')
  const [descManual, setDescManual] = useState('')
  const [enCurso, setEnCurso] = useState(false)
  const [error, setError] = useState<ErrorHC | null>(null)
  const qDeb = useDebounce(q.trim(), 300)
  const { data: resultados = [], isFetching } = useCatalogoCie10(qDeb)

  const agregar = async (cuerpo: CuerpoDiagnostico) => {
    setEnCurso(true)
    setError(null)
    try {
      await onAgregar(cuerpo)
      setQ('')
      setDescManual('')
    } catch (e) {
      setError(interpretarErrorHC(e))
    } finally {
      setEnCurso(false)
    }
  }

  const elegir = (r: ResultadoCie10) =>
    agregar({ codigo_cie10: r.codigo, descripcion_cie10: r.descripcion, tipo_diagnostico: tipo, sistema_codificacion: r.sistema })

  const sinResultados = qDeb.length >= 2 && !isFetching && resultados.length === 0
  const puedeManual = sinResultados && RE_CODIGO.test(qDeb)

  return (
    <div data-testid="CMP_BUSCADOR_CIE10_001" className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <div className="relative min-w-[16rem] flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
          <input
            data-testid="FLD_BUSCAR_CIE10_001"
            type="search"
            role="combobox"
            aria-expanded={resultados.length > 0}
            aria-controls="lista-cie10"
            autoComplete="off"
            disabled={deshabilitado || enCurso}
            placeholder="Buscar por código o nombre (ej. F84 o autismo)"
            className={`${claseInput} pl-8`}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              const primero = resultados[0]
              if (e.key === 'Enter' && primero) {
                e.preventDefault()
                void elegir(primero)
              }
            }}
          />
        </div>
        <select
          data-testid="SEL_TIPO_DIAGNOSTICO_003"
          aria-label="Tipo de diagnóstico"
          className={`${claseInput} w-40`}
          value={tipo}
          disabled={deshabilitado || enCurso}
          onChange={(e) => setTipo(e.target.value as TipoDiagnostico)}
        >
          <option value="PRESUNTIVO">Presuntivo</option>
          <option value="DEFINITIVO">Definitivo</option>
          <option value="REPETIDO">Repetido</option>
        </select>
      </div>

      {resultados.length > 0 && (
        <ul id="lista-cie10" role="listbox" data-testid="LST_RESULTADOS_CIE10_001" className="max-h-48 divide-y divide-slate-100 overflow-auto rounded-md border border-slate-200 bg-white text-sm">
          {resultados.map((r) => {
            const yaEsta = codigosExistentes.includes(r.codigo)
            return (
              <li key={r.codigo} role="option" aria-selected={false}>
                <button
                  type="button"
                  data-testid={`OPC_CIE10_${r.codigo}`}
                  disabled={yaEsta || enCurso || deshabilitado}
                  onClick={() => void elegir(r)}
                  className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span className="w-16 shrink-0 font-mono font-semibold text-teal-700">{r.codigo}</span>
                  <span className="flex-1 text-slate-700">{r.descripcion}</span>
                  {yaEsta ? <span className="text-xs text-slate-500">Ya asignado</span> : <Plus className="h-4 w-4 text-slate-400" />}
                </button>
              </li>
            )
          })}
        </ul>
      )}

      {puedeManual && (
        <div data-testid="BLQ_CIE10_MANUAL_001" className="flex flex-wrap items-end gap-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-sm">
          <p className="w-full text-amber-900">
            El código <strong>{qDeb.toUpperCase()}</strong> no está en el catálogo. Puede registrarlo indicando su descripción.
          </p>
          <input
            data-testid="FLD_CIE10_DESC_MANUAL_001"
            className={`${claseInput} flex-1`}
            placeholder="Descripción del diagnóstico"
            value={descManual}
            onChange={(e) => setDescManual(e.target.value)}
          />
          <Boton
            data-testid="BTN_CIE10_AGREGAR_MANUAL_001"
            variante="primario"
            cargando={enCurso}
            disabled={descManual.trim().length < 3}
            onClick={() =>
              void agregar({ codigo_cie10: qDeb.toUpperCase(), descripcion_cie10: descManual.trim(), tipo_diagnostico: tipo, sistema_codificacion: 'CIE10' })
            }
          >
            Agregar
          </Boton>
        </div>
      )}
      {sinResultados && !puedeManual && <p className="text-xs text-slate-500">Sin resultados para “{qDeb}”.</p>}
      <BloqueErrorHC error={error} testId="ERR_CIE10_001" />
    </div>
  )
}
