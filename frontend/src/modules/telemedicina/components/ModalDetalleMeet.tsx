import { Boton } from '../../citas/components/ui'
import type { DetalleSala } from '../types'
import { formatoFechaHora } from '../utils'
import CampoCopiable from './CampoCopiable'
import { Insignia, Modal } from './ui'

interface Props {
  detalle: DetalleSala
  esFamilia: boolean
  onClose: () => void
}

function Fila({ etiqueta, children }: { etiqueta: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-slate-100 py-2 text-sm">
      <dt className="text-slate-500">{etiqueta}</dt>
      <dd className="text-right font-medium text-slate-900">{children}</dd>
    </div>
  )
}

/** MDL_DETALLE_MEET_001: datos técnicos de la sala y tiempos reales de la sesión. */
export default function ModalDetalleMeet({ detalle, esFamilia, onClose }: Props) {
  const { sala } = detalle
  const tono = sala.estado_aprovisionamiento === 'LISTO' ? 'exito' : sala.estado_aprovisionamiento === 'FALLIDO' ? 'peligro' : 'aviso'
  const oculto = detalle.bloqueos.alerta_roja ? 'Bloqueado' : 'No disponible'

  return (
    <Modal titulo="Detalle de la sala virtual" onClose={onClose} testId="MDL_DETALLE_MEET_001">
      <div className="space-y-4">
        <dl>
          <Fila etiqueta="Cita">{detalle.codigo_cita}</Fila>
          <Fila etiqueta="Estado de la sala">
            <Insignia tono={tono}>{sala.estado_aprovisionamiento ?? 'Sin aprovisionar'}</Insignia>
          </Fila>
          <Fila etiqueta="Inicio real">{formatoFechaHora(sala.inicio_real)}</Fila>
          <Fila etiqueta="Fin real">{formatoFechaHora(sala.fin_real)}</Fila>
          <Fila etiqueta="Duración efectiva">{sala.duracion_min !== null ? `${sala.duracion_min} min` : '—'}</Fila>
          {!esFamilia && <Fila etiqueta="Enlaces regenerados">{sala.regenerado_veces}</Fila>}
        </dl>

        <CampoCopiable etiqueta="Enlace de la sala" valor={sala.url_enlace_meet} testId="FLD_URL_MEET_004" textoVacio={oculto} monoespaciado={false} />
        <div className="grid gap-3 sm:grid-cols-2">
          <CampoCopiable etiqueta="Código de sala" valor={sala.codigo_sala} testId="FLD_CODIGO_SALA_DETALLE_004" textoVacio={oculto} />
          <CampoCopiable etiqueta="PIN de acceso" valor={sala.pin_acceso} testId="FLD_PIN_ACCESO_DETALLE_004" textoVacio={oculto} />
        </div>
        {!esFamilia && (
          <div>
            <CampoCopiable
              etiqueta="Enlace de acceso para el apoderado"
              valor={detalle.enlace_acceso_apoderado}
              testId="FLD_ENLACE_APODERADO_004"
              textoVacio={oculto}
              monoespaciado={false}
            />
            <p className="mt-1 text-xs text-slate-500">
              Enlace personal con firma. Solo abre la sala dentro de la ventana horaria y se invalida al regenerar el enlace.
            </p>
          </div>
        )}

        <div className="flex justify-end">
          <Boton data-testid="BTN_CERRAR_DETALLE_MEET_004" onClick={onClose}>
            Cerrar
          </Boton>
        </div>
      </div>
    </Modal>
  )
}
