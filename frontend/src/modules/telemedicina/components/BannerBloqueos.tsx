import type { BloqueosSala, SalaInfo } from '../types'
import { Alerta } from './ui'

interface Props {
  bloqueos: BloqueosSala
  sala: SalaInfo
  esVirtual: boolean
  /** Texto para staff; el apoderado recibe mensajes sin detalle clínico. */
  esFamilia: boolean
}

export default function BannerBloqueos({ bloqueos, sala, esVirtual, esFamilia }: Props) {
  return (
    <div className="space-y-2" data-testid="BLOQUEOS_SALA_004">
      {!esVirtual && (
        <Alerta tono="aviso" testId="AVISO_NO_VIRTUAL_004">
          Esta cita no es de modalidad virtual: no tiene sala de teleconsulta.
        </Alerta>
      )}
      {bloqueos.alerta_roja && (
        <Alerta tono="peligro" testId="ALERTA_ROJA_BANNER_004" titulo="Teleconsulta bloqueada">
          {esFamilia
            ? 'Esta atención no puede realizarse por videollamada. Comuníquese con el centro para coordinar la atención presencial.'
            : 'El paciente tiene Alerta Roja activa. La atención debe ser presencial; la sala virtual y su enlace están bloqueados.'}
        </Alerta>
      )}
      {bloqueos.sin_consentimiento && (
        <Alerta tono="aviso" testId="AVISO_SIN_CONSENTIMIENTO_004" titulo="Falta el consentimiento">
          {esFamilia
            ? 'Falta firmar el consentimiento de teleconsulta. Comuníquese con el centro.'
            : 'No hay un consentimiento TELECONSULTA o GENERAL firmado y vigente. Regístrelo en Pacientes antes de iniciar la sesión.'}
        </Alerta>
      )}
      {esVirtual && sala.estado_aprovisionamiento === 'PENDIENTE' && !bloqueos.alerta_roja && (
        <Alerta tono="info" testId="AVISO_SALA_PENDIENTE_004">
          La sala se está aprovisionando con el proveedor de videollamadas. Se reintenta automáticamente; esta pantalla se actualiza sola.
        </Alerta>
      )}
      {esVirtual && sala.estado_aprovisionamiento === 'FALLIDO' && !bloqueos.alerta_roja && (
        <Alerta tono="peligro" testId="AVISO_SALA_FALLIDA_004" titulo="No se pudo crear la sala">
          Se agotaron los reintentos automáticos. {esFamilia ? 'Comuníquese con el centro.' : 'Use «Reintentar aprovisionamiento».'}
        </Alerta>
      )}
    </div>
  )
}
