import { useMemo, useState } from 'react'
import { ArrowLeft, Pencil, PlayCircle } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Aviso, Cargando } from '@/modules/citas/components/ui'
import CabeceraExpediente from '../components/CabeceraExpediente'
import LineaTiempo from '../components/LineaTiempo'
import ModalDerivacion from '../components/ModalDerivacion'
import ModalEvolucion from '../components/ModalEvolucion'
import ModalReceta from '../components/ModalReceta'
import ModalResumenBasal from '../components/ModalResumenBasal'
import PanelDerivaciones from '../components/PanelDerivaciones'
import PanelDiagnosticos from '../components/PanelDiagnosticos'
import PanelDocumentos from '../components/PanelDocumentos'
import PanelRecetas from '../components/PanelRecetas'
import { Boton, claseInput, ModalConfirmacionHC } from '../components/ui'
import { interpretarErrorHC } from '../errores'
import { useCitasPaciente, useContextoUsuario, useCrearEvolucion, useEvolucionesTodas, useExpediente } from '../hooks'
import { RUTA_BASE_HC } from '../rutas'
import type { Evolucion } from '../types'
import { formatoFechaCivil } from '../utils'

type Pestana = 'TIMELINE' | 'DIAGNOSTICOS' | 'RECETAS' | 'DOCUMENTOS' | 'DERIVACIONES'

