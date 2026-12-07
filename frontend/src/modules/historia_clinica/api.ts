import { CITAS, FILIACION, HC, descargarArchivo, http } from './http'
import type {
  CitaResumen,
  CuerpoDerivacion,
  CuerpoDiagnostico,
  CuerpoEdicionEvolucion,
  CuerpoEstadoDerivacion,
  CuerpoReceta,
  Derivacion,
  Diagnostico,
  DocumentoComp,
  EspecialidadRef,
  Evolucion,
  Expediente,
  FiltrosEvolucion,
  PacienteResumen,
  Paginado,
  Receta,
  ResultadoCie10,
} from './types'

const limpiar = (p: Record<string, string | number | undefined>) =>
  Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined && v !== ''))

// ───────────── Expediente ─────────────
export const obtenerExpediente = async (pacienteId: string) =>
  (await http.get<Expediente>(`${HC}/pacientes/${pacienteId}/expediente/`)).data

export const actualizarResumenBasal = async (pacienteId: string, resumen_basal: string) =>
  (await http.patch<{ id_historia: string; resumen_basal: string }>(`${HC}/pacientes/${pacienteId}/resumen-basal/`, { resumen_basal })).data

// ───────────── Evoluciones ─────────────
export const listarEvoluciones = async (pacienteId: string, filtros: FiltrosEvolucion = {}, pagina = 1) =>
  (
    await http.get<Paginado<Evolucion>>(`${HC}/pacientes/${pacienteId}/evoluciones/`, {
      params: limpiar({ ...filtros, page: pagina }),
    })
  ).data

/** Recorre las páginas (máx. 8 × 25) para diagnósticos acumulados, filtros y vínculo con citas. */
export async function listarTodasEvoluciones(pacienteId: string): Promise<Evolucion[]> {
  const todas: Evolucion[] = []
  for (let pagina = 1; pagina <= 8; pagina += 1) {
    const r = await listarEvoluciones(pacienteId, {}, pagina)
    todas.push(...r.results)
    if (!r.next) break
  }
  return todas
}

export const obtenerEvolucion = async (id: string) => (await http.get<Evolucion>(`${HC}/evoluciones/${id}/`)).data

export const crearEvolucion = async (pacienteId: string, id_cita: string) =>
  (await http.post<Evolucion>(`${HC}/pacientes/${pacienteId}/evoluciones/`, { id_cita })).data

export const editarEvolucion = async (id: string, cambios: CuerpoEdicionEvolucion) =>
  (await http.patch<Evolucion>(`${HC}/evoluciones/${id}/`, cambios)).data

export const firmarCerrarEvolucion = async (id: string) =>
  (await http.post<{ evolucion: Evolucion; cita_habilitada_para_atendida: boolean }>(`${HC}/evoluciones/${id}/firmar-cerrar/`)).data

// ───────────── Diagnósticos ─────────────
export const buscarCie10 = async (q: string) =>
  (await http.get<{ resultados: ResultadoCie10[] }>(`${HC}/catalogo-cie10/`, { params: { q } })).data.resultados

export const asignarDiagnostico = async (evolucionId: string, cuerpo: CuerpoDiagnostico) =>
  (await http.post<Diagnostico>(`${HC}/evoluciones/${evolucionId}/diagnosticos/`, cuerpo)).data

export const quitarDiagnostico = async (evolucionId: string, diagnosticoId: string) => {
  await http.delete(`${HC}/evoluciones/${evolucionId}/diagnosticos/${diagnosticoId}/`)
}

// ───────────── Recetas ─────────────
export const listarRecetas = async (evolucionId: string) =>
  (await http.get<Receta[]>(`${HC}/evoluciones/${evolucionId}/recetas/`)).data

export const emitirReceta = async (evolucionId: string, cuerpo: CuerpoReceta) =>
  (await http.post<Receta>(`${HC}/evoluciones/${evolucionId}/recetas/`, cuerpo)).data

export const anularReceta = async (recetaId: string, motivo: string) =>
  (await http.post<{ id_receta: string; anulada: boolean }>(`${HC}/recetas/${recetaId}/anular/`, { motivo })).data

export const descargarRecetaPdf = (recetaId: string) =>
  descargarArchivo(`${HC}/recetas/${recetaId}/descargar-pdf/`, `receta_${recetaId.slice(0, 8)}.pdf`)

// ───────────── Documentos complementarios ─────────────
export const listarDocumentos = async (pacienteId: string, pagina = 1) =>
  (await http.get<Paginado<DocumentoComp>>(`${HC}/pacientes/${pacienteId}/documentos/`, { params: { page: pagina } })).data

