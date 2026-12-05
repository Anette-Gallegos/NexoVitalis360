import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { filiacionApi } from './api'
import type {
  ApoderadoPayload,
  CampanaPayload,
  FiltroCampanas,
  FiltrosPacientes,
  PacientePayload,
  PretriajePayload,
  TipoConsentimiento,
} from './types'

// Todo lo de un paciente cuelga de ['filiacion','paciente',id,...] para invalidarlo de una vez.
export const claves = {
  pacientes: ['filiacion', 'pacientes'] as const,
  paciente: (id: string) => ['filiacion', 'paciente', id] as const,
  pretriajeAuditado: (id: string) => ['filiacion', 'pretriaje', id] as const,
  campanas: ['filiacion', 'campanas'] as const,
}

export function useDebounce<T>(valor: T, ms: number): T {
  const [debounced, setDebounced] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return debounced
}

// ───────── Consultas ─────────
export function usePacientes(filtros: FiltrosPacientes) {
  return useQuery({
    queryKey: [...claves.pacientes, filtros],
    queryFn: () => filiacionApi.listarPacientes(filtros),
    placeholderData: keepPreviousData,
  })
}

export function usePaciente(id: string) {
  return useQuery({
    queryKey: [...claves.paciente(id), 'detalle'],
    queryFn: () => filiacionApi.obtenerPaciente(id),
    enabled: !!id,
  })
}

export function useSemaforo(id: string) {
  return useQuery({
    queryKey: [...claves.paciente(id), 'semaforo'],
    queryFn: () => filiacionApi.obtenerSemaforo(id),
    enabled: !!id,
  })
}

export function useApoderados(pacienteId: string) {
  return useQuery({
    queryKey: [...claves.paciente(pacienteId), 'apoderados'],
    queryFn: () => filiacionApi.listarApoderados(pacienteId),
  })
}

export function usePretriajes(pacienteId: string, page: number) {
  return useQuery({
    queryKey: [...claves.paciente(pacienteId), 'pretriajes', page],
    queryFn: () => filiacionApi.listarPretriajes(pacienteId, page),
    placeholderData: keepPreviousData,
  })
}

export function usePretriajeAuditado(id: string) {
  return useQuery({
    queryKey: claves.pretriajeAuditado(id),
    queryFn: () => filiacionApi.obtenerPretriajeAuditado(id),
  })
}

export function useConsentimientos(pacienteId: string) {
  return useQuery({
    queryKey: [...claves.paciente(pacienteId), 'consentimientos'],
    queryFn: () => filiacionApi.listarConsentimientos(pacienteId),
  })
}

export function useCampanas(filtro: FiltroCampanas, page: number) {
  return useQuery({
    queryKey: [...claves.campanas, filtro, page],
    queryFn: () => filiacionApi.listarCampanas(filtro, page),
    placeholderData: keepPreviousData,
  })
}

// ───────── Mutaciones ─────────
function useInvalidarPaciente() {
  const qc = useQueryClient()
  return async (id?: string) => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: claves.pacientes }),
      id ? qc.invalidateQueries({ queryKey: claves.paciente(id) }) : Promise.resolve(),
    ])
  }
}

export function useCrearPaciente() {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (payload: PacientePayload) => filiacionApi.crearPaciente(payload),
    onSuccess: (p) => invalidar(p.id_paciente),
  })
}

export function useActualizarPaciente(id: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (payload: Partial<PacientePayload>) => filiacionApi.actualizarPaciente(id, payload),
    onSuccess: () => invalidar(id),
  })
}

export function useBajaPaciente() {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (id: string) => filiacionApi.bajaPaciente(id),
    onSuccess: (_d, id) => invalidar(id),
  })
}

export function useRegistrarApoderado(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (payload: ApoderadoPayload) => filiacionApi.registrarApoderado(pacienteId, payload),
    onSuccess: () => invalidar(pacienteId),
  })
}

export function useActualizarApoderado(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<ApoderadoPayload> }) =>
      filiacionApi.actualizarApoderado(id, payload),
    onSuccess: () => invalidar(pacienteId),
  })
}

export function useBajaApoderado(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (id: string) => filiacionApi.bajaApoderado(id),
    onSuccess: () => invalidar(pacienteId),
  })
}

export function useRegistrarPretriaje(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (payload: PretriajePayload) => filiacionApi.registrarPretriaje(pacienteId, payload),
    onSuccess: () => invalidar(pacienteId),
  })
}

export function useActualizarPretriaje(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<PretriajePayload> }) =>
      filiacionApi.actualizarPretriaje(id, payload),
    onSuccess: async (p) => {
      await qc.invalidateQueries({ queryKey: claves.pretriajeAuditado(p.id_pretriaje) })
      await invalidar(pacienteId)
    },
  })
}

export function usePlantillaConsentimiento(pacienteId: string) {
  return useMutation({
    mutationFn: (tipo: TipoConsentimiento) => filiacionApi.descargarPlantillaConsentimiento(pacienteId, tipo),
  })
}

export function useSubirConsentimiento(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (args: { archivo: File; tipo: TipoConsentimiento; onProgreso?: (p: number) => void }) =>
      filiacionApi.subirConsentimientoFirmado(pacienteId, args.archivo, args.tipo, args.onProgreso),
    onSuccess: () => invalidar(pacienteId),
  })
}

export function useAnularConsentimiento(pacienteId: string) {
  const invalidar = useInvalidarPaciente()
  return useMutation({
    mutationFn: (id: string) => filiacionApi.anularConsentimiento(id),
    onSuccess: () => invalidar(pacienteId),
  })
}

export function useCrearCampana() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: CampanaPayload) => filiacionApi.crearCampana(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: claves.campanas }),
  })
}

export function useActualizarCampana() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<CampanaPayload> }) =>
      filiacionApi.actualizarCampana(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: claves.campanas }),
  })
}

export function useBajaCampana() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => filiacionApi.bajaCampana(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: claves.campanas }),
  })
}
