import { FileHeart } from 'lucide-react'
import { Link } from 'react-router-dom'
import { rutaExpediente } from '../rutas'

/**
 * Acceso directo desde una cita en atención al expediente (abre con ?cita=<id> para iniciar/continuar la evolución).
 * Uso: <BotonAbrirHistoria pacienteId={cita.id_paciente} citaId={cita.id_cita} />
 */
export default function BotonAbrirHistoria({ pacienteId, citaId, className = '' }: { pacienteId: string; citaId?: string; className?: string }) {
  return (
    <Link
      to={rutaExpediente(pacienteId, citaId)}
      data-testid="BTN_ABRIR_HISTORIA_CLINICA_001"
      className={`inline-flex items-center gap-1.5 rounded-md bg-teal-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-teal-700 ${className}`}
    >
      <FileHeart className="h-4 w-4" /> Historia clínica
    </Link>
  )
}
