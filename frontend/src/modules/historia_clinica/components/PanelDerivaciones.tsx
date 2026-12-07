import { useState } from 'react'
import { Aviso, Cargando } from '@/modules/citas/components/ui'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useCambiarEstadoDerivacion, useCitasPaciente, useDerivaciones } from '../hooks'
import type { PermisosHC } from '../permisos'
import type { Derivacion, EstadoDerivacion } from '../types'
import { formatoFecha, formatoFechaCivil } from '../utils'
import { BloqueErrorHC, Boton, Campo, Modal, ModalConfirmacionHC, ModalMotivo, claseInput } from './ui'

const CLASE_ESTADO: Record<EstadoDerivacion, string> = {
  PENDIENTE: 'border-amber-300 bg-amber-50 text-amber-800',
  VALIDADA: 'border-blue-300 bg-blue-50 text-blue-800',
  ATENDIDA: 'border-green-300 bg-green-50 text-green-800',
  RECHAZADA: 'border-red-300 bg-red-50 text-red-800',
}

/** Modal para vincular la cita ejecutada al marcar una derivación como ATENDIDA. */
function ModalAtender({ derivacion, pacienteId, onClose }: { derivacion: Derivacion; pacienteId: string; onClose: () => void }) {
  const cambiar = useCambiarEstadoDerivacion()
  const { data: citas = [], isLoading } = useCitasPaciente(pacienteId)
  const [idCita, setIdCita] = useState('')
  const [error, setError] = useState<ErrorHC | null>(null)
  const candidatas = citas.filter((c) => c.estado_cita === 'EN_ATENCION' || c.estado_cita === 'ATENDIDA')

  const enviar = async () => {
    setError(null)
    try {
      await cambiar.mutateAsync({ derivacionId: derivacion.id_derivacion, pacienteId, cuerpo: { estado_validacion: 'ATENDIDA', id_cita: idCita.trim() } })
      onClose()
    } catch (e) {
      setError(interpretarErrorHC(e))
    }
  }

  return (
    <Modal
      titulo="Marcar derivación como atendida"
      testId="MDL_ATENDER_DERIVACION_001"
      onClose={() => {
        if (!cambiar.isPending) onClose()
      }}
      ancho="max-w-md"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_ATENDER_001" onClick={onClose} disabled={cambiar.isPending}>Cancelar</Boton>
          <Boton data-testid="BTN_CONFIRMAR_ATENDER_001" variante="primario" cargando={cambiar.isPending} disabled={idCita.trim() === ''} onClick={() => void enviar()}>
            Marcar atendida
          </Boton>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        Vincule la cita ejecutada de <strong>{derivacion.especialidad_destino.nombre}</strong> (debe estar EN_ATENCION o ATENDIDA).
      </p>
      {isLoading ? (
        <Cargando texto="Buscando citas del paciente…" />
      ) : candidatas.length > 0 ? (
        <Campo etiqueta="Cita ejecutada" requerido>
          <select data-testid="SEL_CITA_ATENCION_001" className={claseInput} value={idCita} onChange={(e) => setIdCita(e.target.value)}>
            <option value="">Seleccione…</option>
            {candidatas.map((c) => (
              <option key={c.id_cita} value={c.id_cita}>
                {c.codigo_cita || c.id_cita.slice(0, 8)} · {c.estado_cita}{c.fecha ? ` · ${formatoFechaCivil(c.fecha)}` : ''}
              </option>
            ))}
          </select>
        </Campo>
      ) : (
        <Campo etiqueta="ID de la cita ejecutada" requerido>
          <input data-testid="FLD_ID_CITA_ATENCION_001" className={claseInput} placeholder="UUID de la cita" value={idCita} onChange={(e) => setIdCita(e.target.value)} />
        </Campo>
      )}
      <BloqueErrorHC error={error} testId="ERR_ATENDER_001" />
    </Modal>
  )
}

type Accion = { tipo: 'VALIDAR' | 'RECHAZAR' | 'ATENDER'; derivacion: Derivacion }

