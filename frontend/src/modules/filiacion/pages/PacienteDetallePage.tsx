import { isAxiosError } from 'axios'
import { ArrowLeft, Pencil, RotateCcw, Trash2, UserCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { mensajeDeError } from '@/api/errors'
import AlertaRojaBanner from '../components/AlertaRojaBanner'
import ModalPaciente from '../components/ModalPaciente'
import PanelApoderados from '../components/PanelApoderados'
import PanelConsentimiento from '../components/PanelConsentimiento'
import PanelPretriaje from '../components/PanelPretriaje'
import SemaforoHabilitacion from '../components/SemaforoHabilitacion'
import { AlertaFormulario, BadgeEstado, Etiquetas, ModalConfirmar, Spinner, btnPrimario, btnSecundario } from '../components/ui'
import { useActualizarPaciente, useBajaPaciente, usePaciente, usePretriajes, useSemaforo } from '../hooks'
import { usePermisos } from '../permisos'
import type { EstadoOperativo, TabPaciente } from '../types'
import { formatearFecha } from '../utils'

const TABS: { clave: TabPaciente; etiqueta: string; testid: string }[] = [
  { clave: 'apoderados', etiqueta: 'Apoderados', testid: 'TAB_APODERADOS_001' },
  { clave: 'pretriaje', etiqueta: 'Pre-Triaje', testid: 'TAB_PRETRIAJE_001' },
  { clave: 'consentimiento', etiqueta: 'Consentimiento', testid: 'TAB_CONSENTIMIENTO_001' },
]

export default function PacienteDetallePage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const permisos = usePermisos()
  const [params, setParams] = useSearchParams()

  const pacienteQ = usePaciente(id)
  const semaforoQ = useSemaforo(id)
  const ultimoPretriajeQ = usePretriajes(id, 1)
  const actualizar = useActualizarPaciente(id)
  const baja = useBajaPaciente()

  const [modal, setModal] = useState<'editar' | 'baja' | null>(null)
  const [errorEstado, setErrorEstado] = useState<string | null>(null)

  const tabParam = params.get('tab') as TabPaciente | null
  const tab: TabPaciente = TABS.some((t) => t.clave === tabParam) ? (tabParam as TabPaciente) : 'apoderados'
  const irA = (t: TabPaciente) => setParams({ tab: t }, { replace: true })

  if (pacienteQ.isLoading) {
    return (
      <div className="flex justify-center py-16">
        <Spinner className="h-8 w-8" />
      </div>
    )
  }

  if (pacienteQ.error || !pacienteQ.data) {
    const noExiste = isAxiosError(pacienteQ.error) && pacienteQ.error.response?.status === 404
    return (
      <section data-testid="GUI-PACIENTE_DETALLE_001" className="space-y-3">
        <AlertaFormulario mensaje={noExiste ? 'El paciente no existe o fue dado de baja.' : mensajeDeError(pacienteQ.error)} />
        <Link to="/pacientes" className={btnSecundario}>
          <ArrowLeft className="h-4 w-4" />
          Volver a pacientes
        </Link>
      </section>
    )
  }

  const paciente = pacienteQ.data
  const condicionesCriticas = ultimoPretriajeQ.data?.results[0]?.condiciones_criticas ?? []

  const cambiarEstado = async (estado: EstadoOperativo) => {
    setErrorEstado(null)
    try {
      await actualizar.mutateAsync({ estado_operativo: estado })
    } catch (e) {
      setErrorEstado(mensajeDeError(e))
    }
  }

  return (
    <section data-testid="GUI-PACIENTE_DETALLE_001" className="space-y-4">
      {paciente.alerta_roja && <AlertaRojaBanner condiciones={condicionesCriticas} />}

      <Link to="/pacientes" className="inline-flex items-center gap-1 text-sm text-slate-600 hover:text-teal-700" data-testid="BTN-VOLVER_PACIENTES_001">
        <ArrowLeft className="h-4 w-4" />
        Pacientes
      </Link>

      <header className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <div>
          <h1 className="text-2xl font-semibold" data-testid="PACIENTE_NOMBRE_001">
            {paciente.nombres} {paciente.apellidos}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            <span className="font-mono text-xs">{paciente.codigo_paciente}</span> · DNI {paciente.nro_documento} ·{' '}
            {paciente.edad_calculada} · Nac. {formatearFecha(paciente.fecha_nacimiento)}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <BadgeEstado estado={paciente.estado_operativo} />
            {paciente.es_tea && <Etiquetas texto="TEA" />}
            {paciente.es_tdah && <Etiquetas texto="TDAH" />}
            {paciente.caso_psicologico_complejo && <Etiquetas texto="Caso psicológico complejo" color="bg-purple-100 text-purple-800" />}
          </div>
          {paciente.comorbilidades && <p className="mt-2 max-w-2xl text-sm text-slate-600">Comorbilidades: {paciente.comorbilidades}</p>}
        </div>

        {permisos.gestionar && (
          <div className="flex flex-wrap gap-2">
            {paciente.estado_operativo === 'Inactivo' && (
              <button type="button" className={btnPrimario} disabled={actualizar.isPending} onClick={() => void cambiarEstado('Reingreso')} data-testid="BTN-REINGRESO_001">
                <RotateCcw className="h-4 w-4" />
                Iniciar reingreso
              </button>
            )}
            {paciente.estado_operativo === 'Reingreso' && (
              <button type="button" className={btnPrimario} disabled={actualizar.isPending} onClick={() => void cambiarEstado('Activo')} data-testid="BTN-CONSOLIDAR_ACTIVO_001">
                <UserCheck className="h-4 w-4" />
                Consolidar como Activo
              </button>
            )}
            <button type="button" className={btnSecundario} onClick={() => setModal('editar')} data-testid="BTN-EDITAR_PACIENTE_001">
              <Pencil className="h-4 w-4" />
              Editar
            </button>
            <button type="button" className={`${btnSecundario} text-red-700`} onClick={() => setModal('baja')} data-testid="BTN-BAJA_PACIENTE_001">
              <Trash2 className="h-4 w-4" />
              Dar de baja
            </button>
          </div>
        )}
      </header>

      <AlertaFormulario mensaje={errorEstado} testid="GUI-PACIENTE_DETALLE_001_ERROR" />

      <SemaforoHabilitacion
        semaforo={semaforoQ.data}
        cargando={semaforoQ.isLoading}
        error={semaforoQ.error ? mensajeDeError(semaforoQ.error) : null}
        onIrA={irA}
        onReintentar={() => void semaforoQ.refetch()}
      />

      <div>
        <div role="tablist" aria-label="Secciones del expediente" className="flex gap-1 border-b border-slate-200">
          {TABS.map((t) => (
            <button
              key={t.clave}
              type="button"
              role="tab"
              aria-selected={tab === t.clave}
              data-testid={t.testid}
              onClick={() => irA(t.clave)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
                tab === t.clave ? 'border-teal-600 text-teal-700' : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.etiqueta}
            </button>
          ))}
        </div>
        <div role="tabpanel" className="pt-4">
          {tab === 'apoderados' && <PanelApoderados paciente={paciente} />}
          {tab === 'pretriaje' && <PanelPretriaje paciente={paciente} />}
          {tab === 'consentimiento' && <PanelConsentimiento paciente={paciente} />}
        </div>
      </div>

      {modal === 'editar' && <ModalPaciente paciente={paciente} onClose={() => setModal(null)} />}
      {modal === 'baja' && (
        <ModalConfirmar
          testid="MDL_BAJA_PACIENTE_001"
          titulo="Dar de baja al paciente"
          mensaje={`Se dará de baja lógica a ${paciente.nombres} ${paciente.apellidos}. El registro no se elimina físicamente y la acción queda auditada.`}
          textoConfirmar="Dar de baja"
          onConfirmar={async () => {
            await baja.mutateAsync(paciente.id_paciente)
            navigate('/pacientes', { replace: true })
          }}
          onClose={() => setModal(null)}
        />
      )}
    </section>
  )
}
