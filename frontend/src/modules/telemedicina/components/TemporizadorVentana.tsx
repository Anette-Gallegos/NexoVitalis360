import { Clock } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { VentanaAcceso } from '../types'
import { formatoCuenta, formatoHora } from '../utils'

export type FaseVentana = 'antes' | 'abierta' | 'cerrada'

/**
 * Fase de la ventana [-15 min, +30 min] calculada con el reloj del SERVIDOR:
 * se ancla en el instante de la última respuesta (`referenciaMs`) más los segundos que informó el backend,
 * por lo que no depende de que el reloj del equipo esté bien. `onTransicion` se llama al cambiar de fase.
 */
export function useFaseVentana(
  ventana: VentanaAcceso | undefined,
  referenciaMs: number,
  onTransicion?: (fase: FaseVentana) => void,
): { fase: FaseVentana; restante: number } {
  const [ahora, setAhora] = useState(() => Date.now())

  useEffect(() => {
    const id = window.setInterval(() => setAhora(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [])

  const anclas = useMemo(() => {
    if (!ventana) return null
    return {
      aperturaAt: referenciaMs + ventana.segundos_para_apertura * 1000,
      cierreAt: referenciaMs + ventana.segundos_para_cierre * 1000,
    }
  }, [ventana, referenciaMs])

  let fase: FaseVentana = 'cerrada'
  let restante = 0
  if (anclas) {
    if (ahora < anclas.aperturaAt) {
      fase = 'antes'
      restante = Math.ceil((anclas.aperturaAt - ahora) / 1000)
    } else if (ahora < anclas.cierreAt) {
      fase = 'abierta'
      restante = Math.ceil((anclas.cierreAt - ahora) / 1000)
    }
  }

  const previa = useRef<FaseVentana | null>(null)
  useEffect(() => {
    if (!anclas) return
    if (previa.current === null) {
      previa.current = fase
      return
    }
    if (previa.current !== fase) {
      previa.current = fase
      onTransicion?.(fase)
    }
  }, [anclas, fase, onTransicion])

  return { fase, restante: Math.max(0, restante) }
}

interface Props {
  ventana: VentanaAcceso
  fase: FaseVentana
  restante: number
}

const ESTILOS: Record<FaseVentana, string> = {
  antes: 'border-amber-300 bg-amber-50 text-amber-900',
  abierta: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  cerrada: 'border-slate-300 bg-slate-100 text-slate-700',
}

export default function TemporizadorVentana({ ventana, fase, restante }: Props) {
  const titulo =
    fase === 'antes' ? 'La sala se habilita en' : fase === 'abierta' ? 'Sala abierta · cierra en' : 'Ventana de acceso cerrada'

  return (
    <section
      data-testid="TMR_VENTANA_004"
      aria-label="Ventana horaria de la teleconsulta"
      className={`rounded-lg border p-4 ${ESTILOS[fase]}`}
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        <Clock className="h-4 w-4" aria-hidden="true" />
        {titulo}
      </div>
      {fase !== 'cerrada' && (
        <p role="timer" aria-live="off" data-testid="TMR_CUENTA_004" className="mt-1 font-mono text-4xl font-semibold tabular-nums">
          {formatoCuenta(restante)}
        </p>
      )}
      <p className="mt-2 text-xs opacity-80">
        Disponible de {formatoHora(ventana.desde)} a {formatoHora(ventana.hasta)} (hora de Lima): desde 15 min antes del inicio hasta 30 min después del fin.
      </p>
      <p className="sr-only" role="status" aria-live="polite">
        {fase === 'abierta' ? 'La sala ya está abierta.' : fase === 'cerrada' ? 'La ventana de acceso cerró.' : ''}
      </p>
    </section>
  )
}
