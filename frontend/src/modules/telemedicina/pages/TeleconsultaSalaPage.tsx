import { ArrowLeft, ClipboardList, Info, LogIn, PhoneOff, RefreshCw, Wrench } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Aviso, Boton, Cargando } from '../../citas/components/ui'
import BannerBloqueos from '../components/BannerBloqueos'
import CampoCopiable from '../components/CampoCopiable'
import ModalDetalleMeet from '../components/ModalDetalleMeet'
import ModalRegenerarEnlace from '../components/ModalRegenerarEnlace'
import TemporizadorVentana, { useFaseVentana } from '../components/TemporizadorVentana'
import { Alerta, BloqueError, Insignia, ModalConfirmacion } from '../components/ui'
import VerificacionTecnica, { type VerificacionTecnicaHandle } from '../components/VerificacionTecnica'
import { interpretarError, type ErrorTele } from '../errores'
import {
  useAprovisionarSala,
  useCitaBasica,
  useDetalleSala,
  useFinalizarSesion,
  useIniciarSesion,
  useUsuarioActual,
} from '../hooks'
import { permisosTele } from '../permisos'
import { RUTA_BASE_HC, RUTA_TELECONSULTA, rutaEvolucion } from '../rutas'
import { etiquetaEstado, tonoEstado, urlSegura } from '../utils'

type ModalActivo = 'detalle' | 'regenerar' | 'finalizar' | null

