import { useMemo } from 'react'
import { History, RefreshCw } from 'lucide-react'
import { puedeReprogramar, transicionesPermitidas } from '../permisos'
import type { CitaLista, EstadoCita } from '../types'
import { inicioCitaMs } from '../utils'
import { Boton } from './ui'

export type AccionCita = 'DETALLE' | 'REPROGRAMAR' | EstadoCita

const ETIQUETA_ACCION: Partial<Record<EstadoCita, string>> = {
  PENDIENTE: 'Marcar pendiente',
  CONFIRMADA: 'Confirmar',
  EN_ATENCION: 'Iniciar atención',
  ATENDIDA: 'Marcar atendida',
  CANCELADA: 'Cancelar',
  NO_ASISTIO: 'No asistió',
}

interface Props {
  cita: CitaLista
  rol: string
  onAccion: (accion: AccionCita) => void
  ocultarDetalle?: boolean
}

/** Botones derivados de la máquina de 8 estados y del rol (GUI-AGENDA_ESPECIALISTA_001). */
export default function AccionesCita({ cita, rol, onAccion, ocultarDetalle = false }: Props) {
  const permitidas = useMemo(() => transicionesPermitidas(rol, cita.estado_cita), [rol, cita.estado_cita])
  const reprogramable = puedeReprogramar(rol, cita.estado_cita)
  const yaInicio = inicioCitaMs(cita.fecha, cita.hora_inicio) <= Date.now()

  return (
    <div className="flex flex-wrap gap-1.5" data-testid={`ACCIONES_${cita.id_cita}`}>
      {!ocultarDetalle && (
        <Boton data-testid={`BTN_DETALLE_${cita.id_cita}`} onClick={() => onAccion('DETALLE')}>
          <History className="h-3.5 w-3.5" /> Detalle
        </Boton>
      )}
      {permitidas.map((estado) => {
        const bloqueada = estado === 'NO_ASISTIO' && !yaInicio
        return (
          <Boton
            key={estado}
            data-testid={`BTN_ACCION_${estado}_${cita.id_cita}`}
            variante={estado === 'CANCELADA' || estado === 'NO_ASISTIO' ? 'peligro' : 'primario'}
            disabled={bloqueada}
            title={bloqueada ? 'Solo después de la hora de la cita' : undefined}
            onClick={() => onAccion(estado)}
          >
            {ETIQUETA_ACCION[estado] ?? estado}
          </Boton>
        )
      })}
      {reprogramable && (
        <Boton data-testid={`BTN_REPROGRAMAR_${cita.id_cita}`} onClick={() => onAccion('REPROGRAMAR')}>
          <RefreshCw className="h-3.5 w-3.5" /> Reprogramar
        </Boton>
      )}
    </div>
  )
}