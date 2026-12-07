import { useState } from 'react'
import { Download, Trash2, Upload } from 'lucide-react'
import { Aviso, Cargando } from '@/modules/citas/components/ui'
import { descargarDocumento } from '../api'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useBajaDocumento, useDocumentos } from '../hooks'
import type { PermisosHC } from '../permisos'
import type { DocumentoComp } from '../types'
import { formatoBytes, formatoFechaHora } from '../utils'
import ModalSubirDocumento from './ModalSubirDocumento'
import { BloqueErrorHC, Boton, ModalConfirmacionHC } from './ui'

const ETIQUETA_TIPO = { LABORATORIO: 'Laboratorio', IMAGEN: 'Imagen', INFORME_ESCOLAR: 'Informe escolar', INFORME_TERAPIA: 'Informe de terapia' } as const

export default function PanelDocumentos({ pacienteId, permisos, tieneHistoria }: { pacienteId: string; permisos: PermisosHC; tieneHistoria: boolean }) {
  const [pagina, setPagina] = useState(1)
  const { data, isLoading, isError } = useDocumentos(pacienteId, pagina)
  const baja = useBajaDocumento()
  const [subiendo, setSubiendo] = useState(false)
  const [aBorrar, setABorrar] = useState<DocumentoComp | null>(null)
  const [error, setError] = useState<ErrorHC | null>(null)
  const [descargando, setDescargando] = useState<string | null>(null)

  const descargar = async (d: DocumentoComp) => {
    setError(null)
    setDescargando(d.id_documento)
    try {
      await descargarDocumento(d.id_documento, d.titulo)
    } catch (e) {
      setError(interpretarErrorHC(e))
    } finally {
      setDescargando(null)
    }
  }

  if (isLoading) return <Cargando texto="Cargando documentos…" />
  if (isError) return <Aviso tipo="alerta" testId="ERR_DOCUMENTOS_001">No se pudieron cargar los documentos.</Aviso>
  const filas = data?.results ?? []

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        {permisos.puedeAdjuntarDocumentos && (
          <Boton data-testid="BTN_SUBIR_DOCUMENTO_001" variante="primario" disabled={!tieneHistoria} title={tieneHistoria ? undefined : 'El expediente se abre con la primera evolución'} onClick={() => setSubiendo(true)}>
            <Upload className="h-4 w-4" /> Subir documento
          </Boton>
        )}
      </div>
      <BloqueErrorHC error={error} testId="ERR_DOCUMENTOS_ACCION_001" />
      {filas.length === 0 ? (
        <p data-testid="MSG_SIN_DOCUMENTOS_001" className="py-6 text-center text-sm text-slate-500">No hay documentos complementarios.</p>
      ) : (
        <ul data-testid="LST_DOCUMENTOS_001" className="divide-y divide-slate-100 rounded-md border border-slate-200">
          {filas.map((d) => (
            <li key={d.id_documento} data-testid={`FILA_DOC_${d.id_documento.slice(0, 8)}`} className="flex flex-wrap items-center gap-3 px-3 py-2 text-sm">
              <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-600">{ETIQUETA_TIPO[d.tipo_documento]}</span>
              <span className="min-w-0 flex-1 truncate font-medium text-slate-800">{d.titulo}</span>
              <span className="text-xs text-slate-500">
                {formatoBytes(d.tamano_bytes)} · {formatoFechaHora(d.fecha_subida)}
              </span>
              <Boton data-testid={`BTN_DESCARGAR_DOC_${d.id_documento.slice(0, 8)}`} cargando={descargando === d.id_documento} onClick={() => void descargar(d)}>
                <Download className="h-4 w-4" /> Descargar
              </Boton>
              {permisos.puedeAdjuntarDocumentos && (
                <Boton data-testid={`BTN_BAJA_DOC_${d.id_documento.slice(0, 8)}`} variante="fantasma" aria-label={`Dar de baja ${d.titulo}`} onClick={() => setABorrar(d)}>
                  <Trash2 className="h-4 w-4" />
                </Boton>
              )}
            </li>
          ))}
        </ul>
      )}
      {data && data.count > 25 && (
        <div className="flex justify-between text-sm text-slate-600">
          <Boton data-testid="BTN_DOC_ANTERIOR_001" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)}>Anterior</Boton>
          <span>Página {pagina}</span>
          <Boton data-testid="BTN_DOC_SIGUIENTE_001" disabled={!data.next} onClick={() => setPagina((p) => p + 1)}>Siguiente</Boton>
        </div>
      )}

      {subiendo && <ModalSubirDocumento pacienteId={pacienteId} onClose={() => setSubiendo(false)} />}
      {aBorrar && (
        <ModalConfirmacionHC
          testId="MDL_BAJA_DOC_001"
          titulo="Dar de baja el documento"
          peligro
          textoConfirmar="Dar de baja"
          mensaje={`“${aBorrar.titulo}” dejará de mostrarse en el expediente (baja lógica; queda en la bitácora). Solo quien lo subió o el Gerente General puede hacerlo.`}
          onConfirmar={async () => {
            await baja.mutateAsync({ documentoId: aBorrar.id_documento, pacienteId })
            setABorrar(null)
          }}
          onClose={() => setABorrar(null)}
        />
      )}
    </div>
  )
}
