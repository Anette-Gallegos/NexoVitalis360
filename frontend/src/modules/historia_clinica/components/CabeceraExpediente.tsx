import { AlertTriangle, ShieldAlert } from 'lucide-react'
import type { Expediente } from '../types'
import { formatoFechaHora } from '../utils'

/** Cabecera fija del expediente (GUI-EHR_EXPEDIENTE_001): identificación, alergias y banner de Alerta Roja. */
export default function CabeceraExpediente({ expediente }: { expediente: Expediente }) {
  const { cabecera, alerta_roja: alerta, contenido } = expediente
  const sv = alerta.signos_vitales
  return (
    <header data-testid="HDR_EXPEDIENTE_001" className="sticky top-0 z-20 space-y-2 border-b border-slate-200 bg-white/95 p-4 backdrop-blur">
      {alerta.activa && (
        <div role="alert" data-testid="BNR_ALERTA_ROJA_001" className="rounded-md border border-red-300 bg-red-600 px-3 py-2 text-white">
          <p className="flex items-center gap-2 text-sm font-semibold">
            <ShieldAlert className="h-5 w-5" /> ALERTA ROJA ACTIVA
            {alerta.fecha_registro && <span className="font-normal opacity-90">· pre-triaje del {formatoFechaHora(alerta.fecha_registro)}</span>}
          </p>
          {sv && (
            <p data-testid="TXT_SIGNOS_VITALES_001" className="mt-1 text-xs">
              T° {sv.temperatura_c ?? '—'} °C · FC {sv.frecuencia_cardiaca ?? '—'} lpm · SpO₂ {sv.saturacion_o2 ?? '—'} % · PA {sv.presion_arterial || '—'} · Peso {sv.peso_kg ?? '—'} kg · Talla {sv.talla_cm ?? '—'} cm
            </p>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 data-testid="TXT_NOMBRE_PACIENTE_001" className="text-xl font-semibold text-slate-900">
            {cabecera.nombre_completo}
          </h1>
          <p className="text-sm text-slate-600">
            <span data-testid="TXT_NRO_EXPEDIENTE_001" className="font-mono font-semibold">
              {cabecera.nro_expediente_clinico ?? 'Sin historia clínica'}
            </span>
            {' · '}
            {cabecera.tipo_documento} {cabecera.nro_documento}
            {' · '}
            {cabecera.edad || 'Edad no registrada'}
            {cabecera.tipo_sangre ? ` · Sangre ${cabecera.tipo_sangre}` : ''}
          </p>
        </div>
        {cabecera.caso_psicologico_complejo && (
          <span data-testid="BADGE_CASO_COMPLEJO_001" className="rounded-full border border-purple-300 bg-purple-50 px-2 py-0.5 text-xs font-medium text-purple-800">
            Caso psicológico complejo
          </span>
        )}
      </div>

      {contenido === 'COMPLETO' && (
        <p
          data-testid="TXT_ALERGIAS_001"
          className={`flex items-start gap-2 rounded-md border px-3 py-1.5 text-sm ${
            cabecera.alergias_cronicas ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-slate-200 bg-slate-50 text-slate-500'
          }`}
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <strong>Alergias crónicas:</strong> {cabecera.alergias_cronicas || 'ninguna registrada'}
          </span>
        </p>
      )}
      {contenido === 'SOLO_METADATOS' && (
        <p data-testid="MSG_VISTA_ADMINISTRATIVA_001" className="rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-600">
          Vista administrativa: el contenido clínico no es visible para su rol.
        </p>
      )}
    </header>
  )
}
