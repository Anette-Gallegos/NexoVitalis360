import { Boton } from '../../citas/components/ui'

interface Props {
  pagina: number
  total: number
  tamano?: number
  onCambiar: (p: number) => void
  testId: string
  cargando?: boolean
}

export default function Paginador({ pagina, total, tamano = 25, onCambiar, testId, cargando }: Props) {
  const paginas = Math.max(1, Math.ceil(total / tamano))
  return (
    <nav data-testid={testId} aria-label="Paginación" className="flex items-center justify-between gap-2 pt-2 text-sm text-slate-600">
      <span>
        {total} registro{total === 1 ? '' : 's'} · Página {pagina} de {paginas}
      </span>
      <span className="flex gap-2">
        <Boton data-testid={`${testId}_ANT`} disabled={pagina <= 1 || cargando} onClick={() => onCambiar(pagina - 1)}>
          Anterior
        </Boton>
        <Boton data-testid={`${testId}_SIG`} disabled={pagina >= paginas || cargando} onClick={() => onCambiar(pagina + 1)}>
          Siguiente
        </Boton>
      </span>
    </nav>
  )
}
