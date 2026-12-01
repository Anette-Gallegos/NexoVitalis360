interface PlaceholderPageProps {
  titulo: string
  paquete: string
}

export default function PlaceholderPage({ titulo, paquete }: PlaceholderPageProps) {
  return (
    <section>
      <h1 className="text-2xl font-semibold">{titulo}</h1>
      <p className="mt-1 text-sm text-slate-500">Módulo {paquete} · pendiente de implementación.</p>
    </section>
  )
}