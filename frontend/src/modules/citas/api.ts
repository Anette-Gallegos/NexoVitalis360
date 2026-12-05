import { axiosClient } from '../../api/axiosClient'
import type { Paciente } from '../filiacion/types'
import type {
  CitaDetalle,
  CitaLista,
  Especialidad,
  Especialista,
  FiltrosCitas,
  FiltrosEspecialistas,
  FiltrosHorarios,
  Horario,
  LockTemporal,
  PacienteOpcion,
  Paginado,
  PayloadActualizarEspecialista,
  PayloadCrearEspecialista,
  PayloadGenerarLote,
  PayloadPrecondiciones,
  PayloadReprogramar,
  PayloadReserva,
  Precondiciones,
  UsuarioActual,
} from './types'

/** Ruta de pacientes de PKG-01 (confirmada con filiacion/api.ts). */
const RUTA_PACIENTES = '/filiacion/pacientes/'

type Params = Record<string, string | number | boolean | null | undefined>

function limpiar(params: Params = {}): Record<string, string | number | boolean> {
  const salida: Record<string, string | number | boolean> = {}
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') salida[k] = v
  }
  return salida
}

/** Recorre todas las páginas (el backend pagina a 25 en citas/especialistas y hasta 100 en horarios). */
async function traerTodas<T>(ruta: string, params: Params = {}, maxPaginas = 10): Promise<T[]> {
  const acumulado: T[] = []
  for (let page = 1; page <= maxPaginas; page += 1) {
    const { data } = await axiosClient.get<Paginado<T>>(ruta, { params: limpiar({ ...params, page }) })
    acumulado.push(...data.results)
    if (!data.next) break
  }
  return acumulado
}

const base = 'citas'

export const citasApi = {
  // ───────── Sesión ─────────
  async obtenerUsuarioActual(): Promise<UsuarioActual> {
    const { data } = await axiosClient.get<UsuarioActual>('/auth/me/')
    return data
  },

  // ───────── Pacientes (PKG-01, solo lectura) ─────────
  async buscarPacientes(q: string): Promise<PacienteOpcion[]> {
    const { data } = await axiosClient.get<Paginado<Paciente>>(RUTA_PACIENTES, {
      params: limpiar({ search: q, page_size: 10 }),
    })
    return data.results.map((p) => ({
      id_paciente: p.id_paciente,
      nombre: `${p.nombres} ${p.apellidos}`.trim(),
      documento: p.nro_documento,
    }))
  },

  // ───────── Especialidades / especialistas (B3) ─────────
  async listarEspecialidades(): Promise<Especialidad[]> {
    const { data } = await axiosClient.get<Especialidad[]>(`${base}/especialidades/`)
    return data
  },
  async crearEspecialidad(payload: Pick<Especialidad, 'nombre' | 'area_clinica'> & { duracion_default_min?: number }) {
    const { data } = await axiosClient.post<Especialidad>(`${base}/especialidades/`, payload)
    return data
  },
  listarEspecialistas(filtros: FiltrosEspecialistas = {}): Promise<Especialista[]> {
    return traerTodas<Especialista>(`${base}/especialistas/`, { ...filtros })
  },
  async crearEspecialista(payload: PayloadCrearEspecialista): Promise<Especialista> {
    const { data } = await axiosClient.post<Especialista>(`${base}/especialistas/`, payload)
    return data
  },
  async actualizarEspecialista(id: string, payload: PayloadActualizarEspecialista): Promise<Especialista> {
    const { data } = await axiosClient.patch<Especialista>(`${base}/especialistas/${id}/`, payload)
    return data
  },
  async darBajaEspecialista(id: string): Promise<void> {
    await axiosClient.delete(`${base}/especialistas/${id}/`)
  },

  // ───────── Horarios (B3) ─────────
  listarHorarios(filtros: FiltrosHorarios = {}): Promise<Horario[]> {
    return traerTodas<Horario>(`${base}/horarios/`, { page_size: 100, ...filtros })
  },
  async generarLote(payload: PayloadGenerarLote): Promise<{ total_creados: number; horarios: Horario[] }> {
    const { data } = await axiosClient.post<{ total_creados: number; horarios: Horario[] }>(
      `${base}/horarios/generar-lote/`,
      payload,
    )
    return data
  },
  async bloquearHorario(id: string, bloquear: boolean): Promise<Horario> {
    const { data } = await axiosClient.patch<Horario>(`${base}/horarios/${id}/bloquear/`, { bloquear })
    return data
  },
  async eliminarHorario(id: string): Promise<void> {
    await axiosClient.delete(`${base}/horarios/${id}/`)
  },
  async bloquearSlotTemporal(id: string): Promise<LockTemporal> {
    const { data } = await axiosClient.post<LockTemporal>(`${base}/horarios/${id}/lock-temporal/`)
    return data
  },
  async liberarSlotTemporal(id: string): Promise<void> {
    await axiosClient.delete(`${base}/horarios/${id}/lock-temporal/`)
  },

  // ───────── Citas (B4) ─────────
  listarTodasCitas(filtros: FiltrosCitas = {}): Promise<CitaLista[]> {
    return traerTodas<CitaLista>(`${base}/reservas/`, { ...filtros }, 8)
  },
  async listarCitasPagina(filtros: FiltrosCitas = {}): Promise<Paginado<CitaLista>> {
    const { data } = await axiosClient.get<Paginado<CitaLista>>(`${base}/reservas/`, {
      params: limpiar({ ...filtros }),
    })
    return data
  },
  async obtenerCita(id: string): Promise<CitaDetalle> {
    const { data } = await axiosClient.get<CitaDetalle>(`${base}/reservas/${id}/`)
    return data
  },
  async validarPrecondiciones(payload: PayloadPrecondiciones): Promise<Precondiciones> {
    const { data } = await axiosClient.post<Precondiciones>(`${base}/reservas/validar-precondiciones/`, payload)
    return data
  },
  async reservarCita(payload: PayloadReserva): Promise<CitaDetalle> {
    const { data } = await axiosClient.post<CitaDetalle>(`${base}/reservas/`, payload)
    return data
  },
  async transicionarEstado(id: string, estadoNuevo: string, motivo: string): Promise<CitaDetalle> {
    const { data } = await axiosClient.post<CitaDetalle>(`${base}/reservas/${id}/transicionar-estado/`, {
      estado_nuevo: estadoNuevo,
      motivo_cambio: motivo,
    })
    return data
  },
  async reprogramarCita(id: string, payload: PayloadReprogramar): Promise<CitaDetalle> {
    const { data } = await axiosClient.post<CitaDetalle>(`${base}/reservas/${id}/reprogramar/`, payload)
    return data
  },
}