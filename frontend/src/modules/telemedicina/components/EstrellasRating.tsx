import { Star } from 'lucide-react'
import { useState, type KeyboardEvent } from 'react'

interface PropsInteractivo {
  valor?: number
  onChange: (valor: number) => void
  etiqueta: string
  /** data-testid del grupo (p. ej. RATING_ATENCION_004). Cada estrella añade `_OPT_n`. */
  testId: string
  disabled?: boolean
  describedBy?: string
  invalido?: boolean
}

const TEXTOS = ['Muy mala', 'Mala', 'Regular', 'Buena', 'Excelente']

/** Selector de 1 a 5 estrellas accesible (radiogroup, flechas del teclado, objetivos táctiles de 44 px). */
export function EstrellasRating({ valor, onChange, etiqueta, testId, disabled = false, describedBy, invalido = false }: PropsInteractivo) {
  const [hover, setHover] = useState<number | null>(null)
  const activo = hover ?? valor ?? 0

  const alTeclear = (e: KeyboardEvent<HTMLDivElement>) => {
    if (disabled) return
    const actual = valor ?? 0
    let siguiente: number | null = null
    if (e.key === 'ArrowRight' || e.key === 'ArrowUp') siguiente = Math.min(5, actual + 1)
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') siguiente = Math.max(1, actual - 1)
    else if (e.key === 'Home') siguiente = 1
    else if (e.key === 'End') siguiente = 5
    if (siguiente !== null) {
      e.preventDefault()
      onChange(siguiente)
      const botones = e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="radio"]')
      botones[siguiente - 1]?.focus()
    }
  }

  return (
    <div>
      <div
        role="radiogroup"
        aria-label={etiqueta}
        aria-describedby={describedBy}
        aria-invalid={invalido || undefined}
        data-testid={testId}
        onKeyDown={alTeclear}
        onMouseLeave={() => setHover(null)}
        className="flex items-center gap-1"
      >
        {[1, 2, 3, 4, 5].map((n) => {
          const seleccionada = valor === n
          const tabIndex = valor === undefined ? (n === 1 ? 0 : -1) : seleccionada ? 0 : -1
          return (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={seleccionada}
              aria-label={`${n} de 5: ${TEXTOS[n - 1]}`}
              data-testid={`${testId}_OPT_${n}`}
              tabIndex={tabIndex}
              disabled={disabled}
              onClick={() => onChange(n)}
              onMouseEnter={() => !disabled && setHover(n)}
              className="grid h-11 w-11 place-items-center rounded-md focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Star
                className={`h-8 w-8 transition-colors ${n <= activo ? 'fill-amber-400 text-amber-400' : 'fill-transparent text-slate-300'}`}
                aria-hidden="true"
              />
            </button>
          )
        })}
      </div>
      <p className="mt-1 h-5 text-sm text-slate-600" aria-live="polite">
        {valor ? TEXTOS[valor - 1] : ''}
      </p>
    </div>
  )
}

/** Versión de solo lectura (listado de comentarios). */
export function EstrellasLectura({ valor, etiqueta }: { valor: number; etiqueta: string }) {
  return (
    <span className="inline-flex items-center gap-0.5" role="img" aria-label={`${etiqueta}: ${valor} de 5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Star key={n} className={`h-4 w-4 ${n <= valor ? 'fill-amber-400 text-amber-400' : 'fill-transparent text-slate-300'}`} aria-hidden="true" />
      ))}
    </span>
  )
}
