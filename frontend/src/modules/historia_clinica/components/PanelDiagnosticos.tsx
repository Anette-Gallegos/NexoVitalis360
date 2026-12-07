import { useMemo } from 'react'
import { Aviso, Cargando } from '@/modules/citas/components/ui'
import { useEvolucionesTodas } from '../hooks'
import type { Evolucion, TipoDiagnostico } from '../types'
import { formatoFechaCivil } from '../utils'

const NOVENTA_DIAS_MS = 90 * 24 * 3_600_000

interface Acumulado {
  codigo: string
  descripcion: string
  tipoUltimo: TipoDiagnostico
  sesiones: number
  ultima: string
}

function acumular(evoluciones: Evolucion[]): Acumulado[] {
  const mapa = new Map<string, Acumulado>()
  for (const e of evoluciones) {
    for (const d of e.diagnosticos ?? []) {
      const previo = mapa.get(d.codigo_cie10)
      if (!previo) {
        mapa.set(d.codigo_cie10, { codigo: d.codigo_cie10, descripcion: d.descripcion_cie10, tipoUltimo: d.tipo_diagnostico, sesiones: 1, ultima: e.fecha_atencion })
      } else {
        previo.sesiones += 1
        if (e.fecha_atencion >= previo.ultima) {
          previo.ultima = e.fecha_atencion
          previo.tipoUltimo = d.tipo_diagnostico
        }
      }
    }
  }
  return [...mapa.values()].sort((a, b) => b.ultima.localeCompare(a.ultima))
}

/** Diagnósticos acumulados: "Reciente" si aparece en los últimos 90 días, si no "Antecedente". */
export default function PanelDiagnosticos({ pacienteId }: { pacienteId: string }) {
  const { data, isLoading, isError } = useEvolucionesTodas(pacienteId)
  const filas = useMemo(() => acumular(data ?? []), [data])
  const ahora = Date.now()

  if (isLoading) return <Cargando texto="Consolidando diagnósticos…" />
  if (isError) return <Aviso tipo="alerta" testId="ERR_DIAGNOSTICOS_001">No se pudieron cargar los diagnósticos.</Aviso>
  if (filas.length === 0) return <p data-testid="MSG_SIN_DIAGNOSTICOS_001" className="py-6 text-center text-sm text-slate-500">Aún no hay diagnósticos registrados.</p>

  return (
    <div className="overflow-x-auto">
      <table data-testid="TBL_DIAGNOSTICOS_001" className="min-w-full text-sm">
        <thead className="border-b border-slate-200 text-left text-xs uppercase text-slate-500">
          <tr>
            <th className="px-2 py-2">Código</th>
            <th className="px-2 py-2">Diagnóstico</th>
            <th className="px-2 py-2">Último tipo</th>
            <th className="px-2 py-2">Sesiones</th>
            <th className="px-2 py-2">Última vez</th>
            <th className="px-2 py-2">Estado</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {filas.map((f) => {
            const [y, m, d] = f.ultima.split('-').map(Number)
            const reciente = ahora - new Date(y ?? 0, (m ?? 1) - 1, d ?? 1).getTime() <= NOVENTA_DIAS_MS
            return (
              <tr key={f.codigo} data-testid={`FILA_DIAG_ACUM_${f.codigo}`}>
                <td className="px-2 py-2 font-mono font-semibold text-teal-700">{f.codigo}</td>
                <td className="px-2 py-2 text-slate-700">{f.descripcion}</td>
                <td className="px-2 py-2">{f.tipoUltimo}</td>
                <td className="px-2 py-2">{f.sesiones}</td>
                <td className="px-2 py-2">{formatoFechaCivil(f.ultima)}</td>
                <td className="px-2 py-2">
                  <span className={`rounded-full border px-2 py-0.5 text-xs ${reciente ? 'border-teal-300 bg-teal-50 text-teal-800' : 'border-slate-300 bg-slate-50 text-slate-600'}`}>
                    {reciente ? 'Reciente' : 'Antecedente'}
                  </span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
