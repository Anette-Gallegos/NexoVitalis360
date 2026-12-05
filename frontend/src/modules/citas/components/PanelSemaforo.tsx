import { CheckCircle2, Loader2, ShieldAlert, XCircle } from 'lucide-react'
import type { ErrorCitas } from '../errors'
import type { Precondiciones } from '../types'

const ETIQUETAS: Record<string, string> = {
  PACIENTE_NO_HABILITADO: 'Paciente activo o en reingreso',
  SIN_APODERADO: 'Apoderado legal activo vinculado',
  SIN_CONSENTIMIENTO: 'Consentimiento informado firmado y vigente',
  SIN_PRETRIAJE: 'Pre-triaje clínico vigente',
  ALERTA_ROJA_MODALIDAD: 'Modalidad compatible con la Alerta Roja',
  DOMICILIO_SIN_DIRECCION: 'Dirección de domicilio',
  DOMICILIO_SIN_COBERTURA: 'Cobertura domiciliaria',
  SIN_RESPALDO_FINANCIERO: 'Respaldo financiero (paquete o pago)',
  PAGO_NO_VALIDADO: 'Pago validado',
}

interface Props {
  hayPaciente: boolean
  haySlot: boolean
  cargando: boolean
  datos?: Precondiciones
  error: ErrorCitas | null
}

/** Semáforo PKG-01: precondiciones de ILA-0017 evaluadas por el backend (fuente de verdad). */
export default function PanelSemaforo({ hayPaciente, haySlot, cargando, datos, error }: Props) {
  if (!hayPaciente || !haySlot) {
    return (
      <p
        data-testid="SEMAFORO_PKG01_002"
        className="rounded-md border border-dashed border-slate-300 px-3 py-2 text-xs text-slate-500"
      >
        Seleccione paciente y franja para evaluar el semáforo de habilitación (PKG-01).
      </p>
    )
  }
  if (cargando && !datos) {
    return (
      <p data-testid="SEMAFORO_PKG01_002" className="flex items-center gap-2 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Evaluando habilitación del paciente…
      </p>
    )
  }
  if (error) {
    return (
      <p data-testid="SEMAFORO_PKG01_002" className="text-sm text-rose-700">
        No se pudo evaluar el semáforo: {error.titulo}
      </p>
    )
  }
  if (!datos) return null

  const fallos = datos.verificaciones.filter((v) => !v.ok)
  return (
    <div data-testid="SEMAFORO_PKG01_002" className="space-y-2">
      {datos.alerta_roja && (
        <div
          role="alert"
          data-testid="ALERTA_ROJA_002"
          className="flex items-start gap-2 rounded-md border border-rose-400 bg-rose-50 px-3 py-2 text-sm font-medium text-rose-800"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          Alerta Roja en el pre-triaje: solo se permite atención PRESENCIAL y se notificará al especialista.
        </div>
      )}
      <div
        className={`rounded-md border px-3 py-2 ${
          datos.ok ? 'border-emerald-300 bg-emerald-50' : 'border-amber-300 bg-amber-50'
        }`}
      >
        <p
          data-testid="SEMAFORO_ESTADO_002"
          className={`text-sm font-semibold ${datos.ok ? 'text-emerald-800' : 'text-amber-900'}`}
        >
          {datos.ok ? 'Paciente habilitado para agendar' : `Habilitación incompleta (${fallos.length} pendiente${fallos.length === 1 ? '' : 's'})`}
        </p>
        <ul className="mt-1 space-y-1">
          {datos.verificaciones.map((v) => (
            <li key={v.codigo} data-testid={`SEMAFORO_${v.codigo}`} className="flex items-start gap-2 text-xs">
              {v.ok ? (
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
              ) : (
                <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
              )}
              <span className={v.ok ? 'text-slate-700' : 'text-rose-800'}>
                {v.ok ? (ETIQUETAS[v.codigo] ?? v.codigo) : v.mensaje}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}