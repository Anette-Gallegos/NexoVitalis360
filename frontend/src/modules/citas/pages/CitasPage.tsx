import { useState } from 'react'
import { interpretarError } from '../errors'
import { BloqueError, Cargando } from '../components/ui'
import { useUsuarioActual } from '../hooks'
import { permisosDe } from '../permisos'
import AgendaPage from './AgendaPage'
import EspecialistasPage from './EspecialistasPage'
import HorariosPage from './HorariosPage'

type Pestana = 'AGENDA' | 'ESPECIALISTAS' | 'HORARIOS'

export default function CitasPage() {
  const { data: usuario, isLoading, isError, error } = useUsuarioActual()
  const [pestana, setPestana] = useState<Pestana>('AGENDA')

  if (isLoading) return <Cargando texto="Cargando…" />
  if (isError || !usuario) return <BloqueError error={interpretarError(error)} testId="ERR_CITAS_001" />

  const permisos = permisosDe(usuario.rol)
  const pestanas: { id: Pestana; etiqueta: string }[] = [
    { id: 'AGENDA', etiqueta: 'Agenda de citas' },
    ...(permisos.puedeVerGestion
      ? ([
          { id: 'ESPECIALISTAS', etiqueta: 'Especialistas' },
          { id: 'HORARIOS', etiqueta: 'Horarios' },
        ] as { id: Pestana; etiqueta: string }[])
      : []),
  ]

  return (
    <div data-testid="GUI-CITAS_001" className="space-y-4 p-4">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Citas y Agendas</h1>
        <p className="text-sm text-slate-500">Reservas, especialistas y disponibilidad horaria.</p>
      </header>

      <div role="tablist" aria-label="Secciones de Citas y Agendas" className="flex gap-1 border-b border-slate-200">
        {pestanas.map((p) => (
          <button
            key={p.id}
            type="button"
            role="tab"
            aria-selected={pestana === p.id}
            data-testid={`TAB_${p.id}_001`}
            onClick={() => setPestana(p.id)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              pestana === p.id ? 'border-sky-600 text-sky-700' : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {p.etiqueta}
          </button>
        ))}
      </div>

      <div role="tabpanel">
        {pestana === 'AGENDA' && <AgendaPage rol={usuario.rol} />}
        {pestana === 'ESPECIALISTAS' && permisos.puedeVerGestion && (
          <EspecialistasPage puedeGestionar={permisos.puedeGestionar} rol={usuario.rol} />
        )}
        {pestana === 'HORARIOS' && permisos.puedeVerGestion && <HorariosPage puedeGestionar={permisos.puedeGestionar} />}
      </div>
    </div>
  )
}