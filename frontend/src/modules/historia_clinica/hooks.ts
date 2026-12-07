import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useUsuarioActual } from '@/modules/citas/hooks'
import * as api from './api'
import { permisosHC } from './permisos'
import type {
  CuerpoDerivacion,
  CuerpoDiagnostico,
  CuerpoEdicionEvolucion,
  CuerpoEstadoDerivacion,
  CuerpoReceta,
  Evolucion,
  FiltrosEvolucion,
} from './types'

export const claves = {
  expediente: (id: string) => ['hc', 'expediente', id] as const,
  evoluciones: (id: string, filtros: FiltrosEvolucion, pagina: number) => ['hc', 'evoluciones', id, filtros, pagina] as const,
  todas: (id: string) => ['hc', 'todas', id] as const,
  documentos: (id: string, pagina: number) => ['hc', 'documentos', id, pagina] as const,
  derivaciones: (id: string) => ['hc', 'derivaciones', id] as const,
  citas: (id: string) => ['hc', 'citas', id] as const,
  evolucion: (id: string) => ['hc-evolucion', id] as const,
  recetas: (evolucionId: string) => ['hc-recetas', evolucionId] as const,
  especialidades: ['hc-especialidades'] as const,
}

/** Invalida todo lo que depende de un paciente (las claves llevan el id del paciente en la posición 2). */
function invalidarPaciente(qc: QueryClient, pacienteId: string) {
  return qc.invalidateQueries({ predicate: (q) => q.queryKey[0] === 'hc' && q.queryKey[2] === pacienteId })
}

// ───────────── Usuario ─────────────
export function useContextoUsuario() {
  const { data, isLoading, isError, error } = useUsuarioActual()
  const u = (data ?? null) as unknown as Record<string, unknown> | null
  const rolRaw = u?.rol
  const rol =
    typeof rolRaw === 'string'
      ? rolRaw
      : rolRaw && typeof rolRaw === 'object'
        ? String((rolRaw as Record<string, unknown>).nombre_rol ?? '')
        : ''
  const personaId = String(u?.persona_id ?? u?.id_persona ?? '') || null
  return { cargando: isLoading, error: isError ? error : null, rol, personaId, permisos: permisosHC(rol) }
}

// ───────────── Lecturas ─────────────
export const useExpediente = (id: string) =>
  useQuery({ queryKey: claves.expediente(id), queryFn: () => api.obtenerExpediente(id), enabled: !!id })

export const useEvoluciones = (id: string, filtros: FiltrosEvolucion, pagina: number) =>
  useQuery({
    queryKey: claves.evoluciones(id, filtros, pagina),
    queryFn: () => api.listarEvoluciones(id, filtros, pagina),
    enabled: !!id,
    placeholderData: keepPreviousData,
  })

export const useEvolucionesTodas = (id: string, enabled = true) =>
  useQuery({ queryKey: claves.todas(id), queryFn: () => api.listarTodasEvoluciones(id), enabled: !!id && enabled })

export const useEvolucion = (id: string, inicial?: Evolucion) =>
  useQuery({ queryKey: claves.evolucion(id), queryFn: () => api.obtenerEvolucion(id), initialData: inicial })

export const useRecetasEvolucion = (evolucionId: string, enabled = true) =>
  useQuery({ queryKey: claves.recetas(evolucionId), queryFn: () => api.listarRecetas(evolucionId), enabled })

export const useRecetasMultiples = (evolucionIds: string[]) =>
  useQueries({
    queries: evolucionIds.map((id) => ({ queryKey: claves.recetas(id), queryFn: () => api.listarRecetas(id) })),
  })

export const useDocumentos = (id: string, pagina: number, enabled = true) =>
  useQuery({
    queryKey: claves.documentos(id, pagina),
    queryFn: () => api.listarDocumentos(id, pagina),
    enabled: !!id && enabled,
    placeholderData: keepPreviousData,
  })

export const useDerivaciones = (id: string) =>
  useQuery({ queryKey: claves.derivaciones(id), queryFn: () => api.listarDerivaciones(id), enabled: !!id })

export const useEspecialidades = () =>
  useQuery({ queryKey: claves.especialidades, queryFn: api.listarEspecialidades, staleTime: 5 * 60_000 })

export const useCitasPaciente = (id: string, enabled = true) =>
  useQuery({ queryKey: claves.citas(id), queryFn: () => api.listarCitasPaciente(id), enabled: !!id && enabled })

