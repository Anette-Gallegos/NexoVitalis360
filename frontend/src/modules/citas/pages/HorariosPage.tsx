import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, Lock, Plus, Trash2, Unlock } from 'lucide-react'
import { interpretarError, type ErrorCitas } from '../errors'
import ModalConfirmacion from '../components/ModalConfirmacion'
import ModalGenerarHorarios from '../components/ModalGenerarHorarios'
import { Aviso, BloqueError, Boton, Cargando, claseInput } from '../components/ui'
import { useBloquearHorario, useEliminarHorario, useEspecialistas, useHorarios } from '../hooks'
import type { EstadoSlot, Horario } from '../types'
import { CLASE_SLOT, ETIQUETA_SLOT, formatoFechaCorta, formatoHora, hoyLima, lunesDe, sumarDias } from '../utils'

const ESTADOS: EstadoSlot[] = ['LIBRE', 'RESERVADO_TEMP', 'OCUPADO', 'BLOQUEADO']

export default function HorariosPage({ puedeGestionar, idEspecialistaPropio }: { puedeGestionar: boolean; idEspecialistaPropio?: string }) {
  const [idEspecialista, setIdEspecialista] = useState(idEspecialistaPropio ?? '')
  const [ancla, setAncla] = useState(hoyLima())
  const [generar, setGenerar] = useState(false)
  const [eliminar, setEliminar] = useState<Horario | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [errorAccion, setErrorAccion] = useState<ErrorCitas | null>(null)

  const lunes = lunesDe(ancla)
  const dias = useMemo(() => Array.from({ length: 7 }, (_, i) => sumarDias(lunes, i)), [lunes])

  const especialistas = useEspecialistas({ activo: true })
  const horarios = useHorarios(
    { especialista_id: idEspecialista, fecha_desde: lunes, fecha_hasta: sumarDias(lunes, 6), page_size: 100 },
    !!idEspecialista,
  )
  const bloquear = useBloquearHorario()
  const borrar = useEliminarHorario()

  useEffect(() => {
    if (!aviso) return undefined
    const t = setTimeout(() => setAviso(null), 7000)
    return () => clearTimeout(t)
  }, [aviso])

  // Si el usuario es el propio especialista (solo ve su fila), se preselecciona.
  useEffect(() => {
    if (!idEspecialista && especialistas.data?.length === 1) {
      setIdEspecialista(especialistas.data[0]?.id_especialista ?? '')
    }
  }, [especialistas.data, idEspecialista])

  const { filas, celdas, conteo } = useMemo(() => {
    const mapa = new Map<string, Horario>()
    const horas = new Map<string, string>()
    const cuenta: Record<EstadoSlot, number> = { LIBRE: 0, RESERVADO_TEMP: 0, OCUPADO: 0, BLOQUEADO: 0 }
    for (const h of horarios.data ?? []) {
      mapa.set(`${h.fecha}|${h.hora_inicio}`, h)
      horas.set(h.hora_inicio, h.hora_fin)
      cuenta[h.estado_slot] += 1
    }
    const ordenadas = [...horas.entries()].sort(([a], [b]) => a.localeCompare(b))
    return { filas: ordenadas, celdas: mapa, conteo: cuenta }
  }, [horarios.data])

  const alternarBloqueo = async (h: Horario) => {
    setErrorAccion(null)
    try {
      await bloquear.mutateAsync({ id: h.id_horario, bloquear: h.estado_slot === 'LIBRE' })
      setAviso(h.estado_slot === 'LIBRE' ? 'Franja bloqueada.' : 'Franja desbloqueada.')
    } catch (e) {
      setErrorAccion(interpretarError(e))
    }
  }

  return (
    <section data-testid="GUI-0010" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Especialista"
            data-testid="SEL_ESPECIALISTA_HOR_001"
            className={`${claseInput} w-72`}
            value={idEspecialista}
            onChange={(e) => setIdEspecialista(e.target.value)}
          >
            <option value="">Seleccione un especialista…</option>
            {(especialistas.data ?? []).map((e) => (
              <option key={e.id_especialista} value={e.id_especialista}>
                {e.nombre_completo} · {e.especialidad_nombre}
              </option>
            ))}
          </select>
          <Boton data-testid="BTN_SEMANA_ANTERIOR_001" aria-label="Semana anterior" onClick={() => setAncla(sumarDias(lunes, -7))}>
            <ChevronLeft className="h-4 w-4" />
          </Boton>
          <Boton data-testid="BTN_SEMANA_ACTUAL_001" onClick={() => setAncla(hoyLima())}>
            Hoy
          </Boton>
          <Boton data-testid="BTN_SEMANA_SIGUIENTE_001" aria-label="Semana siguiente" onClick={() => setAncla(sumarDias(lunes, 7))}>
            <ChevronRight className="h-4 w-4" />
          </Boton>
          <span className="text-sm font-medium capitalize text-slate-700">
            {formatoFechaCorta(lunes)} – {formatoFechaCorta(sumarDias(lunes, 6))}
          </span>
        </div>
        {puedeGestionar && (
          <Boton data-testid="BTN_GENERAR_HORARIOS_001" variante="primario" onClick={() => setGenerar(true)}>
            <Plus className="h-4 w-4" /> Generar horarios
          </Boton>
        )}
      </div>

      <ul data-testid="LEYENDA_SLOTS_001" className="flex flex-wrap gap-2">
        {ESTADOS.map((s) => (
          <li key={s} className={`rounded-full border px-2.5 py-0.5 text-xs ${CLASE_SLOT[s]}`}>
            {ETIQUETA_SLOT[s]}: {conteo[s]}
          </li>
        ))}
      </ul>

      {aviso && (
        <Aviso tipo="exito" testId="AVISO_HORARIOS_001">
          {aviso}
        </Aviso>
      )}
      <BloqueError error={errorAccion} testId="ERR_HORARIOS_ACCION_001" />
      {!idEspecialista && <p className="py-6 text-center text-sm text-slate-500">Seleccione un especialista para ver su matriz de horarios.</p>}
      {idEspecialista && horarios.isLoading && <Cargando texto="Cargando horarios…" />}
      {horarios.isError && <BloqueError error={interpretarError(horarios.error)} testId="ERR_HORARIOS_001" />}

      {idEspecialista && horarios.data && (
        <div className="overflow-x-auto rounded-md border border-slate-200">
          <table data-testid="MATRIZ_HORARIOS_001" className="min-w-full border-collapse text-xs">
            <thead className="bg-slate-50">
              <tr>
                <th className="w-24 border-b border-slate-200 px-2 py-2 text-left text-slate-500">Hora</th>
                {dias.map((d) => (
                  <th key={d} className="border-b border-l border-slate-200 px-2 py-2 capitalize text-slate-600">
                    {formatoFechaCorta(d)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filas.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-3 py-6 text-center text-sm text-slate-500">
                    Sin franjas esta semana. {puedeGestionar ? 'Use “Generar horarios”.' : ''}
                  </td>
                </tr>
              )}
              {filas.map(([ini, fin]) => (
                <tr key={ini}>
                  <th className="whitespace-nowrap border-t border-slate-200 px-2 py-1.5 text-left font-medium text-slate-600">
                    {formatoHora(ini)}–{formatoHora(fin)}
                  </th>
                  {dias.map((d) => {
                    const h = celdas.get(`${d}|${ini}`)
                    if (!h) return <td key={d} className="border-l border-t border-slate-200 bg-slate-50/50" />
                    return (
                      <td key={d} className="border-l border-t border-slate-200 p-1">
                        <div
                          data-testid={`SLOT_${h.id_horario}`}
                          data-estado={h.estado_slot}
                          title={h.estado_slot === 'OCUPADO' ? 'Ocupado por una cita: cancélela o reprográmela para liberar la franja' : undefined}
                          className={`flex items-center justify-between gap-1 rounded border px-1.5 py-1 ${CLASE_SLOT[h.estado_slot]}`}
                        >
                          <span className="truncate">{ETIQUETA_SLOT[h.estado_slot]}</span>
                          {puedeGestionar && h.estado_slot === 'LIBRE' && (
                            <span className="flex gap-0.5">
                              <button
                                type="button"
                                aria-label="Bloquear franja"
                                data-testid={`BTN_BLOQUEAR_${h.id_horario}`}
                                className="rounded p-0.5 hover:bg-white/60"
                                onClick={() => void alternarBloqueo(h)}
                              >
                                <Lock className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                aria-label="Eliminar franja"
                                data-testid={`BTN_ELIMINAR_${h.id_horario}`}
                                className="rounded p-0.5 hover:bg-white/60"
                                onClick={() => setEliminar(h)}
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </span>
                          )}
                          {puedeGestionar && h.estado_slot === 'BLOQUEADO' && (
                            <button
                              type="button"
                              aria-label="Desbloquear franja"
                              data-testid={`BTN_DESBLOQUEAR_${h.id_horario}`}
                              className="rounded p-0.5 hover:bg-white/60"
                              onClick={() => void alternarBloqueo(h)}
                            >
                              <Unlock className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {generar && (
        <ModalGenerarHorarios
          idEspecialistaInicial={idEspecialista}
          onClose={() => setGenerar(false)}
          onGenerado={(m) => {
            setGenerar(false)
            setAviso(m)
          }}
        />
      )}
      {eliminar && (
        <ModalConfirmacion
          testId="MDL_ELIMINAR_HORARIO_001"
          titulo="Eliminar franja libre"
          mensaje={`Se eliminará (baja lógica) la franja del ${eliminar.fecha} de ${formatoHora(eliminar.hora_inicio)} a ${formatoHora(eliminar.hora_fin)}.`}
          textoConfirmar="Eliminar"
          peligro
          onClose={() => setEliminar(null)}
          onConfirmar={async () => {
            await borrar.mutateAsync(eliminar.id_horario)
            setEliminar(null)
            setAviso('Franja eliminada.')
          }}
        />
      )}
    </section>
  )
}