export default function PanelDerivaciones({ pacienteId, permisos }: { pacienteId: string; permisos: PermisosHC }) {
  const { data = [], isLoading, isError } = useDerivaciones(pacienteId)
  const cambiar = useCambiarEstadoDerivacion()
  const [accion, setAccion] = useState<Accion | null>(null)

  if (isLoading) return <Cargando texto="Cargando derivaciones…" />
  if (isError) return <Aviso tipo="alerta" testId="ERR_DERIVACIONES_001">No se pudieron cargar las derivaciones.</Aviso>
  if (data.length === 0) return <p data-testid="MSG_SIN_DERIVACIONES_001" className="py-6 text-center text-sm text-slate-500">No hay derivaciones interdisciplinarias.</p>

  const puedeValidar = permisos.puedeGestionarDerivaciones
  const puedeResolver = permisos.puedeGestionarDerivaciones || permisos.esEspecialista

  return (
    <div className="space-y-3">
      <ul data-testid="LST_DERIVACIONES_001" className="space-y-3">
        {data.map((d) => (
          <li key={d.id_derivacion} data-testid={`ITM_DERIVACION_${d.id_derivacion.slice(0, 8)}`} className="rounded-md border border-slate-200 bg-white p-3 shadow-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-slate-800">→ {d.especialidad_destino.nombre}</span>
              <span className={`rounded-full border px-2 py-0.5 text-xs ${CLASE_ESTADO[d.estado_validacion]}`}>{d.estado_validacion}</span>
              <span className={`rounded-full border px-2 py-0.5 text-xs ${d.urgencia === 'PRIORITARIA' ? 'border-red-300 bg-red-50 text-red-700' : 'border-slate-200 bg-slate-50 text-slate-600'}`}>
                {d.urgencia === 'PRIORITARIA' ? 'Prioritaria' : 'Rutina'}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Emitida por {d.especialista_origen} · {formatoFecha(d.fecha_derivacion)}
              {d.fecha_resolucion && ` · Resuelta ${formatoFecha(d.fecha_resolucion)}`}
            </p>
            {d.motivo_derivacion && <p className="mt-2 text-sm text-slate-700">{d.motivo_derivacion}</p>}
            {d.motivo_rechazo && <p className="mt-1 text-sm text-red-700">Motivo del rechazo: {d.motivo_rechazo}</p>}
            <div className="mt-2 flex flex-wrap gap-2">
              {d.estado_validacion === 'PENDIENTE' && puedeValidar && (
                <>
                  <Boton data-testid={`BTN_VALIDAR_DERIVACION_${d.id_derivacion.slice(0, 8)}`} variante="primario" onClick={() => setAccion({ tipo: 'VALIDAR', derivacion: d })}>Validar</Boton>
                  <Boton data-testid={`BTN_RECHAZAR_DERIVACION_${d.id_derivacion.slice(0, 8)}`} variante="peligro" onClick={() => setAccion({ tipo: 'RECHAZAR', derivacion: d })}>Rechazar</Boton>
                </>
              )}
              {d.estado_validacion === 'VALIDADA' && puedeResolver && (
                <>
                  <Boton data-testid={`BTN_ATENDER_DERIVACION_${d.id_derivacion.slice(0, 8)}`} variante="primario" onClick={() => setAccion({ tipo: 'ATENDER', derivacion: d })}>Marcar atendida</Boton>
                  <Boton data-testid={`BTN_RECHAZAR_DERIVACION_${d.id_derivacion.slice(0, 8)}`} variante="peligro" onClick={() => setAccion({ tipo: 'RECHAZAR', derivacion: d })}>Rechazar</Boton>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>

      {accion?.tipo === 'VALIDAR' && (
        <ModalConfirmacionHC
          testId="MDL_VALIDAR_DERIVACION_001"
          titulo="Validar derivación"
          textoConfirmar="Validar"
          mensaje={`Se validará la derivación hacia ${accion.derivacion.especialidad_destino.nombre} para que pueda agendarse la cita.`}
          onConfirmar={async () => {
            await cambiar.mutateAsync({ derivacionId: accion.derivacion.id_derivacion, pacienteId, cuerpo: { estado_validacion: 'VALIDADA' } })
            setAccion(null)
          }}
          onClose={() => setAccion(null)}
        />
      )}
      {accion?.tipo === 'RECHAZAR' && (
        <ModalMotivo
          testId="MDL_RECHAZAR_DERIVACION_001"
          titulo="Rechazar derivación"
          etiqueta="Motivo del rechazo"
          minimo={5}
          textoConfirmar="Rechazar"
          onConfirmar={async (motivo) => {
            await cambiar.mutateAsync({ derivacionId: accion.derivacion.id_derivacion, pacienteId, cuerpo: { estado_validacion: 'RECHAZADA', motivo } })
            setAccion(null)
          }}
          onClose={() => setAccion(null)}
        />
      )}
      {accion?.tipo === 'ATENDER' && <ModalAtender derivacion={accion.derivacion} pacienteId={pacienteId} onClose={() => setAccion(null)} />}
    </div>
  )
}
