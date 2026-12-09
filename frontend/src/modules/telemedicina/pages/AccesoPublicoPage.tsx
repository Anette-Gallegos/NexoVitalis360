import { CheckCircle2, Clock, ShieldAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import CampoCopiable from '../components/CampoCopiable'
import { Alerta, LayoutPublico } from '../components/ui'
import { interpretarError, numeroDeExtra, textoDeExtra, type ErrorTele } from '../errores'
import { useAccesoPublico } from '../hooks'
import { formatoCuenta, formatoHora, urlSegura } from '../utils'

const SEGUNDOS_REDIRECCION = 3

/** Cuenta atrás hasta la apertura de la sala; al llegar a 0 vuelve a validar el enlace. */
function CuentaApertura({ inicial, onCero }: { inicial: number; onCero: () => void }) {
  const [restante, setRestante] = useState(inicial)
  useEffect(() => {
    const id = window.setInterval(() => setRestante((s) => Math.max(0, s - 1)), 1000)
    return () => window.clearInterval(id)
  }, [])
  useEffect(() => {
    if (restante === 0) onCero()
  }, [restante, onCero])
  return (
    <p role="timer" aria-live="off" data-testid="TMR_APERTURA_PUBLICA_004" className="font-mono text-3xl font-semibold tabular-nums text-amber-900">
      {formatoCuenta(restante)}
    </p>
  )
}

function Contenido({ error, reintentar }: { error: ErrorTele; reintentar: () => void }) {
  switch (error.codigo) {
    case 'FUERA_DE_VENTANA': {
      const segundos = numeroDeExtra(error, 'segundos_para_apertura') ?? 0
      const desde = textoDeExtra(error, 'desde')
      const hasta = textoDeExtra(error, 'hasta')
      return segundos > 0 ? (
        <div className="space-y-3 rounded-lg border border-amber-300 bg-amber-50 p-4" data-testid="ACCESO_ANTES_VENTANA_004">
          <p className="flex items-center gap-2 font-medium text-amber-900">
            <Clock className="h-5 w-5" aria-hidden="true" /> Aún no es la hora de su cita
          </p>
          <p className="text-sm text-amber-900">La sala se abrirá en:</p>
          <CuentaApertura key={error.extra.desde as string} inicial={segundos} onCero={reintentar} />
          {desde && hasta && (
            <p className="text-xs text-amber-900/80">
              Horario de ingreso: {formatoHora(desde)} a {formatoHora(hasta)} (hora de Lima). Puede dejar esta página abierta: se actualizará sola.
            </p>
          )}
        </div>
      ) : (
        <Alerta tono="aviso" testId="ACCESO_VENTANA_CERRADA_004" titulo="La sala ya no está disponible">
          El horario de ingreso de esta teleconsulta terminó. Si necesita ayuda, comuníquese con el centro.
        </Alerta>
      )
    }
    case 'ALERTA_ROJA_ACTIVA':
      return (
        <Alerta tono="peligro" testId="ACCESO_BLOQUEADO_004" titulo="Esta atención no se realizará por videollamada">
          Comuníquese con el centro para coordinar la atención presencial.
        </Alerta>
      )
    case 'SIN_CONSENTIMIENTO_TELECONSULTA':
      return (
        <Alerta tono="aviso" testId="ACCESO_SIN_CONSENTIMIENTO_004" titulo="Falta un documento">
          Es necesario firmar el consentimiento de teleconsulta antes de ingresar. Comuníquese con el centro.
        </Alerta>
      )
    case 'TOKEN_INVALIDO':
      return (
        <Alerta tono="peligro" testId="ACCESO_TOKEN_INVALIDO_004" titulo="Enlace no válido">
          El enlace es incorrecto o fue reemplazado por uno nuevo. Solicite el enlace actualizado al centro.
        </Alerta>
      )
    case 'CITA_NO_VIRTUAL':
    case 'ESTADO_CITA_INVALIDO':
    case 'SALA_NO_DISPONIBLE':
      return (
        <Alerta tono="aviso" testId="ACCESO_NO_DISPONIBLE_004" titulo="La sala no está disponible">
          La cita fue modificada o la sala aún no está lista. Comuníquese con el centro.
        </Alerta>
      )
    default:
      return (
        <div className="space-y-3">
          <Alerta tono="peligro" testId="ERR_ACCESO_PUBLICO_004">{error.mensaje}</Alerta>
          <button
            type="button"
            data-testid="BTN_REINTENTAR_ACCESO_004"
            onClick={reintentar}
            className="min-h-[44px] rounded-md bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2"
          >
            Reintentar
          </button>
        </div>
      )
  }
}

/** /teleconsulta/acceso/:token — vista puente del apoderado (sin login). */
export default function AccesoPublicoPage() {
  const { token } = useParams<{ token: string }>()
  const consulta = useAccesoPublico(token)
  const [cancelado, setCancelado] = useState(false)
  const [segundos, setSegundos] = useState(SEGUNDOS_REDIRECCION)

  const datos = consulta.data
  const destino = urlSegura(datos?.redirect_url)

  useEffect(() => {
    const previo = document.title
    document.title = 'Ingreso a teleconsulta · NexoVitalis360'
    return () => {
      document.title = previo
    }
  }, [])

  useEffect(() => {
    if (!datos || !destino || cancelado) return
    const id = window.setInterval(() => setSegundos((s) => s - 1), 1000)
    return () => window.clearInterval(id)
  }, [datos, destino, cancelado])

  useEffect(() => {
    if (datos && destino && !cancelado && segundos <= 0) window.location.replace(destino)
  }, [segundos, datos, destino, cancelado])

  const reintentar = () => {
    setCancelado(false)
    setSegundos(SEGUNDOS_REDIRECCION)
    void consulta.refetch()
  }

  return (
    <LayoutPublico testId="GUI-ACCESO_PUBLICO_004">
      <h1 className="mb-4 text-xl font-semibold text-slate-900">Ingreso a su teleconsulta</h1>

      {consulta.isPending && (
        <div role="status" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 text-slate-600" data-testid="ACCESO_VERIFICANDO_004">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-teal-600 border-t-transparent" aria-hidden="true" />
          Verificando su enlace…
        </div>
      )}

      {consulta.isError && <Contenido error={interpretarError(consulta.error)} reintentar={reintentar} />}

      {datos && !destino && (
        <Alerta tono="peligro" testId="ACCESO_URL_INVALIDA_004" titulo="No se pudo abrir la sala">
          El enlace de la sala no es válido. Comuníquese con el centro.
        </Alerta>
      )}

      {datos && destino && (
        <div className="space-y-4" data-testid="ACCESO_LISTO_004">
          <div className="space-y-2 rounded-lg border border-emerald-300 bg-emerald-50 p-4">
            <p className="flex items-center gap-2 font-medium text-emerald-900">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" /> Su sala está lista
            </p>
            <p className="text-sm text-emerald-900">
              {datos.especialidad} · {datos.especialista}
            </p>
            {!cancelado ? (
              <p className="text-sm text-emerald-900" role="status" data-testid="ACCESO_REDIRIGIENDO_004">
                Ingresando en {Math.max(0, segundos)} s…
              </p>
            ) : (
              <p className="text-sm text-emerald-900">Redirección cancelada.</p>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <CampoCopiable etiqueta="Código de sala" valor={datos.codigo_sala} testId="FLD_CODIGO_SALA_PUBLICO_004" />
            <CampoCopiable etiqueta="PIN de acceso" valor={datos.pin_acceso} testId="FLD_PIN_ACCESO_PUBLICO_004" />
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <a
              href={destino}
              rel="noopener noreferrer"
              data-testid="BTN_INGRESAR_AHORA_004"
              className="inline-flex min-h-[44px] flex-1 items-center justify-center rounded-md bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2"
            >
              Ingresar ahora
            </a>
            {!cancelado && (
              <button
                type="button"
                data-testid="BTN_CANCELAR_REDIRECCION_004"
                onClick={() => setCancelado(true)}
                className="min-h-[44px] rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
              >
                Cancelar redirección
              </button>
            )}
          </div>
          <p className="flex items-start gap-2 text-xs text-slate-500">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            Permita el acceso a la cámara y al micrófono cuando el navegador lo solicite.
          </p>
        </div>
      )}
    </LayoutPublico>
  )
}