/** GUI-TELECONSULTA_SALA_001: pre-sala y control de la sesión virtual. */
export default function TeleconsultaSalaPage() {
  const { citaId } = useParams<{ citaId: string }>()
  const navigate = useNavigate()
  const usuario = useUsuarioActual()
  const consulta = useDetalleSala(citaId)
  const permisos = permisosTele(usuario.data?.rol)
  const citaBasica = useCitaBasica(citaId, permisos.controlarSesion)
  const aprovisionar = useAprovisionarSala()
  const iniciar = useIniciarSesion()
  const finalizar = useFinalizarSesion()

  const refVerificacion = useRef<VerificacionTecnicaHandle>(null)
  const [modal, setModal] = useState<ModalActivo>(null)
  const [errorAccion, setErrorAccion] = useState<ErrorTele | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [urlManual, setUrlManual] = useState<string | null>(null)

  const detalle = consulta.data
  const refetch = consulta.refetch
  const alTransicion = useCallback(() => {
    void refetch()
  }, [refetch])
  const { fase, restante } = useFaseVentana(detalle?.ventana, consulta.dataUpdatedAt, alTransicion)

  useEffect(() => {
    const previo = document.title
    document.title = 'Teleconsulta · NexoVitalis360'
    return () => {
      document.title = previo
    }
  }, [])

  if (usuario.isLoading || consulta.isLoading) return <Cargando texto="Cargando sala…" />
  if (usuario.isError || !usuario.data) return <BloqueError error={interpretarError(usuario.error)} testId="ERR_USUARIO_SALA_004" />
  if (!permisos.verSala) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="AVISO_SIN_PERMISO_SALA_004">Su rol no tiene acceso a Teleconsulta.</Aviso>
      </div>
    )
  }
  if (consulta.isError || !detalle || !citaId) {
    return (
      <div className="space-y-3 p-4">
        <BloqueError error={interpretarError(consulta.error)} testId="ERR_DETALLE_SALA_004" />
        <Link to={RUTA_TELECONSULTA} className="text-sm text-teal-700 underline">Volver a Teleconsulta</Link>
      </div>
    )
  }

  const { sala, bloqueos } = detalle
  const esVirtual = detalle.modalidad === 'VIRTUAL'
  const alertaRoja = bloqueos.alerta_roja
  const estadoSala = sala.estado_aprovisionamiento
  const citaEnCurso = detalle.estado_cita === 'CONFIRMADA' || detalle.estado_cita === 'EN_ATENCION'
  const sesionIniciada = !!sala.inicio_real
  const sesionFinalizada = !!sala.fin_real
  const puedeUnirse = detalle.puede_unirse && fase === 'abierta' && !sesionFinalizada
  const puedeReintentarSala =
    permisos.gestionarSala && esVirtual && !alertaRoja && (estadoSala === null || estadoSala !== 'LISTO') &&
    (detalle.estado_cita === 'PENDIENTE' || citaEnCurso)
  const puedeRegenerar = permisos.contingencia && esVirtual && !alertaRoja && estadoSala !== null && citaEnCurso && !sesionFinalizada
  const puedeFinalizar = permisos.controlarSesion && esVirtual && sesionIniciada && !sesionFinalizada

  const textoVacioCredencial = alertaRoja
    ? 'Bloqueado por Alerta Roja'
    : permisos.esFamilia && !puedeUnirse
      ? 'Se mostrará cuando la sala esté habilitada'
      : 'La sala aún no está aprovisionada'

  const unirse = async () => {
    setErrorAccion(null)
    setAviso(null)
    setUrlManual(null)
    const destino = urlSegura(sala.url_enlace_meet)
    if (!destino) {
      setErrorAccion({ status: 0, codigo: 'URL_INVALIDA', mensaje: 'El enlace de la sala no es válido. Regenere el enlace o contacte al administrador.', extra: {}, campos: {} })
      return
    }
    refVerificacion.current?.detener() // libera cámara/micrófono para la nueva pestaña
    // Se abre la pestaña de inmediato (dentro del gesto del usuario) para que el navegador no la bloquee.
    const ventana = window.open('', '_blank')
    try {
      if (permisos.controlarSesion && !sesionIniciada) await iniciar.mutateAsync(citaId)
      if (ventana) {
        ventana.opener = null
        ventana.location.href = destino
      } else {
        setUrlManual(destino)
      }
    } catch (e) {
      ventana?.close()
      setErrorAccion(interpretarError(e))
    }
  }

  const reintentarSala = () => {
    setErrorAccion(null)
    setAviso(null)
    aprovisionar.mutate(citaId, {
      onSuccess: ({ status }) =>
        setAviso(
          status === 200
            ? 'Sala aprovisionada correctamente.'
            : status === 202
              ? 'El proveedor no respondió: se reintentará automáticamente con espera creciente.'
              : 'No se pudo aprovisionar la sala. Intente de nuevo o contacte al administrador.',
        ),
      onError: (e) => setErrorAccion(interpretarError(e)),
    })
  }

  const confirmarFinalizar = async () => {
    setErrorAccion(null)
    try {
      const r = await finalizar.mutateAsync(citaId)
      setModal(null)
      if (r.habilita_evolucion) {
        const idPaciente = citaBasica.data?.idPaciente ?? (await citaBasica.refetch()).data?.idPaciente
        navigate(idPaciente ? rutaEvolucion(idPaciente, citaId) : RUTA_BASE_HC)
      }
    } catch (e) {
      setModal(null)
      setErrorAccion(interpretarError(e))
    }
  }

  const irAEvolucion = async () => {
    const idPaciente = citaBasica.data?.idPaciente ?? (await citaBasica.refetch()).data?.idPaciente
    navigate(idPaciente ? rutaEvolucion(idPaciente, citaId) : RUTA_BASE_HC)
  }

  return (
    <div data-testid="GUI-TELECONSULTA_SALA_001" className="space-y-4 p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={RUTA_TELECONSULTA} className="mb-1 inline-flex items-center gap-1 text-xs text-teal-700 hover:underline">
            <ArrowLeft className="h-3 w-3" aria-hidden="true" /> Teleconsulta
          </Link>
          <h1 className="text-xl font-semibold text-slate-900">Sala de teleconsulta</h1>
          <p className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
            <span className="font-mono">{detalle.codigo_cita}</span>
            <Insignia tono={tonoEstado(detalle.estado_cita)} testId="BADGE_ESTADO_CITA_004">{etiquetaEstado(detalle.estado_cita)}</Insignia>
          </p>
        </div>
        <Boton data-testid="BTN_VER_DETALLE_MEET_004" onClick={() => setModal('detalle')}>
          <Info className="mr-1 inline h-4 w-4" aria-hidden="true" />
          Detalle técnico
        </Boton>
      </header>

      <BannerBloqueos bloqueos={bloqueos} sala={sala} esVirtual={esVirtual} esFamilia={permisos.esFamilia} />
      <BloqueError error={errorAccion} testId="ERR_ACCION_SALA_004" />
      {aviso && <Alerta tono="info" testId="AVISO_SALA_004">{aviso}</Alerta>}
      {urlManual && (
        <Alerta tono="aviso" testId="AVISO_POPUP_BLOQUEADO_004" titulo="El navegador bloqueó la nueva pestaña">
          <a href={urlManual} target="_blank" rel="noopener noreferrer" className="font-medium underline">
            Haga clic aquí para abrir la sala
          </a>
        </Alerta>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <TemporizadorVentana ventana={detalle.ventana} fase={fase} restante={restante} />

          <section aria-label="Acceso a la sala" className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">Acceso a la sala</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <CampoCopiable etiqueta="Código de sala" valor={sala.codigo_sala} testId="FLD_CODIGO_SALA_004" textoVacio={textoVacioCredencial} />
              <CampoCopiable etiqueta="PIN de acceso" valor={sala.pin_acceso} testId="FLD_PIN_ACCESO_004" textoVacio={textoVacioCredencial} />
            </div>

            <div className="flex flex-wrap gap-2">
              <Boton data-testid="BTN_UNIRSE_MEET_004" variante="primario" disabled={!puedeUnirse || iniciar.isPending} cargando={iniciar.isPending} onClick={unirse}>
                <LogIn className="mr-1 inline h-4 w-4" aria-hidden="true" />
                {permisos.controlarSesion && !sesionIniciada ? 'Iniciar teleconsulta y unirse' : 'Unirse a la sala'}
              </Boton>

              {puedeFinalizar && (
                <Boton data-testid="BTN_FINALIZAR_TELECONSULTA_004" disabled={finalizar.isPending} onClick={() => setModal('finalizar')}>
                  <PhoneOff className="mr-1 inline h-4 w-4" aria-hidden="true" />
                  Finalizar teleconsulta
                </Boton>
              )}
              {puedeReintentarSala && (
                <Boton data-testid="BTN_REINTENTAR_SALA_004" cargando={aprovisionar.isPending} disabled={aprovisionar.isPending} onClick={reintentarSala}>
                  <RefreshCw className="mr-1 inline h-4 w-4" aria-hidden="true" />
                  {estadoSala === null ? 'Aprovisionar sala' : 'Reintentar aprovisionamiento'}
                </Boton>
              )}
              {puedeRegenerar && (
                <Boton data-testid="BTN_REGENERAR_ENLACE_004" onClick={() => setModal('regenerar')}>
                  <Wrench className="mr-1 inline h-4 w-4" aria-hidden="true" />
                  Regenerar enlace (contingencia)
                </Boton>
              )}
            </div>

            {!puedeUnirse && !sesionFinalizada && !alertaRoja && esVirtual && (
              <p className="text-xs text-slate-500" data-testid="AYUDA_UNIRSE_004">
                {fase === 'antes'
                  ? 'El botón se habilitará automáticamente al abrirse la ventana (15 min antes del inicio).'
                  : fase === 'cerrada'
                    ? 'La ventana de acceso ya cerró.'
                    : bloqueos.sin_consentimiento
                      ? 'Falta el consentimiento de teleconsulta.'
                      : estadoSala !== 'LISTO'
                        ? 'Esperando a que la sala esté lista.'
                        : ''}
              </p>
            )}

            {sesionFinalizada && (
              <Alerta tono="exito" testId="RESUMEN_SESION_FINALIZADA_004" titulo="Teleconsulta finalizada">
                Duración efectiva: {sala.duracion_min ?? '—'} min.
                {permisos.controlarSesion && (
                  <div className="mt-2">
                    <Boton data-testid="BTN_IR_EVOLUCION_004" variante="primario" onClick={irAEvolucion}>
                      <ClipboardList className="mr-1 inline h-4 w-4" aria-hidden="true" />
                      Registrar evolución clínica
                    </Boton>
                  </div>
                )}
              </Alerta>
            )}
          </section>
        </div>

        <div className="space-y-4">
          <section aria-label="Datos de la atención" className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Datos de la atención</h2>
            <dl className="space-y-2 text-sm">
              <div><dt className="text-xs text-slate-500">Especialista</dt><dd data-testid="DAT_ESPECIALISTA_004" className="font-medium text-slate-900">{detalle.especialista}</dd></div>
              <div><dt className="text-xs text-slate-500">Especialidad</dt><dd className="text-slate-900">{detalle.especialidad}</dd></div>
              <div><dt className="text-xs text-slate-500">Paciente</dt><dd data-testid="DAT_PACIENTE_004" className="text-slate-900">{detalle.paciente}</dd></div>
            </dl>
          </section>
          {esVirtual && !alertaRoja && <VerificacionTecnica ref={refVerificacion} />}
        </div>
      </div>

      {modal === 'detalle' && <ModalDetalleMeet detalle={detalle} esFamilia={permisos.esFamilia} onClose={() => setModal(null)} />}
      {modal === 'regenerar' && (
        <ModalRegenerarEnlace
          citaId={citaId}
          onClose={() => setModal(null)}
          onRegenerado={() => {
            setModal(null)
            setAviso('Enlace regenerado. Comparta el nuevo enlace con el apoderado: el anterior ya no funciona.')
          }}
        />
      )}
      {modal === 'finalizar' && (
        <ModalConfirmacion
          titulo="Finalizar teleconsulta"
          mensaje="Se registrará la hora de fin y la duración efectiva, y pasará al registro de la evolución clínica. Esta acción no se puede deshacer."
          textoConfirmar="Finalizar"
          cargando={finalizar.isPending}
          onConfirmar={confirmarFinalizar}
          onCancelar={() => setModal(null)}
          testId="MDL_CONFIRMAR_FINALIZAR_004"
        />
      )}
    </div>
  )
}
