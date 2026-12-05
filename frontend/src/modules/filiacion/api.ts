import { isAxiosError } from 'axios'
import { axiosClient } from '@/api/axiosClient'
import type {
  Apoderado,
  ApoderadoPayload,
  Campana,
  CampanaPayload,
  Consentimiento,
  FiltroCampanas,
  FiltrosPacientes,
  Pagina,
  Paciente,
  PacientePayload,
  Pretriaje,
  PretriajeAuditado,
  PretriajePayload,
  Semaforo,
  TipoConsentimiento,
} from './types'

const BASE = '/filiacion'

/** Quita parámetros vacíos para no enviar `?search=&estado=`. */
function limpiar(params: object): Record<string, string | number | boolean> {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== undefined && v !== null),
  ) as Record<string, string | number | boolean>
}

/** Con responseType 'blob' los errores JSON llegan como Blob: se parsean para mensajeDeError. */
async function normalizarErrorBlob(error: unknown): Promise<never> {
  if (isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      error.response.data = JSON.parse(await error.response.data.text())
    } catch {
      error.response.data = {}
    }
  }
  throw error
}

export const filiacionApi = {
  // ───────── Pacientes (EDU-0014) ─────────
  listarPacientes: async (filtros: FiltrosPacientes): Promise<Pagina<Paciente>> =>
    (await axiosClient.get<Pagina<Paciente>>(`${BASE}/pacientes/`, { params: limpiar(filtros) })).data,

  obtenerPaciente: async (id: string): Promise<Paciente> =>
    (await axiosClient.get<Paciente>(`${BASE}/pacientes/${id}/`)).data,

  crearPaciente: async (payload: PacientePayload): Promise<Paciente> =>
    (await axiosClient.post<Paciente>(`${BASE}/pacientes/`, payload)).data,

  actualizarPaciente: async (id: string, payload: Partial<PacientePayload>): Promise<Paciente> =>
    (await axiosClient.patch<Paciente>(`${BASE}/pacientes/${id}/`, payload)).data,

  bajaPaciente: async (id: string): Promise<void> => {
    await axiosClient.delete(`${BASE}/pacientes/${id}/`)
  },

  obtenerSemaforo: async (id: string): Promise<Semaforo> =>
    (await axiosClient.get<Semaforo>(`${BASE}/pacientes/${id}/semaforo-habilitacion/`)).data,

  // ───────── Apoderados (EDU-0021) ─────────
  listarApoderados: async (pacienteId: string): Promise<Apoderado[]> =>
    (await axiosClient.get<Apoderado[]>(`${BASE}/pacientes/${pacienteId}/apoderados/`)).data,

  registrarApoderado: async (pacienteId: string, payload: ApoderadoPayload): Promise<Apoderado> =>
    (await axiosClient.post<Apoderado>(`${BASE}/pacientes/${pacienteId}/apoderados/`, payload)).data,

  actualizarApoderado: async (id: string, payload: Partial<ApoderadoPayload>): Promise<Apoderado> =>
    (await axiosClient.patch<Apoderado>(`${BASE}/apoderados/${id}/`, payload)).data,

  bajaApoderado: async (id: string): Promise<void> => {
    await axiosClient.delete(`${BASE}/apoderados/${id}/`)
  },

  // ───────── Pre-triaje (EDU-0022 / EDU-0023) ─────────
  listarPretriajes: async (pacienteId: string, page = 1): Promise<Pagina<Pretriaje>> =>
    (await axiosClient.get<Pagina<Pretriaje>>(`${BASE}/pacientes/${pacienteId}/pretriaje/`, { params: { page } }))
      .data,

  registrarPretriaje: async (pacienteId: string, payload: PretriajePayload): Promise<Pretriaje> =>
    (await axiosClient.post<Pretriaje>(`${BASE}/pacientes/${pacienteId}/pretriaje/`, payload)).data,

  actualizarPretriaje: async (id: string, payload: Partial<PretriajePayload>): Promise<Pretriaje> =>
    (await axiosClient.patch<Pretriaje>(`${BASE}/pretriaje/${id}/`, payload)).data,

  obtenerPretriajeAuditado: async (id: string): Promise<PretriajeAuditado> =>
    (await axiosClient.get<PretriajeAuditado>(`${BASE}/pretriaje/${id}/`)).data,

  // ───────── Consentimiento informado (EDU-0029) ─────────
  listarConsentimientos: async (pacienteId: string): Promise<Consentimiento[]> =>
    (await axiosClient.get<Consentimiento[]>(`${BASE}/pacientes/${pacienteId}/consentimiento/`)).data,

  descargarPlantillaConsentimiento: async (pacienteId: string, tipo: TipoConsentimiento): Promise<Blob> => {
    try {
      const { data } = await axiosClient.get<Blob>(
        `${BASE}/pacientes/${pacienteId}/consentimiento/plantilla-pdf/`,
        { params: { tipo }, responseType: 'blob' },
      )
      return data
    } catch (error) {
      return normalizarErrorBlob(error)
    }
  },

  subirConsentimientoFirmado: async (
    pacienteId: string,
    archivo: File,
    tipo: TipoConsentimiento,
    onProgreso?: (porcentaje: number) => void,
  ): Promise<Consentimiento> => {
    const form = new FormData()
    form.append('archivo', archivo)
    form.append('tipo_consentimiento', tipo)
    // El cliente base fija application/json: sin este header Axios serializaría el FormData a JSON.
    const { data } = await axiosClient.post<Consentimiento>(
      `${BASE}/pacientes/${pacienteId}/consentimiento/subir-firmado/`,
      form,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120_000,
        onUploadProgress: (e) => {
          if (e.total && onProgreso) onProgreso(Math.round((e.loaded / e.total) * 100))
        },
      },
    )
    return data
  },

  anularConsentimiento: async (id: string): Promise<void> => {
    await axiosClient.delete(`${BASE}/consentimientos/${id}/`)
  },

  // ───────── Campañas de salud (EDU-0035) ─────────
  listarCampanas: async (filtro: FiltroCampanas, page = 1): Promise<Pagina<Campana>> => {
    const params: Record<string, string | number> = { page }
    if (filtro === 'vigente') params.vigente = 'true'
    if (filtro === 'activo') params.activo = 'true'
    if (filtro === 'inactivo') params.activo = 'false'
    return (await axiosClient.get<Pagina<Campana>>(`${BASE}/campanas/`, { params })).data
  },

  crearCampana: async (payload: CampanaPayload): Promise<Campana> =>
    (await axiosClient.post<Campana>(`${BASE}/campanas/`, payload)).data,

  actualizarCampana: async (id: string, payload: Partial<CampanaPayload>): Promise<Campana> =>
    (await axiosClient.patch<Campana>(`${BASE}/campanas/${id}/`, payload)).data,

  bajaCampana: async (id: string): Promise<void> => {
    await axiosClient.delete(`${BASE}/campanas/${id}/`)
  },
}
