import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { mensajeDeError } from '@/api/errors'
import { useSubirConsentimiento } from '../hooks'
import { consentimientoSchema, type ConsentimientoForm } from '../schemas'
import type { TipoConsentimiento } from '../types'
import { formatearTamano } from '../utils'
import { AlertaFormulario, Campo, Modal, btnPrimario, btnSecundario, inputCls, useCierreSeguro } from './ui'

interface Props {
  pacienteId: string
  tipoInicial?: TipoConsentimiento
  onClose: () => void
}

export default function ModalConsentimiento({ pacienteId, tipoInicial = 'GENERAL', onClose }: Props) {
  const subir = useSubirConsentimiento(pacienteId)
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null)
  const [progreso, setProgreso] = useState(0)

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<ConsentimientoForm>({
    resolver: zodResolver(consentimientoSchema),
    defaultValues: { tipo_consentimiento: tipoInicial },
    mode: 'onChange',
  })

  const cerrar = useCierreSeguro(isDirty, isSubmitting, onClose)
  const archivo = watch('archivo') as File | undefined

  const enviar = handleSubmit(async (v) => {
    setErrorGeneral(null)
    setProgreso(0)
    try {
      await subir.mutateAsync({ archivo: v.archivo, tipo: v.tipo_consentimiento, onProgreso: setProgreso })
      onClose()
    } catch (e) {
      setErrorGeneral(mensajeDeError(e))
    }
  })

  return (
    <Modal testid="MDL_CONSENTIMIENTO_001" titulo="Cargar consentimiento firmado" onClose={cerrar} ancho="max-w-lg">
      <form onSubmit={(e) => void enviar(e)} noValidate className="space-y-4">
        <p className="rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-600">
          Suba el documento firmado por el apoderado (PDF, JPG o PNG, máximo 10 MB). Cada carga genera una nueva
          versión; las anteriores se conservan en el historial.
        </p>
        <AlertaFormulario mensaje={errorGeneral} testid="MDL_CONSENTIMIENTO_001_ERROR" />

        <Campo etiqueta="Tipo de consentimiento" htmlFor="SEL_TIPO_CONSENTIMIENTO_002" requerido>
          <select id="SEL_TIPO_CONSENTIMIENTO_002" data-testid="SEL_TIPO_CONSENTIMIENTO_002" className={inputCls} {...register('tipo_consentimiento')}>
            <option value="GENERAL">General</option>
            <option value="TELECONSULTA">Teleconsulta</option>
            <option value="TERAPIA">Terapia</option>
          </select>
        </Campo>

        <Campo etiqueta="Documento firmado" htmlFor="FLD_ARCHIVO_CONSENTIMIENTO_001" requerido error={errors.archivo?.message}>
          <input
            id="FLD_ARCHIVO_CONSENTIMIENTO_001"
            data-testid="FLD_ARCHIVO_CONSENTIMIENTO_001"
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-teal-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-teal-700 hover:file:bg-teal-100"
            onChange={(e) => {
              const f = e.target.files?.[0]
              setValue('archivo', f as File, { shouldDirty: true, shouldValidate: true })
            }}
          />
          {archivo instanceof File && (
            <p className="mt-1 text-xs text-slate-500" data-testid="MDL_CONSENTIMIENTO_001_ARCHIVO">
              {archivo.name} · {formatearTamano(archivo.size)}
            </p>
          )}
        </Campo>

        {isSubmitting && (
          <div aria-label="Progreso de carga" data-testid="MDL_CONSENTIMIENTO_001_PROGRESO">
            <div className="h-2 w-full overflow-hidden rounded bg-slate-200">
              <div className="h-full bg-teal-600 transition-all" style={{ width: `${progreso}%` }} />
            </div>
            <p className="mt-1 text-xs text-slate-500">{progreso}%</p>
          </div>
        )}

        <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
          <button type="button" className={btnSecundario} onClick={cerrar} disabled={isSubmitting} data-testid="BTN-CANCELAR_CONSENTIMIENTO_001">
            Cancelar
          </button>
          <button type="submit" className={btnPrimario} disabled={isSubmitting} data-testid="BTN-GUARDAR_CONSENTIMIENTO_001">
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            Subir consentimiento
          </button>
        </div>
      </form>
    </Modal>
  )
}
