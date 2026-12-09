import { zodResolver } from '@hookform/resolvers/zod'
import { HeartHandshake } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useParams } from 'react-router-dom'
import { EstrellasRating } from '../components/EstrellasRating'
import { Alerta, BloqueError, BotonEnvio, LayoutPublico } from '../components/ui'
import { interpretarError, type ErrorTele } from '../errores'
import { useResponderEncuesta, useValidarEncuesta } from '../hooks'
import { schemaEncuesta, type DatosEncuesta } from '../schemas'
import { formatoFecha } from '../utils'

const MAX_COMENTARIO = 1000
const CODIGOS_TERMINALES = new Set(['TOKEN_INVALIDO', 'ENCUESTA_EXPIRADA', 'ENCUESTA_YA_RESPONDIDA'])

function EstadoTerminal({ error }: { error: ErrorTele }) {
  if (error.codigo === 'ENCUESTA_YA_RESPONDIDA') {
    return (
      <Alerta tono="exito" testId="ENCUESTA_YA_RESPONDIDA_004" titulo="Ya recibimos sus respuestas">
        Esta encuesta ya fue respondida. ¡Gracias por ayudarnos a mejorar!
      </Alerta>
    )
  }
  if (error.codigo === 'ENCUESTA_EXPIRADA') {
    return (
      <Alerta tono="aviso" testId="ENCUESTA_EXPIRADA_004" titulo="El enlace venció">
        La encuesta estuvo disponible por 72 horas. Si desea darnos su opinión, comuníquese con el centro.
      </Alerta>
    )
  }
  if (error.codigo === 'TOKEN_INVALIDO') {
    return (
      <Alerta tono="peligro" testId="ENCUESTA_TOKEN_INVALIDO_004" titulo="Enlace no válido">
        Revise que el enlace esté completo, tal como se lo enviamos.
      </Alerta>
    )
  }
  return <BloqueError error={error} testId="ERR_ENCUESTA_004" />
}