/** GUI-EHR_EXPEDIENTE_001: cabecera fija + pestañas del expediente clínico. */
export default function ExpedientePage() {
  const { pacienteId = '' } = useParams()
  const [params] = useSearchParams()
  const citaParam = params.get('cita')
  const ctx = useContextoUsuario()
  const { permisos } = ctx

  const { data: exp, isLoading, isError, error } = useExpediente(pacienteId)
  const { data: todas = [] } = useEvolucionesTodas(pacienteId, permisos.esEspecialista)
  const { data: citas = [] } = useCitasPaciente(pacienteId, permisos.esEspecialista && !citaParam)
  const crear = useCrearEvolucion()

  const [pestana, setPestana] = useState<Pestana>('TIMELINE')
  const [evoAbierta, setEvoAbierta] = useState<{ evo: Evolucion; soloLectura: boolean } | null>(null)
  const [recetaDe, setRecetaDe] = useState<Evolucion | null>(null)
  const [derivarDe, setDerivarDe] = useState<Evolucion | null>(null)
  const [editarResumen, setEditarResumen] = useState(false)
  const [citaElegida, setCitaElegida] = useState('')
  const [citaAIniciar, setCitaAIniciar] = useState<string | null>(null)

  const citaActiva = citaParam ?? citaElegida
  const citasEnAtencion = useMemo(() => citas.filter((c) => c.estado_cita === 'EN_ATENCION'), [citas])
  const evolucionDeCita = useMemo(() => (citaParam ? todas.find((e) => e.id_cita === citaParam) : undefined), [todas, citaParam])

  if (ctx.cargando || isLoading) return <Cargando texto="Cargando expediente…" />
  if (!permisos.puedeAcceder) {
    return <div className="p-4"><Aviso tipo="alerta" testId="MSG_SIN_ACCESO_HC_001">Su rol no tiene acceso a la Historia Clínica.</Aviso></div>
  }
  if (isError || !exp) {
    const e = interpretarErrorHC(error)
    return (
      <div className="space-y-3 p-4">
        <Aviso tipo="alerta" testId="ERR_EXPEDIENTE_001">{e.titulo}</Aviso>
        <Link to={RUTA_BASE_HC} className="text-sm text-teal-700 underline">Volver al buscador</Link>
      </div>
    )
  }

  const clinico = exp.contenido === 'COMPLETO'
  const pestanas: { id: Pestana; etiqueta: string; visible: boolean }[] = [
    { id: 'TIMELINE', etiqueta: `Evoluciones (${exp.conteos.evoluciones})`, visible: true },
    { id: 'DIAGNOSTICOS', etiqueta: 'Diagnósticos', visible: clinico },
    { id: 'RECETAS', etiqueta: `Recetas e indicaciones (${exp.conteos.recetas})`, visible: true },
    { id: 'DOCUMENTOS', etiqueta: `Documentos${exp.conteos.documentos !== undefined ? ` (${exp.conteos.documentos})` : ''}`, visible: clinico },
    { id: 'DERIVACIONES', etiqueta: `Derivaciones${exp.conteos.derivaciones_pendientes ? ` · ${exp.conteos.derivaciones_pendientes} pend.` : ''}`, visible: true },
  ]

  return (
    <div data-testid="GUI-EHR_EXPEDIENTE_001">
      <CabeceraExpediente expediente={exp} />

      <div className="space-y-4 p-4">
        <Link to={RUTA_BASE_HC} data-testid="LNK_VOLVER_BUSCADOR_001" className="inline-flex items-center gap-1 text-sm text-teal-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Otro paciente
        </Link>

        {permisos.esEspecialista && (
          <section data-testid="BLQ_INICIAR_EVOLUCION_001" className="rounded-md border border-teal-200 bg-teal-50 p-3 text-sm">
            {citaParam ? (
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-teal-900">Cita en atención vinculada. {!exp.tiene_historia && 'El expediente se abrirá con la primera evolución.'}</span>
                {evolucionDeCita ? (
                  <Boton data-testid="BTN_CONTINUAR_EVOLUCION_001" variante="primario" onClick={() => setEvoAbierta({ evo: evolucionDeCita, soloLectura: false })}>
                    <PlayCircle className="h-4 w-4" /> Continuar evolución (Sesión #{evolucionDeCita.nro_sesion_consecutivo})
                  </Boton>
                ) : (
                  <Boton data-testid="BTN_INICIAR_EVOLUCION_001" variante="primario" onClick={() => setCitaAIniciar(citaParam)}>
                    <PlayCircle className="h-4 w-4" /> Iniciar evolución de la sesión
                  </Boton>
                )}
              </div>
            ) : citasEnAtencion.length > 0 ? (
              <div className="flex flex-wrap items-end gap-2">
                <label className="text-teal-900">
                  Cita en atención
                  <select data-testid="SEL_CITA_EN_ATENCION_001" className={`${claseInput} mt-1 w-72`} value={citaElegida} onChange={(e) => setCitaElegida(e.target.value)}>
                    <option value="">Seleccione…</option>
                    {citasEnAtencion.map((c) => (
                      <option key={c.id_cita} value={c.id_cita}>
                        {c.codigo_cita || c.id_cita.slice(0, 8)}{c.fecha ? ` · ${formatoFechaCivil(c.fecha)}` : ''}
                      </option>
                    ))}
                  </select>
                </label>
                <Boton data-testid="BTN_INICIAR_EVOLUCION_001" variante="primario" disabled={!citaActiva} onClick={() => setCitaAIniciar(citaActiva)}>
                  <PlayCircle className="h-4 w-4" /> Iniciar evolución
                </Boton>
              </div>
            ) : (
              <span data-testid="MSG_SIN_CITA_EN_ATENCION_001" className="text-teal-900">
                No hay citas EN_ATENCION de este paciente. Para registrar una evolución, abra el expediente desde la cita en atención.
              </span>
            )}
          </section>
        )}

        {clinico && (
          <section data-testid="BLQ_RESUMEN_BASAL_001" className="rounded-md border border-slate-200 bg-white p-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-800">Resumen basal</h2>
              {permisos.esEspecialista && exp.tiene_historia && (
                <Boton data-testid="BTN_EDITAR_RESUMEN_BASAL_001" onClick={() => setEditarResumen(true)}>
                  <Pencil className="h-4 w-4" /> Editar
                </Boton>
              )}
            </div>
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{exp.resumen_basal || 'Sin resumen basal registrado.'}</p>
          </section>
        )}

        <div role="tablist" aria-label="Secciones del expediente" className="flex flex-wrap gap-1 border-b border-slate-200">
          {pestanas.filter((p) => p.visible).map((p) => (
            <button
              key={p.id}
              type="button"
              role="tab"
              aria-selected={pestana === p.id}
              data-testid={`TAB_HC_${p.id}_001`}
              onClick={() => setPestana(p.id)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${pestana === p.id ? 'border-teal-600 text-teal-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}
            >
              {p.etiqueta}
            </button>
          ))}
        </div>

        <div role="tabpanel">
          {pestana === 'TIMELINE' && (
            <LineaTiempo
              pacienteId={pacienteId}
              permisos={permisos}
              personaId={ctx.personaId}
              onAbrir={(evo, soloLectura) => setEvoAbierta({ evo, soloLectura })}
              onReceta={setRecetaDe}
              onDerivar={setDerivarDe}
            />
          )}
          {pestana === 'DIAGNOSTICOS' && clinico && <PanelDiagnosticos pacienteId={pacienteId} />}
          {pestana === 'RECETAS' && <PanelRecetas pacienteId={pacienteId} permisos={permisos} personaId={ctx.personaId} />}
          {pestana === 'DOCUMENTOS' && clinico && <PanelDocumentos pacienteId={pacienteId} permisos={permisos} tieneHistoria={exp.tiene_historia} />}
          {pestana === 'DERIVACIONES' && <PanelDerivaciones pacienteId={pacienteId} permisos={permisos} />}
        </div>
      </div>

      {citaAIniciar && (
        <ModalConfirmacionHC
          testId="MDL_INICIAR_EVOLUCION_001"
          titulo="Iniciar evolución de la sesión"
          textoConfirmar="Iniciar evolución"
          mensaje="Se creará un borrador vinculado a la cita en atención. Podrá editarlo durante 72 horas y deberá firmarlo para cerrar la atención. Si el paciente no tiene expediente, se abrirá ahora (requiere consentimiento informado vigente)."
          onConfirmar={async () => {
            const nueva = await crear.mutateAsync({ pacienteId, idCita: citaAIniciar })
            setCitaAIniciar(null)
            setEvoAbierta({ evo: nueva, soloLectura: false })
          }}
          onClose={() => setCitaAIniciar(null)}
        />
      )}
      {evoAbierta && <ModalEvolucion key={evoAbierta.evo.id_evolucion} evolucion={evoAbierta.evo} pacienteId={pacienteId} soloLectura={evoAbierta.soloLectura} onClose={() => setEvoAbierta(null)} />}
      {recetaDe && <ModalReceta evolucion={recetaDe} pacienteId={pacienteId} onClose={() => setRecetaDe(null)} />}
      {derivarDe && <ModalDerivacion evolucion={derivarDe} pacienteId={pacienteId} onClose={() => setDerivarDe(null)} />}
      {editarResumen && <ModalResumenBasal pacienteId={pacienteId} resumenActual={exp.resumen_basal ?? ''} onClose={() => setEditarResumen(false)} />}
    </div>
  )
}
