import { Camera, CheckCircle2, Mic, MinusCircle, Wifi, WifiOff, XCircle } from 'lucide-react'
import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { Boton } from '../../citas/components/ui'
import { Alerta } from './ui'

export interface ResultadoVerificacion {
  camara: boolean
  microfono: boolean
}

export interface VerificacionTecnicaHandle {
  /** Libera cámara y micrófono (p. ej. antes de abrir la sala en otra pestaña). */
  detener: () => void
}

type EstadoPrueba = 'inactivo' | 'solicitando' | 'activo' | 'denegado' | 'sin_dispositivos' | 'no_soportado'

interface Props {
  onResultado?: (resultado: ResultadoVerificacion | null) => void
}

const nombreError = (e: unknown): string => (e instanceof DOMException || e instanceof Error ? e.name : '')

function Item({ ok, etiqueta, icono }: { ok: boolean | null; etiqueta: string; icono: React.ReactNode }) {
  return (
    <li className="flex items-center justify-between gap-2 text-sm">
      <span className="flex items-center gap-2 text-slate-700">
        {icono}
        {etiqueta}
      </span>
      {ok === null ? (
        <span className="flex items-center gap-1 text-slate-400">
          <MinusCircle className="h-4 w-4" aria-hidden="true" /> Sin probar
        </span>
      ) : ok ? (
        <span className="flex items-center gap-1 text-emerald-700">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> Correcto
        </span>
      ) : (
        <span className="flex items-center gap-1 text-rose-700">
          <XCircle className="h-4 w-4" aria-hidden="true" /> No disponible
        </span>
      )}
    </li>
  )
}

