import { useState } from 'react'
import { interpretarError, type ErrorCitas } from '../errors'
import { useTransicionarEstado } from '../hooks'
import { motivoSchema } from '../schemas'
import type { CitaLista, EstadoCita } from '../types'
import { ETIQUETA_ESTADO } from '../utils'
import { Aviso, BloqueError, Boton, Campo, Modal, claseInput } from './ui'

const NOTA: Partial<Record<EstadoCita, string>> = {
  CONFIRMADA: 'Se notificará al apoderado y se programará el recordatorio 24 h antes.',
  CANCELADA: 'La franja volverá a quedar libre y se anularán los recordatorios pendientes. No se puede deshacer.',
  EN_ATENCION: 'Se habilitará la apertura de la evolución clínica de la sesión.',
  ATENDIDA: 'Si la cita usa un paquete, se descontará una sesión y quedará elegible para liquidación. No se puede deshacer.',
  NO_ASISTIO: 'Se registrará la inasistencia. No se puede deshacer.',
}

interface Props {
  cita: CitaLista
  estadoNuevo: EstadoCita
  onClose: () => void
  onHecho: (mensaje: string) => void
}

export default function ModalCambioEstado({ cita, estadoNuevo, onClose, onHecho }: Props) {
  const [motivo, setMotivo] = useState('')
  const [errorCampo, setErrorCampo] = useState<string | undefined>()
  const [error, setError] = useState<ErrorCitas | null>(null)
  const transicionar = useTransicionarEstado()
  const obligatorio = estadoNuevo === 'CANCELADA'

  const confirmar = async () => {
    const r = motivoSchema(obligatorio).safeParse(motivo)
    if (!r.success) {
      setErrorCampo(r.error.issues[0]?.message)
      return
    }
    setErrorCampo(undefined)
    setError(null)
    try {
      await transicionar.mutateAsync({ id: cita.id_cita, estado: estadoNuevo, motivo: r.data })
      onHecho(`Cita ${cita.codigo_cita}: ${ETIQUETA_ESTADO[cita.estado_cita]} → ${ETIQUETA_ESTADO[estadoNuevo]}.`)
    } catch (e) {
      setError(interpretarError(e))
    }
  }

  return (
    <Modal
      titulo={`${ETIQUETA_ESTADO[cita.estado_cita]} → ${ETIQUETA_ESTADO[estadoNuevo]}`}
      testId="MDL_CAMBIO_ESTADO_001"
      onClose={onClose}
      ancho="max-w-lg"
      pie={
        <>
          <Boton data-testid="BTN_CANCELAR_ESTADO_001" onClick={onClose} disabled={transicionar.isPending}>
            Volver
          </Boton>
          <Boton
            data-testid="BTN_CONFIRMAR_ESTADO_001"
            variante={estadoNuevo === 'CANCELADA' || estadoNuevo === 'NO_ASISTIO' ? 'peligro' : 'primario'}
            cargando={transicionar.isPending}
            onClick={confirmar}
          >
            Confirmar
          </Boton>
        </>
      }
    >
      <p className="text-sm text-slate-700">
        {cita.paciente_nombre} · {cita.especialista_nombre} · {cita.fecha} {cita.hora_inicio.slice(0, 5)}
      </p>
      {NOTA[estadoNuevo] && <Aviso tipo={estadoNuevo === 'CONFIRMADA' || estadoNuevo === 'EN_ATENCION' ? 'info' : 'alerta'}>{NOTA[estadoNuevo]}</Aviso>}
      <Campo etiqueta={obligatorio ? 'Motivo (obligatorio)' : 'Motivo (opcional)'} error={errorCampo}>
        <textarea
          rows={3}
          data-testid="FLD_MOTIVO_CAMBIO_001"
          className={claseInput}
          value={motivo}
          onChange={(e) => setMotivo(e.target.value)}
        />
      </Campo>
      <BloqueError error={error} testId="ERR_ESTADO_001" />
    </Modal>
  )
}