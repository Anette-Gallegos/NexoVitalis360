import { Video } from 'lucide-react'
import { Link } from 'react-router-dom'
import { rutaSala } from '../rutas'

interface Props {
  citaId: string
  /** Si se informan, el botón solo aparece para citas virtuales confirmadas o en atención. */
  modalidad?: string
  estado?: string
}

/**
 * Acceso directo a la sala desde otras pantallas. Para PKG-02, en `ModalDetalleCita`:
 *   <BotonAbrirSala citaId={cita.id_cita} modalidad={cita.modalidad} estado={cita.estado_cita} />
 */
export default function BotonAbrirSala({ citaId, modalidad, estado }: Props) {
  if (modalidad && modalidad !== 'VIRTUAL') return null
  if (estado && estado !== 'CONFIRMADA' && estado !== 'EN_ATENCION') return null
  return (
    <Link
      to={rutaSala(citaId)}
      data-testid="BTN_ABRIR_SALA_004"
      className="inline-flex min-h-[40px] items-center gap-2 rounded-md bg-teal-600 px-3 py-2 text-sm font-medium text-white hover:bg-teal-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2"
    >
      <Video className="h-4 w-4" aria-hidden="true" />
      Abrir sala de teleconsulta
    </Link>
  )
}
