import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { mensajeDeError } from '@/api/errors'
import { useApoderados, useBajaApoderado } from '../hooks'
import { usePermisos } from '../permisos'
import type { Apoderado, Paciente } from '../types'
import ModalApoderado from './ModalApoderado'
import { AlertaFormulario, ModalConfirmar, Spinner, btnIcono, btnPrimario } from './ui'

const VINCULO: Record<Apoderado['vinculo_parentesco'], string> = {
  PADRE: 'Padre',
  MADRE: 'Madre',
  TUTOR_LEGAL: 'Tutor legal',
}

type Modal = { tipo: 'crear' } | { tipo: 'editar'; apoderado: Apoderado } | { tipo: 'baja'; apoderado: Apoderado } | null

export default function PanelApoderados({ paciente }: { paciente: Paciente }) {
  const permisos = usePermisos()
  const { data, isLoading, error } = useApoderados(paciente.id_paciente)
  const baja = useBajaApoderado(paciente.id_paciente)
  const [modal, setModal] = useState<Modal>(null)
  const activos = (data ?? []).filter((a) => a.estado === 'Activo')

  return (
    <section data-testid="GUI-0012" className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900">Apoderado legal</h2>
        {permisos.gestionar && (
          <button type="button" className={btnPrimario} onClick={() => setModal({ tipo: 'crear' })} data-testid="BTN-NUEVO_APODERADO_001">
            <Plus className="h-4 w-4" />
            {activos.length > 0 ? 'Cambiar apoderado' : 'Vincular apoderado'}
          </button>
        )}
      </div>

      {isLoading && <Spinner />}
      <AlertaFormulario mensaje={error ? mensajeDeError(error) : null} />

      {data && activos.length === 0 && (
        <div data-testid="MSG-SIN_APODERADO_001" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-3 text-sm text-amber-900">
          Este paciente no tiene un apoderado activo. Mientras tanto no se pueden registrar pre-triajes ni emitir
          consentimientos.
        </div>
      )}

      <ul className="space-y-3">
        {activos.map((a) => (
          <li key={a.id_apoderado} data-testid={`GUI-0012_ITEM_${a.id_apoderado}`} className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-medium text-slate-900">
                  {a.nombres} {a.apellidos}
                  <span className="ml-2 rounded bg-teal-100 px-1.5 py-0.5 text-[11px] font-medium text-teal-800">
                    {VINCULO[a.vinculo_parentesco]}
                  </span>
                </p>
                <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm text-slate-600 sm:grid-cols-2">
                  <div>
                    <dt className="inline text-slate-500">{a.tipo_documento}: </dt>
                    <dd className="inline">{a.nro_documento}</dd>
                  </div>
                  <div>
                    <dt className="inline text-slate-500">Teléfono: </dt>
                    <dd className="inline">{a.telefono || '—'}</dd>
                  </div>
                  <div>
                    <dt className="inline text-slate-500">Correo: </dt>
                    <dd className="inline">{a.correo || '—'}</dd>
                  </div>
                  <div>
                    <dt className="inline text-slate-500">Ocupación: </dt>
                    <dd className="inline">{a.ocupacion || '—'}</dd>
                  </div>
                  <div className="sm:col-span-2">
                    <dt className="inline text-slate-500">Contacto de emergencia: </dt>
                    <dd className="inline">{a.contacto_emergencia || '—'}</dd>
                  </div>
                </dl>
              </div>
              {permisos.gestionar && (
                <div className="flex shrink-0 gap-1">
                  <button type="button" className={btnIcono} onClick={() => setModal({ tipo: 'editar', apoderado: a })} aria-label="Editar apoderado" data-testid="BTN-EDITAR_APODERADO_001">
                    <Pencil className="h-4 w-4" />
                  </button>
                  <button type="button" className={`${btnIcono} text-red-600`} onClick={() => setModal({ tipo: 'baja', apoderado: a })} aria-label="Dar de baja al apoderado" data-testid="BTN-BAJA_APODERADO_001">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>

      {modal?.tipo === 'crear' && <ModalApoderado pacienteId={paciente.id_paciente} onClose={() => setModal(null)} />}
      {modal?.tipo === 'editar' && (
        <ModalApoderado pacienteId={paciente.id_paciente} apoderado={modal.apoderado} onClose={() => setModal(null)} />
      )}
      {modal?.tipo === 'baja' && (
        <ModalConfirmar
          testid="MDL_BAJA_APODERADO_001"
          titulo="Dar de baja al apoderado"
          mensaje={`Se dará de baja lógica a ${modal.apoderado.nombres} ${modal.apoderado.apellidos}. El paciente quedará sin apoderado activo y se bloquearán el pre-triaje y el consentimiento hasta vincular uno nuevo.`}
          textoConfirmar="Dar de baja"
          onConfirmar={() => baja.mutateAsync(modal.apoderado.id_apoderado)}
          onClose={() => setModal(null)}
        />
      )}
    </section>
  )
}
