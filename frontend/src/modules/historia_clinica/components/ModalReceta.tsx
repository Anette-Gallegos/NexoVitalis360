import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useFieldArray, useForm } from 'react-hook-form'
import { Plus, Trash2 } from 'lucide-react'
import { descargarRecetaPdf } from '../api'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useEmitirReceta } from '../hooks'
import { esquemaReceta, type FormReceta } from '../schemas'
import type { Evolucion, Receta } from '../types'
import { Aviso } from '@/modules/citas/components/ui'
import { BloqueErrorHC, Boton, Campo, ConfirmarDescarte, Modal, claseInput, useCierreSeguro } from './ui'

const MEDICAMENTO_VACIO: FormReceta['medicamentos'][number] = {
  nombre_generico: '',
  concentracion: '',
  forma_farmaceutica: '',
  dosis: '',
  frecuencia: '',
  duracion_dias: 5,
  via_administracion: 'Oral',
}

interface Props {
  evolucion: Evolucion
  pacienteId: string
  onClose: () => void
}

/** MDL_RECETA_MEDICA_001: Medicina emite receta farmacológica; el resto de áreas, indicaciones terapéuticas. */
export default function ModalReceta({ evolucion, pacienteId, onClose }: Props) {
  const esPrescriptor = evolucion.especialidad.area_clinica === 'MEDICINA'
  const emitir = useEmitirReceta()
  const [error, setError] = useState<ErrorHC | null>(null)
  const [emitida, setEmitida] = useState<Receta | null>(null)
  const [descargando, setDescargando] = useState(false)

  const form = useForm<FormReceta>({
    resolver: zodResolver(esquemaReceta),
    defaultValues: { medicamentos: esPrescriptor ? [{ ...MEDICAMENTO_VACIO }] : [], indicaciones_generales: '' },
  })
  const { register, control, handleSubmit, formState } = form
  const { fields, append, remove } = useFieldArray({ control, name: 'medicamentos' })
  const { errors, isDirty } = formState

  const cierre = useCierreSeguro({ hayCambios: isDirty && !emitida, enCurso: emitir.isPending, onClose })

  const enviar = handleSubmit(async (v) => {
    setError(null)
    try {
      const receta = await emitir.mutateAsync({
        evolucionId: evolucion.id_evolucion,
        pacienteId,
        cuerpo: { medicamentos_posologia: esPrescriptor ? v.medicamentos : [], indicaciones_generales: v.indicaciones_generales },
      })
      setEmitida(receta)
    } catch (e) {
      setError(interpretarErrorHC(e))
    }
  })

  const descargar = async (id: string) => {
    setDescargando(true)
    setError(null)
    try {
      await descargarRecetaPdf(id)
    } catch (e) {
      setError(interpretarErrorHC(e))
    } finally {
      setDescargando(false)
    }
  }

  const errMed = (i: number, campo: keyof FormReceta['medicamentos'][number]) => errors.medicamentos?.[i]?.[campo]?.message

  return (
    <>
      <Modal
        titulo={esPrescriptor ? 'Receta médica' : 'Indicaciones y pautas terapéuticas'}
        testId="MDL_RECETA_MEDICA_001"
        onClose={emitida ? onClose : cierre.solicitarCierre}
        ancho="max-w-4xl"
        pie={
          emitida ? (
            <>
              <Boton data-testid="BTN_DESCARGAR_RECETA_EMITIDA_003" variante="primario" cargando={descargando} onClick={() => void descargar(emitida.id_receta)}>
                Descargar PDF
              </Boton>
              <Boton data-testid="BTN_CERRAR_RECETA_003" onClick={onClose}>
                Cerrar
              </Boton>
            </>
          ) : (
            <>
              <Boton data-testid="BTN_CANCELAR_RECETA_003" onClick={cierre.solicitarCierre} disabled={emitir.isPending}>
                Cancelar
              </Boton>
              <Boton data-testid="BTN_EMITIR_RECETA_003" variante="primario" cargando={emitir.isPending} onClick={() => void enviar()}>
                Emitir y generar PDF
              </Boton>
            </>
          )
        }
      >
        <p className="text-sm text-slate-500">
          Sesión #{evolucion.nro_sesion_consecutivo} · {evolucion.especialidad.nombre}. El PDF se genera en el servidor con hash SHA-256 de integridad.
        </p>

        {emitida ? (
          <Aviso tipo="exito" testId="AVISO_RECETA_EMITIDA">
            Documento emitido. Quedó registrado con su hash de integridad y puede descargarse en cualquier momento desde la pestaña Recetas.
          </Aviso>
        ) : (
          <form onSubmit={(e) => void enviar(e)} className="space-y-4" noValidate>
            {esPrescriptor ? (
              <section data-testid="LST_MEDICAMENTOS_003" className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-800">Medicamentos</h3>
                  <Boton data-testid="BTN_AGREGAR_MEDICAMENTO_003" onClick={() => append({ ...MEDICAMENTO_VACIO })}>
                    <Plus className="h-4 w-4" /> Agregar medicamento
                  </Boton>
                </div>
                {fields.length === 0 && <p className="text-sm text-slate-500">Sin medicamentos: se emitirán solo indicaciones generales.</p>}
                {fields.map((f, i) => (
                  <div key={f.id} data-testid={`FILA_MEDICAMENTO_003_${i}`} className="rounded-md border border-slate-200 p-3">
                    <div className="grid gap-2 sm:grid-cols-6">
                      <Campo etiqueta="Nombre genérico" requerido error={errMed(i, 'nombre_generico')} className="sm:col-span-3">
                        <input data-testid={`FLD_MED_NOMBRE_003_${i}`} className={claseInput} {...register(`medicamentos.${i}.nombre_generico`)} />
                      </Campo>
                      <Campo etiqueta="Concentración" requerido error={errMed(i, 'concentracion')} className="sm:col-span-1">
                        <input data-testid={`FLD_MED_CONCENTRACION_003_${i}`} className={claseInput} placeholder="120 mg/5 mL" {...register(`medicamentos.${i}.concentracion`)} />
                      </Campo>
                      <Campo etiqueta="Forma farmacéutica" requerido error={errMed(i, 'forma_farmaceutica')} className="sm:col-span-2">
                        <input data-testid={`FLD_MED_FORMA_003_${i}`} className={claseInput} placeholder="Jarabe, tableta…" {...register(`medicamentos.${i}.forma_farmaceutica`)} />
                      </Campo>
                      <Campo etiqueta="Dosis" requerido error={errMed(i, 'dosis')} className="sm:col-span-2">
                        <input data-testid={`FLD_MED_DOSIS_003_${i}`} className={claseInput} {...register(`medicamentos.${i}.dosis`)} />
                      </Campo>
                      <Campo etiqueta="Frecuencia" requerido error={errMed(i, 'frecuencia')} className="sm:col-span-2">
                        <input data-testid={`FLD_MED_FRECUENCIA_003_${i}`} className={claseInput} placeholder="Cada 8 horas" {...register(`medicamentos.${i}.frecuencia`)} />
                      </Campo>
                      <Campo etiqueta="Duración (días)" requerido error={errMed(i, 'duracion_dias')} className="sm:col-span-1">
                        <input data-testid={`FLD_MED_DURACION_003_${i}`} type="number" min={1} max={365} className={claseInput} {...register(`medicamentos.${i}.duracion_dias`, { valueAsNumber: true })} />
                      </Campo>
                      <Campo etiqueta="Vía" requerido error={errMed(i, 'via_administracion')} className="sm:col-span-1">
                        <input data-testid={`FLD_MED_VIA_003_${i}`} className={claseInput} {...register(`medicamentos.${i}.via_administracion`)} />
                      </Campo>
                    </div>
                    <div className="mt-2 text-right">
                      <Boton data-testid={`BTN_QUITAR_MEDICAMENTO_003_${i}`} variante="fantasma" onClick={() => remove(i)}>
                        <Trash2 className="h-4 w-4" /> Quitar
                      </Boton>
                    </div>
                  </div>
                ))}
              </section>
            ) : (
              <Aviso tipo="info" testId="AVISO_NO_PRESCRIPTOR">
                Su especialidad no emite recetas farmacológicas: se generará un documento de indicaciones y pautas terapéuticas.
              </Aviso>
            )}

            <Campo etiqueta="Indicaciones generales (medidas generales y signos de alarma)" requerido error={errors.indicaciones_generales?.message}>
              <textarea data-testid="TXA_INDICACIONES_RECETA_003" rows={5} className={claseInput} {...register('indicaciones_generales')} />
            </Campo>
          </form>
        )}

        <BloqueErrorHC error={error} testId="ERR_RECETA_003" />
      </Modal>
      {cierre.confirmando && <ConfirmarDescarte testId="MDL_DESCARTAR_RECETA_001" onDescartar={cierre.descartar} onSeguir={cierre.seguirEditando} />}
    </>
  )
}