export const useCatalogoCie10 = (q: string) =>
  useQuery({
    queryKey: ['hc-cie10', q],
    queryFn: () => api.buscarCie10(q),
    enabled: q.trim().length >= 2,
    staleTime: 10 * 60_000,
  })

export const useBuscarPacientes = (termino: string) =>
  useQuery({
    queryKey: ['hc-buscar-pacientes', termino],
    queryFn: () => api.buscarPacientes(termino),
    enabled: termino.trim().length >= 3,
  })

// ───────────── Mutaciones ─────────────
export function useCrearEvolucion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ pacienteId, idCita }: { pacienteId: string; idCita: string }) => api.crearEvolucion(pacienteId, idCita),
    onSuccess: (_d, v) => invalidarPaciente(qc, v.pacienteId),
  })
}

export function useEditarEvolucion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, cambios }: { id: string; pacienteId: string; cambios: CuerpoEdicionEvolucion }) =>
      api.editarEvolucion(id, cambios),
    onSuccess: (data, v) => {
      qc.setQueryData(claves.evolucion(v.id), data)
      return invalidarPaciente(qc, v.pacienteId)
    },
  })
}

export function useFirmarCerrar() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id }: { id: string; pacienteId: string }) => api.firmarCerrarEvolucion(id),
    onSuccess: (data, v) => {
      qc.setQueryData(claves.evolucion(v.id), data.evolucion)
      return invalidarPaciente(qc, v.pacienteId)
    },
  })
}

export function useAsignarDiagnostico() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ evolucionId, cuerpo }: { evolucionId: string; pacienteId: string; cuerpo: CuerpoDiagnostico }) =>
      api.asignarDiagnostico(evolucionId, cuerpo),
    onSuccess: (_d, v) => Promise.all([qc.invalidateQueries({ queryKey: claves.evolucion(v.evolucionId) }), invalidarPaciente(qc, v.pacienteId)]),
  })
}

export function useQuitarDiagnostico() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ evolucionId, diagnosticoId }: { evolucionId: string; pacienteId: string; diagnosticoId: string }) =>
      api.quitarDiagnostico(evolucionId, diagnosticoId),
    onSuccess: (_d, v) => Promise.all([qc.invalidateQueries({ queryKey: claves.evolucion(v.evolucionId) }), invalidarPaciente(qc, v.pacienteId)]),
  })
}

export function useEmitirReceta() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ evolucionId, cuerpo }: { evolucionId: string; pacienteId: string; cuerpo: CuerpoReceta }) =>
      api.emitirReceta(evolucionId, cuerpo),
    onSuccess: (_d, v) => Promise.all([qc.invalidateQueries({ queryKey: claves.recetas(v.evolucionId) }), invalidarPaciente(qc, v.pacienteId)]),
  })
}

export function useAnularReceta() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ recetaId, motivo }: { recetaId: string; evolucionId: string; pacienteId: string; motivo: string }) =>
      api.anularReceta(recetaId, motivo),
    onSuccess: (_d, v) => Promise.all([qc.invalidateQueries({ queryKey: claves.recetas(v.evolucionId) }), invalidarPaciente(qc, v.pacienteId)]),
  })
}

export function useSubirDocumento() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ pacienteId, formData, onProgreso }: { pacienteId: string; formData: FormData; onProgreso?: (p: number) => void }) =>
      api.subirDocumento(pacienteId, formData, onProgreso),
    onSuccess: (_d, v) => invalidarPaciente(qc, v.pacienteId),
  })
}

export function useBajaDocumento() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ documentoId }: { documentoId: string; pacienteId: string }) => api.bajaDocumento(documentoId),
    onSuccess: (_d, v) => invalidarPaciente(qc, v.pacienteId),
  })
}

export function useCrearDerivacion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ pacienteId, cuerpo }: { pacienteId: string; cuerpo: CuerpoDerivacion }) => api.crearDerivacion(pacienteId, cuerpo),
    onSuccess: (_d, v) => invalidarPaciente(qc, v.pacienteId),
  })
}

export function useCambiarEstadoDerivacion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ derivacionId, cuerpo }: { derivacionId: string; pacienteId: string; cuerpo: CuerpoEstadoDerivacion }) =>
      api.cambiarEstadoDerivacion(derivacionId, cuerpo),
    onSuccess: (_d, v) => invalidarPaciente(qc, v.pacienteId),
  })
}

export function useActualizarResumenBasal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ pacienteId, resumen }: { pacienteId: string; resumen: string }) => api.actualizarResumenBasal(pacienteId, resumen),
    onSuccess: (_d, v) => invalidarPaciente(qc, v.pacienteId),
  })
}