export const subirDocumento = async (pacienteId: string, formData: FormData, onProgreso?: (pct: number) => void) =>
  (
    await http.post<DocumentoComp>(`${HC}/pacientes/${pacienteId}/documentos/`, formData, {
      onUploadProgress: (e) => {
        if (onProgreso && e.total) onProgreso(Math.round((e.loaded * 100) / e.total))
      },
    })
  ).data

export const descargarDocumento = (documentoId: string, nombre: string) =>
  descargarArchivo(`${HC}/documentos/${documentoId}/descargar/`, nombre)

export const bajaDocumento = async (documentoId: string) => {
  await http.delete(`${HC}/documentos/${documentoId}/`)
}

// ───────────── Derivaciones ─────────────
export const listarDerivaciones = async (pacienteId: string) =>
  (await http.get<Derivacion[]>(`${HC}/pacientes/${pacienteId}/derivaciones/`)).data

export const crearDerivacion = async (pacienteId: string, cuerpo: CuerpoDerivacion) =>
  (await http.post<Derivacion>(`${HC}/pacientes/${pacienteId}/derivaciones/`, cuerpo)).data

export const cambiarEstadoDerivacion = async (derivacionId: string, cuerpo: CuerpoEstadoDerivacion) =>
  (await http.patch<Derivacion>(`${HC}/derivaciones/${derivacionId}/estado/`, cuerpo)).data

// ───────────── Datos de otros paquetes (normalizados de forma tolerante) ─────────────
type Crudo = Record<string, unknown>
const texto = (v: unknown): string => (v === undefined || v === null ? '' : String(v))
const filasDe = (data: unknown): Crudo[] => {
  if (Array.isArray(data)) return data as Crudo[]
  const r = (data as { results?: unknown } | null)?.results
  return Array.isArray(r) ? (r as Crudo[]) : []
}

export function normalizarPaciente(raw: Crudo): PacienteResumen | null {
  const persona = (raw.persona && typeof raw.persona === 'object' ? raw.persona : raw) as Crudo
  const id = texto(raw.id_paciente ?? raw.id ?? persona.id_persona)
  if (!id) return null
  const nombres = texto(persona.nombres ?? raw.nombres)
  const apellidos = texto(persona.apellidos ?? raw.apellidos)
  return {
    id_paciente: id,
    nombre_completo: texto(raw.nombre_completo) || `${nombres} ${apellidos}`.trim() || 'Sin nombre',
    nro_documento: texto(persona.nro_documento ?? raw.nro_documento ?? raw.dni),
    codigo_paciente: texto(raw.codigo_paciente),
    edad: texto(raw.edad_calculada ?? raw.edad),
  }
}

export async function buscarPacientes(termino: string): Promise<PacienteResumen[]> {
  const { data } = await http.get<unknown>(`${FILIACION}/pacientes/`, { params: { search: termino } })
  return filasDe(data)
    .map(normalizarPaciente)
    .filter((p): p is PacienteResumen => p !== null)
}

export async function listarEspecialidades(): Promise<EspecialidadRef[]> {
  const { data } = await http.get<unknown>(`${CITAS}/especialidades/`)
  return filasDe(data)
    .map((f) => ({
      id_especialidad: texto(f.id_especialidad ?? f.id),
      nombre: texto(f.nombre),
      area_clinica: texto(f.area_clinica) as EspecialidadRef['area_clinica'],
    }))
    .filter((e) => e.id_especialidad !== '')
}

/**
 * Citas del paciente. Se envían `paciente` e `id_paciente` como filtro y además se filtra en cliente,
 * por si el backend de citas ignora esos parámetros. Ajustar aquí si PKG-02 usa otro nombre.
 */
export async function listarCitasPaciente(pacienteId: string): Promise<CitaResumen[]> {
  const { data } = await http.get<unknown>(`${CITAS}/reservas/`, {
    params: { paciente: pacienteId, id_paciente: pacienteId },
  })
  return filasDe(data)
    .filter((f) => {
      const p = (f.paciente && typeof f.paciente === 'object' ? (f.paciente as Crudo).id_paciente : f.paciente) ?? f.id_paciente ?? f.paciente_id
      return p === undefined || texto(p) === pacienteId
    })
    .map((f) => {
      const horario = (f.horario && typeof f.horario === 'object' ? f.horario : {}) as Crudo
      return {
        id_cita: texto(f.id_cita ?? f.id),
        codigo_cita: texto(f.codigo_cita),
        estado_cita: texto(f.estado_cita ?? f.estado),
        fecha: texto(f.fecha ?? horario.fecha) || null,
      }
    })
    .filter((c) => c.id_cita !== '')
}
