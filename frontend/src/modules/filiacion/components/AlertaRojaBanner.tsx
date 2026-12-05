import { ShieldAlert } from 'lucide-react'
import { etiquetaCondicion } from '../utils'

interface Props {
  /** Condiciones críticas del pre-triaje vigente (opcional, solo informativo). */
  condiciones?: string[]
}

/**
 * Banner rojo persistente de la cabecera del expediente. NO es descartable: no tiene botón de
 * cierre ni estado local. Desaparece únicamente cuando el backend deja de reportar alerta_roja.
 */
export default function AlertaRojaBanner({ condiciones = [] }: Props) {
  return (
    <div
      role="alert"
      aria-live="assertive"
      data-testid="BANNER-ALERTA_ROJA_001"
      className="sticky top-0 z-20 flex items-start gap-3 rounded-md border-2 border-red-700 bg-red-600 px-4 py-3 text-white shadow-md"
    >
      <ShieldAlert className="mt-0.5 h-6 w-6 shrink-0" aria-hidden="true" />
      <div className="text-sm leading-snug">
        <p className="text-base font-bold uppercase tracking-wide">Alerta roja activa</p>
        <p>
          Atención virtual bloqueada: las citas futuras deben ser <strong>PRESENCIALES</strong> y de atención
          prioritaria.
        </p>
        {condiciones.length > 0 && (
          <p data-testid="BANNER-ALERTA_ROJA_001_CONDICIONES" className="mt-1 text-red-100">
            Condiciones críticas: {condiciones.map(etiquetaCondicion).join(', ')}.
          </p>
        )}
      </div>
    </div>
  )
}
