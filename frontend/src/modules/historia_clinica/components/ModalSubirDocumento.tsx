import { useRef, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useEvolucionesTodas, useSubirDocumento } from '../hooks'
import { MAX_ARCHIVO_BYTES, TIPOS_ARCHIVO_PERMITIDOS, esquemaDocumento, type FormDocumento } from '../schemas'
import { formatoBytes } from '../utils'
import { BloqueErrorHC, Boton, Campo, ConfirmarDescarte, Modal, claseInput, useCierreSeguro } from './ui'

interface Props {
  pacienteId: string
  onClose: () => void
}

/** MDL_SUBIR_DOC_001: PDF / JPG / PNG de hasta 15 MB (el backend valida además la firma real del archivo). */
export default function ModalSubirDocumento({ pacienteId, onClose }: Props) {
  const subir = useSubirDocumento()
  const { data: evoluciones = [] } = useEvolucionesTodas(pacienteId)
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errorArchivo, setErrorArchivo] = useState<string | undefined>()
  const [progreso, setProgreso] = useState(0)
  const [error, setError] = useState<ErrorHC | null>(null)
  const inputArchivo = useRef<HTMLInputElement>(null)

  const form = useForm<FormDocumento>({
    resolver: zodResolver(esquemaDocumento),
    defaultValues: { tipo_documento: 'LABORATORIO', titulo: '', id_evolucion: '' },
  })
  const { register, handleSubmit, formState } = form
  const { errors, isDirty } = formState

  const cierre = useCierreSeguro({ hayCambios: isDirty || archivo !== null, enCurso: subir.isPending, onClose })

  const elegirArchivo = (f: File | null) => {
    setErrorArchivo(undefined)
    if (f && !TIPOS_ARCHIVO_PERMITIDOS.includes(f.type)) {
      setErrorArchivo('Solo se admiten archivos PDF, JPG o PNG.')
      setArchivo(null)
      return
    }
    if (f && f.size > MAX_ARCHIVO_BYTES) {
      setErrorArchivo(`El archivo pesa ${formatoBytes(f.size)} y el máximo es 15 MB.`)
      setArchivo(null)
      return
    }
    setArchivo(f)
  }

  const enviar = handleSubmit(async (v) => {
    setError(null)
    if (!archivo) {
      setErrorArchivo('Seleccione el archivo a adjuntar.')
      return
    }
    const fd = new FormData()
    fd.append('tipo_documento', v.tipo_documento)
    fd.append('titulo', v.titulo)
    fd.append('archivo', archivo)
    if (v.id_evolucion) fd.append('id_evolucion', v.id_evolucion)
    setProgreso(0)
    try {
      await subir.mutateAsync({ pacienteId, formData: fd, onProgreso: setProgreso })
      onClose()
    } catch (e) {
      setError(interpretarErrorHC(e))
    }
  })

  return (
    <>
      <Modal
        titulo="Subir documento complementario"
        testId="MDL_SUBIR_DOC_001"
        onClose={cierre.solicitarCierre}
        ancho="max-w-xl"
        pie={
          <>
            <Boton data-testid="BTN_CANCELAR_DOC_003" onClick={cierre.solicitarCierre} disabled={subir.isPending}>
              Cancelar
            </Boton>
            <Boton data-testid="BTN_SUBIR_DOC_003" variante="primario" cargando={subir.isPending} onClick={() => void enviar()}>
              Subir documento
            </Boton>
          </>
        }
      >
        <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
          <Campo etiqueta="Tipo de documento" requerido error={errors.tipo_documento?.message}>
            <select data-testid="SEL_TIPO_DOC_003" className={claseInput} {...register('tipo_documento')}>
              <option value="LABORATORIO">Laboratorio</option>
              <option value="IMAGEN">Imagen</option>
              <option value="INFORME_ESCOLAR">Informe escolar</option>
              <option value="INFORME_TERAPIA">Informe de terapia</option>
            </select>
          </Campo>
          <Campo etiqueta="Título" requerido error={errors.titulo?.message}>
            <input data-testid="FLD_TITULO_DOC_003" className={claseInput} placeholder="Ej. Hemograma completo 03/2026" {...register('titulo')} />
          </Campo>
          <Campo etiqueta="Vincular a una sesión" opcional>
            <select data-testid="SEL_EVOLUCION_DOC_003" className={claseInput} {...register('id_evolucion')}>
              <option value="">Sin vincular</option>
              {evoluciones.map((e) => (
                <option key={e.id_evolucion} value={e.id_evolucion}>
                  Sesión #{e.nro_sesion_consecutivo} · {e.especialidad.nombre}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Archivo (PDF, JPG o PNG · máx. 15 MB)" requerido error={errorArchivo}>
            <input
              ref={inputArchivo}
              data-testid="FLD_ARCHIVO_DOC_003"
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              className="block w-full text-sm text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-teal-50 file:px-3 file:py-1.5 file:text-teal-700"
              onChange={(e) => elegirArchivo(e.target.files?.[0] ?? null)}
            />
          </Campo>
          {archivo && (
            <p data-testid="MSG_ARCHIVO_ELEGIDO_003" className="text-xs text-slate-500">
              {archivo.name} · {formatoBytes(archivo.size)}
            </p>
          )}
          {subir.isPending && (
            <div role="progressbar" aria-valuenow={progreso} aria-valuemin={0} aria-valuemax={100} data-testid="PRG_SUBIDA_DOC_003" className="h-2 overflow-hidden rounded bg-slate-100">
              <div className="h-full bg-teal-600 transition-all" style={{ width: `${progreso}%` }} />
            </div>
          )}
        </form>
        <BloqueErrorHC error={error} testId="ERR_DOC_003" />
      </Modal>
      {cierre.confirmando && <ConfirmarDescarte testId="MDL_DESCARTAR_DOC_001" onDescartar={cierre.descartar} onSeguir={cierre.seguirEditando} />}
    </>
  )
}