/** Verificación local (navigator.mediaDevices): vista previa de cámara, nivel del micrófono y conexión. No sube nada. */
const VerificacionTecnica = forwardRef<VerificacionTecnicaHandle, Props>(function VerificacionTecnica({ onResultado }, ref) {
  const refVideo = useRef<HTMLVideoElement>(null)
  const refBarra = useRef<HTMLDivElement>(null)
  const refStream = useRef<MediaStream | null>(null)
  const refAudio = useRef<AudioContext | null>(null)
  const refRaf = useRef<number | null>(null)
  const refMontado = useRef(true)
  const [estado, setEstado] = useState<EstadoPrueba>('inactivo')
  const [resultado, setResultado] = useState<ResultadoVerificacion | null>(null)
  const [enLinea, setEnLinea] = useState(() => (typeof navigator === 'undefined' ? true : navigator.onLine))

  useEffect(() => {
    const conectar = () => setEnLinea(true)
    const desconectar = () => setEnLinea(false)
    window.addEventListener('online', conectar)
    window.addEventListener('offline', desconectar)
    return () => {
      window.removeEventListener('online', conectar)
      window.removeEventListener('offline', desconectar)
    }
  }, [])

  const liberar = useCallback(() => {
    if (refRaf.current !== null) {
      cancelAnimationFrame(refRaf.current)
      refRaf.current = null
    }
    refAudio.current?.close().catch(() => undefined)
    refAudio.current = null
    refStream.current?.getTracks().forEach((t) => t.stop())
    refStream.current = null
    if (refVideo.current) refVideo.current.srcObject = null
    if (refBarra.current) refBarra.current.style.width = '0%'
  }, [])

  const detener = useCallback(() => {
    liberar()
    if (refMontado.current) setEstado((prev) => (prev === 'activo' || prev === 'solicitando' ? 'inactivo' : prev))
  }, [liberar])

  useImperativeHandle(ref, () => ({ detener }), [detener])

  useEffect(() => {
    refMontado.current = true
    return () => {
      refMontado.current = false
      liberar()
    }
  }, [liberar])

  const iniciarMedidor = (stream: MediaStream) => {
    if (stream.getAudioTracks().length === 0) return
    const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!Ctor) return
    const ctx = new Ctor()
    refAudio.current = ctx
    const analizador = ctx.createAnalyser()
    analizador.fftSize = 512
    ctx.createMediaStreamSource(stream).connect(analizador)
    const datos = new Uint8Array(analizador.fftSize)
    const medir = () => {
      analizador.getByteTimeDomainData(datos)
      let suma = 0
      for (const v of datos) {
        const x = (v - 128) / 128
        suma += x * x
      }
      const nivel = Math.min(1, Math.sqrt(suma / datos.length) * 4)
      if (refBarra.current) refBarra.current.style.width = `${Math.round(nivel * 100)}%`
      refRaf.current = requestAnimationFrame(medir)
    }
    medir()
  }

  const probar = async () => {
    liberar()
    if (!navigator.mediaDevices?.getUserMedia) {
      setEstado('no_soportado')
      setResultado(null)
      onResultado?.(null)
      return
    }
    setEstado('solicitando')
    let stream: MediaStream | null = null
    let camara = false
    let microfono = false
    let denegado = false

    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true })
      camara = stream.getVideoTracks().length > 0
      microfono = stream.getAudioTracks().length > 0
    } catch {
      // Se prueba cada dispositivo por separado para informar cuál falla.
      const pistas: MediaStreamTrack[] = []
      for (const tipo of ['video', 'audio'] as const) {
        try {
          const s = await navigator.mediaDevices.getUserMedia(tipo === 'video' ? { video: true } : { audio: true })
          pistas.push(...s.getTracks())
          if (tipo === 'video') camara = true
          else microfono = true
        } catch (e) {
          if (nombreError(e) === 'NotAllowedError') denegado = true
        }
      }
      stream = pistas.length > 0 ? new MediaStream(pistas) : null
    }

    if (!refMontado.current) {
      stream?.getTracks().forEach((t) => t.stop())
      return
    }
    if (!stream) {
      const r = { camara: false, microfono: false }
      setResultado(r)
      setEstado(denegado ? 'denegado' : 'sin_dispositivos')
      onResultado?.(r)
      return
    }

    refStream.current = stream
    if (refVideo.current && camara) {
      refVideo.current.srcObject = stream
      void refVideo.current.play().catch(() => undefined)
    }
    iniciarMedidor(stream)
    const r = { camara, microfono }
    setResultado(r)
    setEstado('activo')
    onResultado?.(r)
  }

  const activo = estado === 'activo'

  return (
    <section
      data-testid="CARD_VERIFICACION_TECNICA_004"
      aria-label="Verificación técnica"
      className="space-y-3 rounded-lg border border-slate-200 bg-white p-4"
    >
      <h3 className="text-sm font-semibold text-slate-900">Verificación técnica</h3>

      <div className={`${activo && resultado?.camara ? 'block' : 'hidden'} overflow-hidden rounded-md bg-slate-900`}>
        <video ref={refVideo} playsInline muted autoPlay data-testid="VID_PREVIEW_004" className="aspect-video w-full object-cover [transform:scaleX(-1)]" />
      </div>

      {activo && resultado?.microfono && (
        <div>
          <p className="mb-1 text-xs text-slate-600">Nivel del micrófono: hable para ver la barra moverse.</p>
          <div className="h-2 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
            <div ref={refBarra} data-testid="BARRA_MICROFONO_004" className="h-full w-0 rounded-full bg-teal-500 transition-[width] duration-75" />
          </div>
        </div>
      )}

      <ul className="space-y-2" data-testid="LST_VERIFICACION_004">
        <Item ok={enLinea} etiqueta="Conexión a internet" icono={enLinea ? <Wifi className="h-4 w-4" aria-hidden="true" /> : <WifiOff className="h-4 w-4" aria-hidden="true" />} />
        <Item ok={resultado ? resultado.camara : null} etiqueta="Cámara" icono={<Camera className="h-4 w-4" aria-hidden="true" />} />
        <Item ok={resultado ? resultado.microfono : null} etiqueta="Micrófono" icono={<Mic className="h-4 w-4" aria-hidden="true" />} />
      </ul>

      {!enLinea && <Alerta tono="aviso">Sin conexión a internet. Verifique su red antes de unirse.</Alerta>}
      {estado === 'denegado' && (
        <Alerta tono="aviso" testId="AVISO_PERMISOS_004">
          Bloqueó el acceso a la cámara/micrófono. Permítalo desde el icono del candado de la barra de direcciones y vuelva a probar.
        </Alerta>
      )}
      {estado === 'sin_dispositivos' && (
        <Alerta tono="aviso" testId="AVISO_SIN_DISPOSITIVOS_004">
          No se detectó cámara ni micrófono, o están en uso por otra aplicación.
        </Alerta>
      )}
      {estado === 'no_soportado' && (
        <Alerta tono="aviso" testId="AVISO_NO_SOPORTADO_004">
          Este navegador o conexión no permite acceder a la cámara. Use un navegador actualizado y una conexión segura (HTTPS).
        </Alerta>
      )}

      <div className="flex">
        {activo || estado === 'solicitando' ? (
          <Boton data-testid="BTN_DETENER_PRUEBA_004" onClick={detener}>
            Detener prueba
          </Boton>
        ) : (
          <Boton data-testid="BTN_PROBAR_DISPOSITIVOS_004" variante="primario" onClick={probar}>
            Probar cámara y micrófono
          </Boton>
        )}
      </div>
      <p className="text-xs text-slate-500">La prueba es solo en su equipo: no se graba ni se envía nada.</p>
    </section>
  )
})

export default VerificacionTecnica
