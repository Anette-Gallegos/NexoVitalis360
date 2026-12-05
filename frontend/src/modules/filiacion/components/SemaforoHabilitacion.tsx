import { CheckCircle2, XCircle } from 'lucide-react'
import type { RequisitoClave, Semaforo, TabPaciente } from '../types'
import { AlertaFormulario, Spinner, btnSecundario } from './ui'

const ETIQUETAS: Record<RequisitoClave, string> = {
  paciente_activo: 'Paciente activo',
  apoderado_vinculado: 'Apoderado legal vinculado',
  pretriaje_registrado: 'Pre-triaje registrado',
  consentimiento_vigente: 'Consentimiento informado vigente',
}

const ORDEN: RequisitoClave[] = [
  'paciente_activo',
  'apoderado_vinculado',
  'pretriaje_registrado',
  'consentimiento_vigente',
]

/** Pestaña donde se resuelve cada requisito faltante. */
const DESTINO: Partial<Record<RequisitoClave, TabPaciente>> = {
  apoderado_vinculado: 'apoderados',
  pretriaje_registrado: 'pretriaje',
  consentimiento_vigente: 'consentimiento',
}

interface Props {
  semaforo?: Semaforo
  cargando: boolean
  error?: string | null
  onIrA?: (tab: TabPaciente) => void
  onReintentar?: () => void
}

function Estado({ ok, etiqueta, testid }: { ok: boolean; etiqueta: string; testid: string }) {
  return (
    <div
      data-testid={testid}
      data-habilitado={ok}
      className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium ${
        ok ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'
      }`}
    >
      {ok ? <CheckCircle2 className="h-5 w-5" /> : <XCircle className="h-5 w-5" />}
      <span>
        {etiqueta}: {ok ? 'Habilitado' : 'Bloqueado'}
      </span>
    </div>
  )
}

export default function SemaforoHabilitacion({ semaforo, cargando, error, onIrA, onReintentar }: Props) {
  return (
    <section
      data-testid="GUI-SEMAFORO_001"
      aria-label="Semáforo de habilitación"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 className="mb-3 text-base font-semibold text-slate-900">Semáforo de habilitación</h2>

      {cargando && !semaforo && <Spinner />}

      {error && (
        <div className="space-y-2">
          <AlertaFormulario mensaje={error} />
          {onReintentar && (
            <button type="button" className={btnSecundario} onClick={onReintentar}>
              Reintentar
            </button>
          )}
        </div>
      )}

      {semaforo && (
        <div className="space-y-4">
          <div className="grid gap-2 sm:grid-cols-2">
            <Estado ok={semaforo.habilitado_citas} etiqueta="Citas (agendamiento)" testid="SEMAFORO_CITAS_001" />
            <Estado
              ok={semaforo.habilitado_historia_clinica}
              etiqueta="Historia clínica"
              testid="SEMAFORO_HISTORIA_001"
            />
          </div>

          <ul className="space-y-2">
            {ORDEN.map((clave) => {
              const req = semaforo.requisitos[clave]
              const destino = DESTINO[clave]
              return (
                <li
                  key={clave}
                  data-testid={`SEMAFORO_REQ_${clave.toUpperCase()}_001`}
                  data-cumple={req.cumple}
                  className="flex items-start gap-2 text-sm"
                >
                  {req.cumple ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-green-600" aria-label="Cumple" />
                  ) : (
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" aria-label="Falta" />
                  )}
                  <div className="flex-1">
                    <p className="font-medium text-slate-800">{ETIQUETAS[clave]}</p>
                    <p className={req.cumple ? 'text-slate-500' : 'text-red-700'}>{req.detalle}</p>
                  </div>
                  {!req.cumple && destino && onIrA && (
                    <button
                      type="button"
                      onClick={() => onIrA(destino)}
                      data-testid={`SEMAFORO_IR_${clave.toUpperCase()}_001`}
                      className="shrink-0 rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
                    >
                      Resolver
                    </button>
                  )}
                </li>
              )
            })}
          </ul>

          <p className="text-xs text-slate-500" data-testid="SEMAFORO_MODALIDADES_001">
            Modalidades permitidas: {semaforo.modalidades_permitidas.join(', ')}
            {semaforo.alerta_roja && ' (virtual bloqueada por alerta roja)'}
          </p>
        </div>
      )}
    </section>
  )
}
