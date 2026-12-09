import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  aprovisionarSala,
  finalizarSesion,
  iniciarSesion,
  listarEspecialidades,
  listarTeleconsultas,
  obtenerCitaBasica,
  obtenerDetalleSala,
  obtenerMetricas,
  obtenerUsuarioActual,
  regenerarEnlace,
  resolverAccesoPublico,
  responderEncuesta,
  validarTokenEncuesta,
} from './api'
import { reintentarSoloRed } from './errores'
import type { DetalleSala, FiltrosCalidad, FiltrosTeleconsultas, PayloadEncuesta } from './types'

export const claves = {
  usuario: ['telemedicina', 'usuario'] as const,
  sala: (citaId: string) => ['telemedicina', 'sala', citaId] as const,
  cita: (citaId: string) => ['telemedicina', 'cita-basica', citaId] as const,
  lista: (f: FiltrosTeleconsultas) => ['telemedicina', 'lista', f] as const,
  acceso: (token: string) => ['telemedicina', 'acceso', token] as const,
  encuesta: (token: string) => ['telemedicina', 'encuesta', token] as const,
  metricas: (f: FiltrosCalidad) => ['telemedicina', 'metricas', f] as const,
  opcionesEspecialistas: ['telemedicina', 'opciones-especialistas'] as const,
  especialidades: ['telemedicina', 'especialidades'] as const,
}

export function useUsuarioActual() {
  return useQuery({
    queryKey: claves.usuario,
    queryFn: obtenerUsuarioActual,
    staleTime: 5 * 60_000,
    retry: reintentarSoloRed,
  })
}

/** Detalle de sala con refresco periódico (re-ancla el temporizador al reloj del servidor). */
export function useDetalleSala(citaId: string | undefined) {
  return useQuery({
    queryKey: claves.sala(citaId ?? ''),
    queryFn: () => obtenerDetalleSala(citaId as string),
    enabled: !!citaId,
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    retry: reintentarSoloRed,
  })
}

export function useCitaBasica(citaId: string | undefined, habilitado: boolean) {
  return useQuery({
    queryKey: claves.cita(citaId ?? ''),
    queryFn: () => obtenerCitaBasica(citaId as string),
    enabled: !!citaId && habilitado,
    staleTime: 10 * 60_000,
    retry: reintentarSoloRed,
  })
}

export function useTeleconsultas(filtros: FiltrosTeleconsultas) {
  return useQuery({
    queryKey: claves.lista(filtros),
    queryFn: () => listarTeleconsultas(filtros),
    placeholderData: keepPreviousData,
    retry: reintentarSoloRed,
  })
}

export function useAprovisionarSala() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (citaId: string) => aprovisionarSala(citaId),
    onSuccess: ({ detalle }) => {
      qc.setQueryData<DetalleSala>(claves.sala(detalle.cita_id), detalle)
    },
  })
}

export function useIniciarSesion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (citaId: string) => iniciarSesion(citaId),
    onSuccess: (_r, citaId) => {
      void qc.invalidateQueries({ queryKey: claves.sala(citaId) })
    },
  })
}

export function useFinalizarSesion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (citaId: string) => finalizarSesion(citaId),
    onSuccess: (_r, citaId) => {
      void qc.invalidateQueries({ queryKey: claves.sala(citaId) })
    },
  })
}

export function useRegenerarEnlace() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ citaId, motivo }: { citaId: string; motivo: string }) => regenerarEnlace(citaId, motivo),
    onSuccess: (detalle) => {
      qc.setQueryData<DetalleSala>(claves.sala(detalle.cita_id), detalle)
    },
  })
}

/** Acceso del apoderado: cada consulta exitosa deja un evento de auditoría, así que no se refresca solo. */
export function useAccesoPublico(token: string | undefined) {
  return useQuery({
    queryKey: claves.acceso(token ?? ''),
    queryFn: () => resolverAccesoPublico(token as string),
    enabled: !!token,
    retry: false,
    staleTime: 0,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
}

export function useValidarEncuesta(token: string | undefined) {
  return useQuery({
    queryKey: claves.encuesta(token ?? ''),
    queryFn: () => validarTokenEncuesta(token as string),
    enabled: !!token,
    retry: false,
    staleTime: 0,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
}

export function useResponderEncuesta() {
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: PayloadEncuesta }) => responderEncuesta(token, payload),
  })
}

export function useMetricas(filtros: FiltrosCalidad, habilitado = true) {
  return useQuery({
    queryKey: claves.metricas(filtros),
    queryFn: () => obtenerMetricas(filtros),
    enabled: habilitado,
    placeholderData: keepPreviousData,
    retry: reintentarSoloRed,
  })
}

/** Especialistas con encuestas (sin filtros), para el selector. El backend ya acota por área. */
export function useOpcionesEspecialistas(habilitado: boolean) {
  return useQuery({
    queryKey: claves.opcionesEspecialistas,
    queryFn: () => obtenerMetricas({ page: 1, page_size: 1 }),
    enabled: habilitado,
    staleTime: 5 * 60_000,
    select: (m) =>
      m.por_especialista.map((f) => ({
        id: f.especialista_id,
        nombre: `${f.especialista__persona__nombres} ${f.especialista__persona__apellidos}`.trim(),
      })),
  })
}

export function useEspecialidades(habilitado: boolean) {
  return useQuery({
    queryKey: claves.especialidades,
    queryFn: listarEspecialidades,
    enabled: habilitado,
    staleTime: 10 * 60_000,
    retry: false,
  })
}
