import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Trash2 } from 'lucide-react'
import { interpretarErrorHC, type ErrorHC } from '../errores'
import { useAsignarDiagnostico, useEditarEvolucion, useEvolucion, useFirmarCerrar, useQuitarDiagnostico } from '../hooks'
import { PLANTILLAS, construirDatos, valoresDatosIniciales, type ValoresDatos } from '../plantillas'
import { esquemaFirmaEvolucion } from '../schemas'
import type { Evolucion } from '../types'
import { ETIQUETA_AREA, formatoFechaCivil, formatoFechaHora, useAhora } from '../utils'
import BuscadorCie10 from './BuscadorCie10'
import {
  BloqueErrorHC,
  Boton,
  Campo,
  ConfirmarDescarte,
  EstadoEvolucion,
  Modal,
  ModalConfirmacionHC,
  claseInput,
  evolucionEditable,
  useCierreSeguro,
} from './ui'
import { Aviso } from '@/modules/citas/components/ui'

interface FormEvolucion {
  anamnesis: string
  examen_fisico_mental: string
  plan_terapeutico: string
  notas_libres: string
  datos: ValoresDatos
}

interface Props {
  evolucion: Evolucion
  pacienteId: string
  soloLectura?: boolean
  onClose: () => void
}

const ETIQUETA_TIPO = { PRESUNTIVO: 'Presuntivo', DEFINITIVO: 'Definitivo', REPETIDO: 'Repetido' } as const

