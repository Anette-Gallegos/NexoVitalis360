import { useMemo, useState } from 'react'
import { Download } from 'lucide-react'
import { Aviso, Cargando } from '@/modules/citas/components/ui'
import { descargarRecetaPdf } from '../api'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useAnularReceta, useEvolucionesTodas, useRecetasMultiples } from '../hooks'
import type { PermisosHC } from '../permisos'
import type { Evolucion, Receta } from '../types'
import { formatoFechaHora } from '../utils'
import { BloqueErrorHC, Boton, ModalMotivo } from './ui'

const MAX_SESIONES = 30

interface Props {
  pacienteId: string
  permisos: PermisosHC
  personaId: string | null
}

/**
 * Recetas e indicaciones del paciente. El backend lista por evolución, por lo que se consultan
 * las 30 sesiones más recientes (si hace falta ver más, conviene un endpoint por paciente).
 */
export default function PanelRecetas({ pacienteId, permisos, personaId }: Props) {
  const { data: evoluciones = [], isLoading } = useEvolucionesTodas(pacienteId)
  const recientes = useMemo(() => evoluciones.slice(0, MAX_SESIONES), [evoluciones])
  const consultas = useRecetasMultiples(recientes.map((e) => e.id_evolucion))
  const anular = useAnularReceta()
  const [error, setError] = useState<ErrorHC | null>(null)
  const [descargando, setDescargando] = useState<string | null>(null)
  const [aAnular, setAAnular] = useState<{ receta: Receta; evolucion: Evolucion } | null>(null)

  const filas = recientes
    .flatMap((evo, i) => (consultas[i]?.data ?? []).map((receta) => ({ receta, evo })))
    .sort((a, b) => b.receta.fecha_emision.localeCompare(a.receta.fecha_emision))

  const descargar = async (r: Receta) => {
    setError(null)
    setDescargando(r.id_receta)
    try {
      await descargarRecetaPdf(r.id_receta)
    } catch (e) {
      setError(interpretarErrorHC(e))
    } finally {
      setDescargando(null)
    }
  }

  if (isLoading || consultas.some((c) => c.isLoading)) return <Cargando texto="Cargando recetas…" />

  return (
    <div className="space-y-3">
      {evoluciones.length > MAX_SESIONES && (
        <Aviso tipo="info" testId="AVISO_RECETAS_LIMITE_001">Se muestran las recetas de las {MAX_SESIONES} sesiones más recientes.</Aviso>
      )}
      <BloqueErrorHC error={error} testId="ERR_RECETAS_001" />
      {filas.length === 0 ? (
        <p data-testid="MSG_SIN_RECETAS_001" className="py-6 text-center text-sm text-slate-500">Aún no se emitieron recetas ni indicaciones.</p>
      ) : (
        <div className="overflow-x-auto">
          <table data-testid="TBL_RECETAS_001" className="min-w-full text-sm">
            <thead className="border-b border-slate-200 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-2 py-2">Emitida</th>
                <th className="px-2 py-2">Sesión</th>
                <th className="px-2 py-2">Contenido</th>
                <th className="px-2 py-2">Estado</th>
                <th className="px-2 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filas.map(({ receta: r, evo }) => {
                const puedeAnular = permisos.esEspecialista && !r.anulada && evo.editable && (personaId ? evo.id_especialista === personaId : true)
                return (
                  <tr key={r.id_receta} data-testid={`FILA_RECETA_${r.id_receta.slice(0, 8)}`}>
                    <td className="px-2 py-2">{formatoFechaHora(r.fecha_emision)}</td>
                    <td className="px-2 py-2">
                      #{evo.nro_sesion_consecutivo} · {evo.especialidad.nombre}
                    </td>
                    <td className="max-w-md px-2 py-2 text-slate-600">
                      {r.contenido === 'COMPLETO' ? (
                        <>
                          {(r.medicamentos_posologia?.length ?? 0) > 0
                            ? `${r.medicamentos_posologia?.length} medicamento(s): ${r.medicamentos_posologia?.map((m) => m.nombre_generico).join(', ')}`
                            : 'Indicaciones terapéuticas'}
                        </>
                      ) : (
                        <span className="italic text-slate-400">Detalle restringido</span>
                      )}
                    </td>
                    <td className="px-2 py-2">
                      {r.anulada ? (
                        <span data-testid="BADGE_RECETA_ANULADA" className="rounded-full border border-red-300 bg-red-50 px-2 py-0.5 text-xs text-red-700">Anulada</span>
                      ) : (
                        <span className="rounded-full border border-green-300 bg-green-50 px-2 py-0.5 text-xs text-green-700">Vigente</span>
                      )}
                    </td>
                    <td className="space-x-2 px-2 py-2 text-right">
                      {!r.anulada && r.contenido !== 'RESUMEN_EJECUTIVO' && (
                        <Boton data-testid={`BTN_DESCARGAR_RECETA_${r.id_receta.slice(0, 8)}`} cargando={descargando === r.id_receta} onClick={() => void descargar(r)}>
                          <Download className="h-4 w-4" /> PDF
                        </Boton>
                      )}
                      {puedeAnular && (
                        <Boton data-testid={`BTN_ANULAR_RECETA_${r.id_receta.slice(0, 8)}`} variante="peligro" onClick={() => setAAnular({ receta: r, evolucion: evo })}>
                          Anular
                        </Boton>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {aAnular && (
        <ModalMotivo
          testId="MDL_ANULAR_RECETA_001"
          titulo="Anular receta"
          etiqueta="Motivo de la anulación"
          minimo={10}
          textoConfirmar="Anular receta"
          onConfirmar={async (motivo) => {
            await anular.mutateAsync({ recetaId: aAnular.receta.id_receta, evolucionId: aAnular.evolucion.id_evolucion, pacienteId, motivo })
            setAAnular(null)
          }}
          onClose={() => setAAnular(null)}
        />
      )}
    </div>
  )
}
