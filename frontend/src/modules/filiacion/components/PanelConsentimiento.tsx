import { ExternalLink, FileDown, Trash2, Upload } from 'lucide-react'
import { useState } from 'react'
import { mensajeDeError } from '@/api/errors'
import { useAnularConsentimiento, useConsentimientos, usePlantillaConsentimiento } from '../hooks'
import { usePermisos } from '../permisos'
import type { Consentimiento, Paciente, TipoConsentimiento } from '../types'
import { descargarBlob, formatearFechaHora, formatearTamano, motivoBloqueoClinico } from '../utils'
import ModalConsentimiento from './ModalConsentimiento'
import { AlertaFormulario, Etiquetas, ModalConfirmar, Spinner, btnIcono, btnPrimario, btnSecundario, inputCls } from './ui'

const TIPOS: Record<TipoConsentimiento, string> = {
  GENERAL: 'General',
  TELECONSULTA: 'Teleconsulta',
  TERAPIA: 'Terapia',
}

export default function PanelConsentimiento({ paciente }: { paciente: Paciente }) {
  const permisos = usePermisos()
  const { data, isLoading, error } = useConsentimientos(paciente.id_paciente)
  const plantilla = usePlantillaConsentimiento(paciente.id_paciente)
  const anular = useAnularConsentimiento(paciente.id_paciente)

  const [tipo, setTipo] = useState<TipoConsentimiento>('GENERAL')
  const [subiendo, setSubiendo] = useState(false)
  const [aAnular, setAAnular] = useState<Consentimiento | null>(null)
  const [errorPlantilla, setErrorPlantilla] = useState<string | null>(null)
  const bloqueo = motivoBloqueoClinico(paciente)

  const descargar = async () => {
    setErrorPlantilla(null)
    try {
      const blob = await plantilla.mutateAsync(tipo)
      descargarBlob(blob, `consentimiento_${paciente.codigo_paciente}_${tipo.toLowerCase()}.pdf`)
    } catch (e) {
      setErrorPlantilla(mensajeDeError(e))
    }
  }

  return (
    <section data-testid="GUI-CONSENTIMIENTO_001" className="space-y-4">
      <h2 className="text-base font-semibold text-slate-900">Consentimiento informado</h2>

      {bloqueo && (
        <div data-testid="MSG-CONSENTIMIENTO_BLOQUEADO_001" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {bloqueo}
        </div>
      )}

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <div>
          <label htmlFor="SEL_TIPO_CONSENTIMIENTO_001" className="mb-1 block text-sm font-medium text-slate-700">
            Tipo
          </label>
          <select
            id="SEL_TIPO_CONSENTIMIENTO_001"
            data-testid="SEL_TIPO_CONSENTIMIENTO_001"
            className={inputCls}
            value={tipo}
            onChange={(e) => setTipo(e.target.value as TipoConsentimiento)}
          >
            {Object.entries(TIPOS).map(([valor, etiqueta]) => (
              <option key={valor} value={valor}>
                {etiqueta}
              </option>
            ))}
          </select>
        </div>
        <button type="button" className={btnSecundario} disabled={!!bloqueo || plantilla.isPending} onClick={() => void descargar()} data-testid="BTN-PLANTILLA_PDF_001">
          {plantilla.isPending ? <Spinner className="h-4 w-4" /> : <FileDown className="h-4 w-4" />}
          1. Descargar plantilla PDF
        </button>
        {permisos.gestionar && (
          <button type="button" className={btnPrimario} disabled={!!bloqueo} onClick={() => setSubiendo(true)} data-testid="BTN-SUBIR_CONSENTIMIENTO_001">
            <Upload className="h-4 w-4" />
            2. Subir firmado
          </button>
        )}
      </div>
      <AlertaFormulario mensaje={errorPlantilla} testid="GUI-CONSENTIMIENTO_001_ERROR" />

      {isLoading && <Spinner />}
      <AlertaFormulario mensaje={error ? mensajeDeError(error) : null} />

      {data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-left text-sm" data-testid="TBL_CONSENTIMIENTOS_001">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Tipo</th>
                <th className="px-3 py-2">Versión</th>
                <th className="px-3 py-2">Estado</th>
                <th className="px-3 py-2">Firmado</th>
                <th className="px-3 py-2">Archivo</th>
                <th className="px-3 py-2">SHA-256</th>
                <th className="px-3 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-8 text-center text-slate-500" data-testid="TBL_CONSENTIMIENTOS_001_VACIO">
                    Aún no hay consentimientos firmados.
                  </td>
                </tr>
              )}
              {data.map((c) => (
                <tr key={c.id_consentimiento} data-testid={`TBL_CONSENTIMIENTOS_001_ROW_${c.id_consentimiento}`}>
                  <td className="px-3 py-2">{TIPOS[c.tipo_consentimiento]}</td>
                  <td className="px-3 py-2 font-medium">{c.version}</td>
                  <td className="px-3 py-2">
                    {c.vigente ? (
                      <Etiquetas texto="Vigente" color="bg-green-100 text-green-800" />
                    ) : (
                      <Etiquetas texto="Reemplazada" color="bg-slate-200 text-slate-700" />
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">
                    {formatearFechaHora(c.fecha_firma)}
                    <span className="block text-xs text-slate-400">{c.usuario_responsable ?? ''}</span>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    {c.url_documento ? (
                      <a
                        href={c.url_documento}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-teal-700 hover:underline"
                        data-testid="BTN-VER_CONSENTIMIENTO_001"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        Abrir
                      </a>
                    ) : (
                      '—'
                    )}
                    <span className="block text-xs text-slate-400">{formatearTamano(c.tamano_bytes)}</span>
                  </td>
                  <td className="px-3 py-2 font-mono text-xs text-slate-500" title={c.hash_integridad}>
                    {c.hash_integridad.slice(0, 12)}…
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end">
                      {permisos.anularConsentimiento && (
                        <button type="button" className={`${btnIcono} text-red-600`} onClick={() => setAAnular(c)} aria-label="Anular consentimiento" data-testid="BTN-ANULAR_CONSENTIMIENTO_001">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subiendo && <ModalConsentimiento pacienteId={paciente.id_paciente} tipoInicial={tipo} onClose={() => setSubiendo(false)} />}
      {aAnular && (
        <ModalConfirmar
          testid="MDL_ANULAR_CONSENTIMIENTO_001"
          titulo="Anular consentimiento"
          mensaje={`Se anulará lógicamente la versión ${aAnular.version} (${TIPOS[aAnular.tipo_consentimiento]}). El historial se conserva, pero el paciente dejará de tener consentimiento vigente.`}
          textoConfirmar="Anular"
          onConfirmar={() => anular.mutateAsync(aAnular.id_consentimiento)}
          onClose={() => setAAnular(null)}
        />
      )}
    </section>
  )
}
