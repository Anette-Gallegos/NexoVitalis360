import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { citasApi } from './api.ts'
import type {
  FiltrosCitas,
  FiltrosEspecialistas,
  FiltrosHorarios,
  PayloadActualizarEspecialista,
  PayloadCrearEspecialidad,
  PayloadCrearEspecialista,
  PayloadGenerarLote,
  PayloadPrecondiciones,
  PayloadReprogramar,
  PayloadReserva,
} from './types'

// ───────── Utilidades de tiempo ─────────
export function useDebounced<T>(valor: T, ms = 400): T {
  const [v, setV] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setV(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return v
}

export function useAhora(intervaloMs = 30_000): number {
  const [ahora, setAhora] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setAhora(Date.now()), intervaloMs)
    return () => clearInterval(t)
  }, [intervaloMs])
  return ahora
}

/** Segundos restantes hasta `expiraEnMs` (reloj local; el TTL llega del backend). */
export function useCuentaRegresiva(expiraEnMs: number | null): number | null {
  const [ahora, setAhora] = useState(() => Date.now())
  useEffect(() => {
    if (expiraEnMs === null) return undefined
    setAhora(Date.now())
    const t = setInterval(() => setAhora(Date.now()), 1000)
    return () => clearInterval(t)
  }, [expiraEnMs])
  if (expiraEnMs === null) return null
  return Math.max(0, Math.ceil((expiraEnMs - ahora) / 1000))
}

export function useCrearEspecialidad() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: PayloadCrearEspecialidad) => citasApi.crearEspecialidad(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'especialidades'] }),
  })
}

// ───────── Lecturas ─────────
export function useUsuarioActual() {
  return useQuery({
    queryKey: ['citas', 'me'],
    queryFn: citasApi.obtenerUsuarioActual,
    staleTime: 5 * 60_000,
  })
}

export function useEspecialidades() {
  return useQuery({ queryKey: ['citas', 'especialidades'], queryFn: citasApi.listarEspecialidades, staleTime: 60_000 })
}

export function useEspecialistas(filtros: FiltrosEspecialistas = {}, habilitado = true) {
  return useQuery({
    queryKey: ['citas', 'especialistas', filtros],
    queryFn: () => citasApi.listarEspecialistas(filtros),
    enabled: habilitado,
  })
}

export function useHorarios(filtros: FiltrosHorarios, habilitado = true) {
  return useQuery({
    queryKey: ['citas', 'horarios', filtros],
    queryFn: () => citasApi.listarHorarios(filtros),
    enabled: habilitado,
  })
}

export function useCitasRango(filtros: FiltrosCitas, habilitado = true) {
  return useQuery({
    queryKey: ['citas', 'reservas', 'rango', filtros],
    queryFn: () => citasApi.listarTodasCitas(filtros),
    enabled: habilitado,
  })
}

export function useCitasPagina(filtros: FiltrosCitas, habilitado = true) {
  return useQuery({
    queryKey: ['citas', 'reservas', 'pagina', filtros],
    queryFn: () => citasApi.listarCitasPagina(filtros),
    enabled: habilitado,
    placeholderData: (previa) => previa,
  })
}

export function useCitaDetalle(id: string) {
  return useQuery({ queryKey: ['citas', 'reserva', id], queryFn: () => citasApi.obtenerCita(id) })
}

export function useBuscarPacientes(q: string, habilitado: boolean) {
  return useQuery({
    queryKey: ['citas', 'pacientes', q],
    queryFn: () => citasApi.buscarPacientes(q),
    enabled: habilitado,
    staleTime: 30_000,
    retry: false,
  })
}

export function usePrecondiciones(payload: PayloadPrecondiciones | null) {
  return useQuery({
    queryKey: ['citas', 'precondiciones', payload],
    queryFn: () => citasApi.validarPrecondiciones(payload as PayloadPrecondiciones),
    enabled: payload !== null,
    retry: false,
    staleTime: 0,
    gcTime: 30_000,
  })
}

// ───────── Mutaciones ─────────
function useInvalidarCitas() {
  const qc = useQueryClient()
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ['citas', 'reservas'] }),
      qc.invalidateQueries({ queryKey: ['citas', 'reserva'] }),
      qc.invalidateQueries({ queryKey: ['citas', 'horarios'] }),
    ])
}

export function useReservarCita() {
  const invalidar = useInvalidarCitas()
  return useMutation({ mutationFn: (p: PayloadReserva) => citasApi.reservarCita(p), onSuccess: invalidar })
}

export function useTransicionarEstado() {
  const invalidar = useInvalidarCitas()
  return useMutation({
    mutationFn: (v: { id: string; estado: string; motivo: string }) =>
      citasApi.transicionarEstado(v.id, v.estado, v.motivo),
    onSuccess: invalidar,
  })
}

export function useReprogramarCita() {
  const invalidar = useInvalidarCitas()
  return useMutation({
    mutationFn: (v: { id: string; payload: PayloadReprogramar }) => citasApi.reprogramarCita(v.id, v.payload),
    onSuccess: invalidar,
  })
}

/** No invalida la grilla: la franja elegida debe seguir visible mientras dura el bloqueo. */
export function useBloquearSlotTemporal() {
  return useMutation({ mutationFn: (id: string) => citasApi.bloquearSlotTemporal(id) })
}

export function useGenerarLote() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: PayloadGenerarLote) => citasApi.generarLote(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'horarios'] }),
  })
}

export function useBloquearHorario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { id: string; bloquear: boolean }) => citasApi.bloquearHorario(v.id, v.bloquear),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'horarios'] }),
  })
}

export function useEliminarHorario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => citasApi.eliminarHorario(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'horarios'] }),
  })
}

export function useCrearEspecialista() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: PayloadCrearEspecialista) => citasApi.crearEspecialista(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'especialistas'] }),
  })
}

export function useActualizarEspecialista() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { id: string; payload: PayloadActualizarEspecialista }) =>
      citasApi.actualizarEspecialista(v.id, v.payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'especialistas'] }),
  })
}

export function useBajaEspecialista() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => citasApi.darBajaEspecialista(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['citas', 'especialistas'] }),
  })
}