/** MDL_EVOLUCION_SESION_001: formulario híbrido (estructurado por especialidad + notas libres). */
export default function ModalEvolucion({ evolucion: inicial, pacienteId, soloLectura = false, onClose }: Props) {
  const { data: evo = inicial } = useEvolucion(inicial.id_evolucion, inicial)
  const ahora = useAhora()
  const area = evo.especialidad.area_clinica
  const plantilla = PLANTILLAS[area] ?? []
  const completo = evo.contenido === 'COMPLETO'
  const editable = !soloLectura && completo && evolucionEditable(evo, ahora)
  const puedeFirmar = !soloLectura && completo && !evo.firmado_cerrado

  const editar = useEditarEvolucion()
  const firmar = useFirmarCerrar()
  const asignar = useAsignarDiagnostico()
  const quitar = useQuitarDiagnostico()

  const form = useForm<FormEvolucion>({
    defaultValues: {
      anamnesis: inicial.anamnesis ?? '',
      examen_fisico_mental: inicial.examen_fisico_mental ?? '',
      plan_terapeutico: inicial.plan_terapeutico ?? '',
      notas_libres: inicial.notas_libres ?? '',
      datos: valoresDatosIniciales(plantilla, inicial.datos_estructurados),
    },
  })
  const { register, formState } = form
  const { isDirty, errors } = formState

  const [error, setError] = useState<ErrorHC | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)
  const [confirmarFirma, setConfirmarFirma] = useState(false)
  const diagnosticos = evo.diagnosticos ?? []

  const cierre = useCierreSeguro({ hayCambios: isDirty && editable, enCurso: guardando || firmar.isPending, onClose })

  /** Valida y convierte los datos estructurados; marca errores por campo. */
  const validarDatos = () => {
    form.clearErrors()
    const { datos, errores } = construirDatos(plantilla, form.getValues('datos'))
    const claves = Object.keys(errores)
    claves.forEach((k) => form.setError(`datos.${k}`, { type: 'validate', message: errores[k] }))
    return claves.length === 0 ? datos : null
  }

  const persistir = async (datos: ReturnType<typeof construirDatos>['datos']) => {
    const v = form.getValues()
    await editar.mutateAsync({
      id: evo.id_evolucion,
      pacienteId,
      cambios: {
        anamnesis: v.anamnesis,
        examen_fisico_mental: v.examen_fisico_mental,
        plan_terapeutico: v.plan_terapeutico,
        notas_libres: v.notas_libres,
        datos_estructurados: datos,
      },
    })
    form.reset(form.getValues())
  }

  const guardarBorrador = async () => {
    setError(null)
    setAviso(null)
    const datos = validarDatos()
    if (!datos) return
    setGuardando(true)
    try {
      await persistir(datos)
      setAviso('Borrador guardado. Puede seguir editando hasta que venza la ventana de 72 h o lo firme.')
    } catch (e) {
      setError(interpretarErrorHC(e))
    } finally {
      setGuardando(false)
    }
  }

  const solicitarFirma = () => {
    setError(null)
    setAviso(null)
    const datos = validarDatos()
    if (!datos) return
    const v = form.getValues()
    const r = esquemaFirmaEvolucion.safeParse(v)
    if (!r.success) {
      r.error.issues.forEach((i) => form.setError(i.path[0] as 'anamnesis', { type: 'validate', message: i.message }))
      return
    }
    if (diagnosticos.length === 0) {
      setError({ codigo: 'DIAGNOSTICO_REQUERIDO', titulo: 'Registre al menos un diagnóstico CIE-10 antes de firmar y cerrar.', detalles: [], status: null })
      return
    }
    setConfirmarFirma(true)
  }

  const ejecutarFirma = async () => {
    const datos = validarDatos()
    if (!datos) throw new Error('Corrija los datos estructurados antes de firmar.')
    if (isDirty && editable) await persistir(datos)
    await firmar.mutateAsync({ id: evo.id_evolucion, pacienteId })
    onClose()
  }

  const errorDato = (clave: string) => (errors.datos as Record<string, { message?: string }> | undefined)?.[clave]?.message

  return (
    <>
      <Modal
        titulo={`Evolución · Sesión #${evo.nro_sesion_consecutivo}`}
        testId="MDL_EVOLUCION_SESION_001"
        onClose={cierre.solicitarCierre}
        ancho="max-w-4xl"
        pie={
          <>
            <Boton data-testid="BTN_CERRAR_EVOLUCION_003" onClick={cierre.solicitarCierre} disabled={guardando || firmar.isPending}>
              Cerrar
            </Boton>
            {editable && (
              <Boton data-testid="BTN_GUARDAR_BORRADOR_003" variante="secundario" cargando={guardando} onClick={() => void guardarBorrador()}>
                Guardar borrador
              </Boton>
            )}
            {puedeFirmar && (
              <Boton data-testid="BTN_FIRMAR_CERRAR_003" variante="primario" disabled={guardando} onClick={solicitarFirma}>
                Firmar y cerrar atención
              </Boton>
            )}
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          <EstadoEvolucion evolucion={evo} />
          <span className="text-xs text-slate-500">
            {ETIQUETA_AREA[area]} · {evo.especialidad.nombre} · {evo.especialista}
          </span>
          {evo.firmado_cerrado && <span className="text-xs text-slate-500">Cerrada el {formatoFechaHora(evo.fecha_cierre)}</span>}
        </div>

        {evo.firmado_cerrado && (
          <Aviso tipo="exito" testId="AVISO_EVOLUCION_BLOQUEADA">
            Evolución firmada: es inmutable para todos los roles. Cualquier corrección requiere una nota aclaratoria en una nueva evolución.
          </Aviso>
        )}
        {!evo.firmado_cerrado && completo && !editable && (
          <Aviso tipo="alerta" testId="AVISO_VENTANA_VENCIDA">
            Pasaron más de 72 horas desde el registro: el contenido ya no puede editarse. Puede firmarla tal como está.
          </Aviso>
        )}
        {!completo && (
          <Aviso tipo="info" testId="AVISO_CONTENIDO_RESTRINGIDO">
            {evo.contenido === 'RESUMEN_EJECUTIVO'
              ? 'Caso psicológico complejo: solo se muestra el resumen ejecutivo a otras especialidades.'
              : 'Su rol solo puede ver los datos administrativos de esta sesión.'}
          </Aviso>
        )}

        {completo && (
          <fieldset disabled={!editable} className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <Campo etiqueta="N.º de sesión">
                <input data-testid="FLD_NRO_SESION_003" readOnly value={`Sesión #${evo.nro_sesion_consecutivo}`} className={`${claseInput} bg-slate-50`} />
              </Campo>
              <Campo etiqueta="Fecha de atención">
                <input data-testid="FLD_FECHA_ATENCION_003" readOnly value={formatoFechaCivil(evo.fecha_atencion)} className={`${claseInput} bg-slate-50`} />
              </Campo>
            </div>

            <Campo etiqueta="Anamnesis (motivo actual y relato de evolución)" requerido error={errors.anamnesis?.message}>
              <textarea data-testid="TXA_ANAMNESIS_003" rows={4} className={claseInput} {...register('anamnesis')} />
            </Campo>

            <section aria-label={`Datos estructurados de ${ETIQUETA_AREA[area]}`} data-testid="BLQ_DATOS_ESTRUCTURADOS_003" className="rounded-md border border-slate-200 p-3">
              <h3 className="mb-2 text-sm font-semibold text-slate-800">Datos estructurados · {ETIQUETA_AREA[area]}</h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {plantilla.map((c) => {
                  const nombre = `datos.${c.clave}` as const
                  const testId = `FLD_DATO_${c.clave.toUpperCase()}_003`
                  if (c.tipo === 'bool') {
                    return (
                      <label key={c.clave} className="flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
                        <input type="checkbox" data-testid={testId} className="h-4 w-4 rounded border-slate-300" {...register(nombre)} />
                        {c.etiqueta}
                      </label>
                    )
                  }
                  return (
                    <Campo key={c.clave} etiqueta={c.etiqueta} error={errorDato(c.clave)} className={c.largo ? 'sm:col-span-2' : ''}>
                      {c.largo ? (
                        <textarea data-testid={testId} rows={2} className={claseInput} {...register(nombre)} />
                      ) : (
                        <input
                          data-testid={testId}
                          type={c.tipo === 'str' ? 'text' : 'number'}
                          step={c.tipo === 'int' ? 1 : 'any'}
                          inputMode={c.tipo === 'str' ? 'text' : 'decimal'}
                          className={claseInput}
                          {...register(nombre)}
                        />
                      )}
                    </Campo>
                  )
                })}
              </div>
            </section>

            <Campo etiqueta="Examen físico / evaluación conductual-mental" requerido error={errors.examen_fisico_mental?.message}>
              <textarea data-testid="TXA_EXAMEN_003" rows={4} className={claseInput} {...register('examen_fisico_mental')} />
            </Campo>

            <Campo etiqueta="Plan terapéutico (objetivos y plan de intervención)" requerido error={errors.plan_terapeutico?.message}>
              <textarea data-testid="TXA_PLAN_TERAPEUTICO_003" rows={4} className={claseInput} {...register('plan_terapeutico')} />
            </Campo>

            <Campo etiqueta="Notas libres" opcional>
              <textarea data-testid="TXA_NOTAS_LIBRES_003" rows={3} className={claseInput} {...register('notas_libres')} />
            </Campo>
          </fieldset>
        )}

        {(completo || evo.contenido === 'RESUMEN_EJECUTIVO') && (
          <section data-testid="BLQ_DIAGNOSTICOS_003" className="space-y-2 rounded-md border border-slate-200 p-3">
            <h3 className="text-sm font-semibold text-slate-800">
              Diagnósticos CIE-10 / DSM-5 <span className="text-red-600" aria-hidden="true">*</span>
            </h3>
            {editable && (
              <BuscadorCie10
                codigosExistentes={diagnosticos.map((d) => d.codigo_cie10)}
                onAgregar={(cuerpo) => asignar.mutateAsync({ evolucionId: evo.id_evolucion, pacienteId, cuerpo })}
              />
            )}
            {diagnosticos.length === 0 ? (
              <p data-testid="MSG_SIN_DIAGNOSTICOS_003" className="text-sm text-slate-500">
                Aún no hay diagnósticos. Se requiere al menos uno para firmar y cerrar.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100 text-sm">
                {diagnosticos.map((d) => (
                  <li key={d.id_diagnostico} data-testid={`FILA_DIAGNOSTICO_${d.codigo_cie10}`} className="flex items-center gap-3 py-1.5">
                    <span className="w-16 shrink-0 font-mono font-semibold text-teal-700">{d.codigo_cie10}</span>
                    <span className="flex-1 text-slate-700">{d.descripcion_cie10}</span>
                    <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-600">{ETIQUETA_TIPO[d.tipo_diagnostico]}</span>
                    {editable && (
                      <button
                        type="button"
                        aria-label={`Quitar diagnóstico ${d.codigo_cie10}`}
                        data-testid={`BTN_QUITAR_DIAGNOSTICO_${d.codigo_cie10}`}
                        disabled={quitar.isPending}
                        onClick={() =>
                          quitar.mutate(
                            { evolucionId: evo.id_evolucion, pacienteId, diagnosticoId: d.id_diagnostico },
                            { onError: (e) => setError(interpretarErrorHC(e)) },
                          )
                        }
                        className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {aviso && <Aviso tipo="exito" testId="AVISO_BORRADOR_GUARDADO">{aviso}</Aviso>}
        <BloqueErrorHC error={error} testId="ERR_EVOLUCION_003" />
      </Modal>

      {cierre.confirmando && <ConfirmarDescarte testId="MDL_DESCARTAR_EVOLUCION_001" onDescartar={cierre.descartar} onSeguir={cierre.seguirEditando} />}

      {confirmarFirma && (
        <ModalConfirmacionHC
          testId="MDL_CONFIRMAR_FIRMA_001"
          titulo="Firmar y cerrar la atención"
          peligro
          textoConfirmar="Sí, firmar y cerrar"
          mensaje={
            <>
              <p className="font-medium text-red-700">Esta acción es irreversible.</p>
              <p className="mt-1">
                Al firmar, la evolución, sus diagnósticos y sus recetas quedan bloqueados para todos los usuarios, incluidos los administradores. Cualquier corrección posterior se hará con una nota aclaratoria en una nueva evolución.
              </p>
            </>
          }
          onConfirmar={ejecutarFirma}
          onClose={() => setConfirmarFirma(false)}
        />
      )}
    </>
  )
}
