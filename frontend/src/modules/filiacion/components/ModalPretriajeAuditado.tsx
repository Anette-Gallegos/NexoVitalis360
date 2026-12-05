import { mensajeDeError } from '@/api/errors'
import { usePretriajeAuditado } from '../hooks'
import { etiquetaCondicion, formatearFechaHoraUTC } from '../utils'
import { AlertaFormulario, BadgeClasificacion, Campo, Etiquetas, Modal, Spinner, btnSecundario, inputCls } from './ui'

interface Props {
  idPretriaje: string
  onClose: () => void
}

function Lectura({ etiqueta, testid, valor }: { etiqueta: string; testid: string; valor: string | number | null | undefined }) {
  return (
    <Campo etiqueta={etiqueta} htmlFor={testid}>
      <input id={testid} data-testid={testid} className={inputCls} value={valor ?? '—'} readOnly tabIndex={-1} />
    </Campo>
  )
}

export default function ModalPretriajeAuditado({ idPretriaje, onClose }: Props) {
  const { data, isLoading, error } = usePretriajeAuditado(idPretriaje)

  return (
    <Modal testid="MDL_TRIAJE_002" titulo="Consulta de pre-triaje (solo lectura)" onClose={onClose} ancho="max-w-3xl">
      {isLoading && <Spinner />}
      <AlertaFormulario mensaje={error ? mensajeDeError(error) : null} testid="MDL_TRIAJE_002_ERROR" />

      {data && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <BadgeClasificacion valor={data.clasificacion_urgencia} />
            {data.alerta_roja && (
              <span className="rounded bg-red-600 px-2 py-0.5 text-xs font-bold uppercase text-white" data-testid="MDL_TRIAJE_002_ALERTA">
                Alerta roja
              </span>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Lectura etiqueta="Temperatura (°C)" testid="FLD_TEMP_001" valor={data.temperatura_c} />
            <Lectura etiqueta="Presión arterial" testid="FLD_BP_001" valor={data.presion_arterial || null} />
            <Lectura etiqueta="Frecuencia cardíaca (lpm)" testid="FLD_HEART_RATE_001" valor={data.frecuencia_cardiaca} />
            <Lectura etiqueta="Saturación O₂ (%)" testid="FLD_SAT_O2_001" valor={data.saturacion_o2} />
            <Lectura etiqueta="Peso (kg)" testid="FLD_PESO_001" valor={data.peso_kg} />
            <Lectura etiqueta="Talla (cm)" testid="FLD_TALLA_001" valor={data.talla_cm} />
            <Lectura etiqueta="IMC" testid="FLD_IMC_001" valor={data.imc} />
            <Lectura etiqueta="Nivel de riesgo" testid="FLD_RISK_LEVEL_001" valor={data.clasificacion_urgencia} />
          </div>

          <div data-testid="CHK_RIESGO_GRUPO_001">
            <p className="mb-1 text-sm font-medium text-slate-700">Condiciones de riesgo</p>
            {data.condiciones_riesgo.length === 0 ? (
              <p className="text-sm text-slate-500">Ninguna registrada.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {data.condiciones_riesgo.map((c) => (
                  <Etiquetas
                    key={c}
                    texto={etiquetaCondicion(c)}
                    color={data.condiciones_criticas.includes(c) ? 'bg-red-100 text-red-800' : 'bg-slate-100 text-slate-700'}
                  />
                ))}
              </div>
            )}
          </div>

          <Campo etiqueta="Antecedentes" htmlFor="TXA_ANTECEDENTES_001">
            <textarea id="TXA_ANTECEDENTES_001" data-testid="TXA_ANTECEDENTES_001" className={inputCls} rows={2} value={data.antecedentes || '—'} readOnly tabIndex={-1} />
          </Campo>
          <Campo etiqueta="Observaciones" htmlFor="FLD_OBS_001">
            <textarea id="FLD_OBS_001" data-testid="FLD_OBS_001" className={inputCls} rows={3} value={data.observaciones || '—'} readOnly tabIndex={-1} />
          </Campo>

          <section data-testid="BLK_AUDITORIA_001" className="rounded-md border border-slate-200 bg-slate-50 p-3 text-sm">
            <h3 className="mb-2 font-semibold text-slate-800">Auditoría</h3>
            <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
              <dt className="text-slate-500">id_pretriaje</dt>
              <dd className="break-all font-mono text-xs" data-testid="AUD_ID_PRETRIAJE_001">{data.auditoria.id_pretriaje}</dd>
              <dt className="text-slate-500">usuario_responsable</dt>
              <dd data-testid="AUD_USUARIO_001">{data.auditoria.usuario_responsable ?? '—'}</dd>
              <dt className="text-slate-500">fecha_registro</dt>
              <dd data-testid="AUD_FECHA_001">{formatearFechaHoraUTC(data.auditoria.fecha_registro)}</dd>
            </dl>
            {data.auditoria.historial.length > 0 && (
              <ul className="mt-3 space-y-1 border-t border-slate-200 pt-2 text-xs text-slate-600" data-testid="AUD_HISTORIAL_001">
                {data.auditoria.historial.map((h, i) => (
                  <li key={`${h.timestamp_utc}-${i}`}>
                    {formatearFechaHoraUTC(h.timestamp_utc)} · {h.operacion} · {h.usuario ?? 'sistema'}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      <div className="mt-4 flex justify-end border-t border-slate-200 pt-4">
        <button type="button" className={btnSecundario} onClick={onClose} data-testid="BTN-CERRAR_TRIAJE_002">
          Cerrar
        </button>
      </div>
    </Modal>
  )
}
