import { Check, Copy } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { copiarAlPortapapeles } from '../utils'

interface Props {
  etiqueta: string
  valor: string | null | undefined
  /** data-testid del campo de solo lectura (p. ej. FLD_CODIGO_SALA_004). */
  testId: string
  textoVacio?: string
  monoespaciado?: boolean
}

/** Campo de solo lectura con botón Copiar y confirmación accesible. */
export default function CampoCopiable({ etiqueta, valor, testId, textoVacio = 'No disponible', monoespaciado = true }: Props) {
  const id = useId()
  const [estado, setEstado] = useState<'inactivo' | 'copiado' | 'error'>('inactivo')
  const temporizador = useRef<number | null>(null)

  useEffect(
    () => () => {
      if (temporizador.current !== null) window.clearTimeout(temporizador.current)
    },
    [],
  )

  const copiar = async () => {
    if (!valor) return
    const ok = await copiarAlPortapapeles(valor)
    setEstado(ok ? 'copiado' : 'error')
    if (temporizador.current !== null) window.clearTimeout(temporizador.current)
    temporizador.current = window.setTimeout(() => setEstado('inactivo'), 2000)
  }

  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-slate-600">
        {etiqueta}
      </label>
      <div className="flex gap-2">
        <input
          id={id}
          readOnly
          data-testid={testId}
          value={valor ?? ''}
          placeholder={textoVacio}
          onFocus={(e) => e.currentTarget.select()}
          className={`min-h-[44px] w-full min-w-0 rounded-md border border-slate-300 bg-slate-50 px-3 text-sm text-slate-900 placeholder:text-slate-400 ${
            monoespaciado ? 'font-mono tracking-wide' : ''
          }`}
        />
        <button
          type="button"
          data-testid={`${testId}_COPIAR`}
          onClick={copiar}
          disabled={!valor}
          className="inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {estado === 'copiado' ? <Check className="h-4 w-4 text-emerald-600" aria-hidden="true" /> : <Copy className="h-4 w-4" aria-hidden="true" />}
          {estado === 'copiado' ? 'Copiado' : 'Copiar'}
        </button>
      </div>
      <p className="sr-only" role="status" aria-live="polite">
        {estado === 'copiado' ? `${etiqueta} copiado al portapapeles` : estado === 'error' ? 'No se pudo copiar' : ''}
      </p>
    </div>
  )
}