/** /encuesta/:token — GUI-ENCUESTA_PUBLICA_001 (sin login, mobile-first). */
export default function EncuestaPublicaPage() {
  const { token } = useParams<{ token: string }>()
  const validacion = useValidarEncuesta(token)
  const responder = useResponderEncuesta()
  const [enviada, setEnviada] = useState(false)
  const [errorEnvio, setErrorEnvio] = useState<ErrorTele | null>(null)
  const [terminal, setTerminal] = useState<ErrorTele | null>(null)

  const {
    register,
    control,
    handleSubmit,
    setError: setErrorCampo,
    watch,
    formState: { errors },
  } = useForm<DatosEncuesta>({ resolver: zodResolver(schemaEncuesta), defaultValues: { comentario: '' } })

  const comentario = watch('comentario') ?? ''

  useEffect(() => {
    const previo = document.title
    document.title = 'Encuesta de satisfacción · NexoVitalis360'
    return () => {
      document.title = previo
    }
  }, [])

  const enviar = handleSubmit((datos) => {
    if (!token) return
    setErrorEnvio(null)
    responder.mutate(
      { token, payload: datos },
      {
        onSuccess: () => setEnviada(true),
        onError: (e) => {
          const err = interpretarError(e)
          if (CODIGOS_TERMINALES.has(err.codigo)) {
            setTerminal(err)
            return
          }
          const campo = (['puntuacion_atencion', 'puntuacion_plataforma', 'comentario'] as const).find((c) => err.campos[c]?.[0])
          if (campo) setErrorCampo(campo, { message: err.campos[campo]?.[0] ?? 'Dato inválido.' })
          else setErrorEnvio(err)
        },
      },
    )
  })

  const errorValidacion = validacion.isError ? interpretarError(validacion.error) : null
  const resumen = validacion.data

  return (
    <LayoutPublico testId="GUI-ENCUESTA_PUBLICA_001">
      <h1 className="mb-1 text-xl font-semibold text-slate-900">Su opinión nos importa</h1>
      <p className="mb-4 text-sm text-slate-600">Tomará menos de un minuto y nos ayuda a mejorar la atención de su familia.</p>

      {validacion.isPending && (
        <div role="status" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 text-slate-600" data-testid="ENCUESTA_VALIDANDO_004">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-teal-600 border-t-transparent" aria-hidden="true" />
          Verificando su enlace…
        </div>
      )}

      {errorValidacion && <EstadoTerminal error={errorValidacion} />}
      {terminal && <EstadoTerminal error={terminal} />}

      {enviada && (
        <div className="space-y-2 rounded-lg border border-emerald-300 bg-emerald-50 p-5 text-center" role="status" data-testid="ENCUESTA_GRACIAS_004">
          <HeartHandshake className="mx-auto h-10 w-10 text-emerald-600" aria-hidden="true" />
          <p className="text-lg font-semibold text-emerald-900">¡Gracias por sus respuestas!</p>
          <p className="text-sm text-emerald-900">Ya puede cerrar esta página.</p>
        </div>
      )}

      {resumen && !enviada && !terminal && (
        <form onSubmit={enviar} noValidate className="space-y-6" data-testid="FRM_ENCUESTA_004">
          <section aria-label="Resumen de la atención" className="rounded-lg border border-slate-200 bg-white p-4 text-sm" data-testid="RESUMEN_ATENCION_004">
            <dl className="grid grid-cols-[auto,1fr] gap-x-4 gap-y-1">
              <dt className="text-slate-500">Especialidad</dt>
              <dd className="font-medium text-slate-900">{resumen.especialidad}</dd>
              <dt className="text-slate-500">Fecha</dt>
              <dd className="font-medium text-slate-900">{formatoFecha(resumen.fecha_atencion)}</dd>
              <dt className="text-slate-500">Especialista</dt>
              <dd className="font-medium text-slate-900">{resumen.especialista}</dd>
            </dl>
          </section>

          <fieldset className="space-y-1" disabled={responder.isPending}>
            <legend className="text-base font-medium text-slate-900">¿Cómo califica la atención clínica recibida?</legend>
            <Controller
              control={control}
              name="puntuacion_atencion"
              render={({ field }) => (
                <EstrellasRating
                  valor={field.value}
                  onChange={field.onChange}
                  etiqueta="Calificación de la atención clínica"
                  testId="RATING_ATENCION_004"
                  invalido={!!errors.puntuacion_atencion}
                  describedBy="err-atencion"
                  disabled={responder.isPending}
                />
              )}
            />
            {errors.puntuacion_atencion && (
              <p id="err-atencion" role="alert" data-testid="ERR_RATING_ATENCION_004" className="text-sm text-rose-700">
                {errors.puntuacion_atencion.message}
              </p>
            )}
          </fieldset>

          <fieldset className="space-y-1" disabled={responder.isPending}>
            <legend className="text-base font-medium text-slate-900">¿Cómo califica la puntualidad y facilidad de agendamiento/conexión?</legend>
            <Controller
              control={control}
              name="puntuacion_plataforma"
              render={({ field }) => (
                <EstrellasRating
                  valor={field.value}
                  onChange={field.onChange}
                  etiqueta="Calificación de la puntualidad y facilidad de agendamiento o conexión"
                  testId="RATING_PLATAFORMA_004"
                  invalido={!!errors.puntuacion_plataforma}
                  describedBy="err-plataforma"
                  disabled={responder.isPending}
                />
              )}
            />
            {errors.puntuacion_plataforma && (
              <p id="err-plataforma" role="alert" data-testid="ERR_RATING_PLATAFORMA_004" className="text-sm text-rose-700">
                {errors.puntuacion_plataforma.message}
              </p>
            )}
          </fieldset>

          <div>
            <label htmlFor="comentario-encuesta" className="mb-1 block text-base font-medium text-slate-900">
              Cuéntenos cómo podemos mejorar la experiencia de su familia <span className="text-sm font-normal text-slate-500">(opcional)</span>
            </label>
            <textarea
              id="comentario-encuesta"
              data-testid="TXA_COMENTARIO_004"
              rows={5}
              maxLength={MAX_COMENTARIO}
              aria-invalid={!!errors.comentario}
              aria-describedby="contador-comentario err-comentario"
              disabled={responder.isPending}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-base focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 disabled:bg-slate-50"
              {...register('comentario')}
            />
            <div className="mt-1 flex justify-between text-xs">
              <span id="err-comentario" role="alert" data-testid="ERR_COMENTARIO_004" className="text-rose-700">
                {errors.comentario?.message}
              </span>
              <span id="contador-comentario" className={comentario.length >= MAX_COMENTARIO ? 'text-rose-700' : 'text-slate-500'}>
                {comentario.length}/{MAX_COMENTARIO}
              </span>
            </div>
          </div>

          <BloqueError error={errorEnvio} testId="ERR_ENVIO_ENCUESTA_004" />

          <BotonEnvio data-testid="BTN_ENVIAR_ENCUESTA_004" cargando={responder.isPending} className="w-full">
            Enviar encuesta
          </BotonEnvio>
          <p className="text-center text-xs text-slate-500">
            Su opinión es confidencial. Solo podrá enviarla una vez; el enlace vence a las 72 horas de la atención.
          </p>
        </form>
      )}
    </LayoutPublico>
  )
}
