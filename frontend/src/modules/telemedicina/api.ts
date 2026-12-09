import { http, httpPublico, rutaApi, rutaTele } from './http'
import type {
  AccesoPublico,
  DetalleSala,
  FiltrosCalidad,
  FiltrosTeleconsultas,
  FinSesion,
  InicioSesion,
  ListaPaginada,
  MetricasCalidad,
  OpcionCatalogo,
  PayloadEncuesta,
  RespuestaAprovisionar,
  RespuestaEncuesta,
  ResumenTeleconsulta,
  UsuarioTele,
  ValidacionEncuesta,
} from './types'

type Obj = Record<string, unknown>

const esObjeto = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v)

function texto(v: unknown): string | null {
  if (typeof v === 'string') return v.trim() ? v : null
  if (typeof v === 'number') return String(v)
  return null
}

function nombreDe(v: unknown): string | null {
  if (typeof v === 'string') return v
  if (!esObjeto(v)) return null
  const directo = texto(v.nombre_completo) ?? texto(v.nombre)
  if (directo) return directo
  const base = esObjeto(v.persona) ? v.persona : v
  const nombres = texto(base.nombres)
  const apellidos = texto(base.apellidos)
  const unido = [nombres, apellidos].filter(Boolean).join(' ')
  return unido || null
}

const enc = encodeURIComponent

// ───────────────────────── Usuario actual ─────────────────────────
export async function obtenerUsuarioActual(): Promise<UsuarioTele> {
  const { data } = await http.get<Obj>(rutaApi('auth/me/'))
  const crudo = data.rol
  const rol =
    typeof crudo === 'string' ? crudo : esObjeto(crudo) ? texto(crudo.nombre_rol) : null
  const nivelCrudo =
    data.nivel_acceso ?? data.nivel ?? (esObjeto(crudo) ? crudo.nivel_acceso : null)
  const nivel = typeof nivelCrudo === 'number' ? nivelCrudo : null
  return { rol, nivel, personaId: texto(data.persona_id) ?? texto(data.id_persona) }
}

// ───────────────────────── EDU-0019: teleconsulta (JWT) ─────────────────────────
export async function obtenerDetalleSala(citaId: string): Promise<DetalleSala> {
  const { data } = await http.get<DetalleSala>(rutaTele(`citas/${enc(citaId)}/detalle-sala/`))
  return data
}

export async function aprovisionarSala(citaId: string): Promise<RespuestaAprovisionar> {
  const resp = await http.post<DetalleSala>(rutaTele(`citas/${enc(citaId)}/aprovisionar-sala/`), undefined, {
    // 202 = reintento exponencial encolado; 502 = aprovisionamiento fallido (el cuerpo sigue siendo el detalle).
    validateStatus: (s) => s === 200 || s === 202 || s === 502,
  })
  return { detalle: resp.data, status: resp.status }
}

export async function iniciarSesion(citaId: string): Promise<InicioSesion> {
  const { data } = await http.post<InicioSesion>(rutaTele(`citas/${enc(citaId)}/iniciar-sesion/`))
  return data
}

export async function finalizarSesion(citaId: string): Promise<FinSesion> {
  const { data } = await http.post<FinSesion>(rutaTele(`citas/${enc(citaId)}/finalizar-sesion/`))
  return data
}

export async function regenerarEnlace(citaId: string, motivo: string): Promise<DetalleSala> {
  const { data } = await http.post<DetalleSala>(rutaTele(`citas/${enc(citaId)}/regenerar-enlace/`), { motivo })
  return data
}

// ───────────────────────── Públicos (AllowAny, sin JWT) ─────────────────────────
export async function resolverAccesoPublico(token: string): Promise<AccesoPublico> {
  const { data } = await httpPublico.get<AccesoPublico>(rutaTele(`acceso-publico/${enc(token)}/`))
  return data
}

export async function validarTokenEncuesta(token: string): Promise<ValidacionEncuesta> {
  const { data } = await httpPublico.get<ValidacionEncuesta>(rutaTele(`encuestas/validar-token/${enc(token)}/`))
  return data
}

export async function responderEncuesta(token: string, payload: PayloadEncuesta): Promise<RespuestaEncuesta> {
  const { data } = await httpPublico.post<RespuestaEncuesta>(rutaTele(`encuestas/responder/${enc(token)}/`), payload)
  return data
}

// ───────────────────────── EDU-0036: métricas (JWT) ─────────────────────────
export async function obtenerMetricas(filtros: FiltrosCalidad): Promise<MetricasCalidad> {
  const params: Record<string, string | number | boolean> = { page: filtros.page ?? 1 }
  if (filtros.page_size) params.page_size = filtros.page_size
  if (filtros.especialidad) params.especialidad = filtros.especialidad
  if (filtros.especialista) params.especialista = filtros.especialista
  if (filtros.desde) params.desde = filtros.desde
  if (filtros.hasta) params.hasta = filtros.hasta
  if (filtros.solo_alertas) params.solo_alertas = true
  const { data } = await http.get<MetricasCalidad>(rutaTele('encuestas/metricas/'), { params })
  return data
}

// ───────────────────────── Datos de otros paquetes (tolerantes a la forma) ─────────────────────────
function normalizarLista(data: unknown): { results: Obj[]; count: number } {
  if (Array.isArray(data)) {
    const results = data.filter(esObjeto)
    return { results, count: results.length }
  }
  if (esObjeto(data)) {
    const results = Array.isArray(data.results) ? data.results.filter(esObjeto) : []
    const count = typeof data.count === 'number' ? data.count : results.length
    return { results, count }
  }
  return { results: [], count: 0 }
}

function resumenCita(raw: Obj): ResumenTeleconsulta | null {
  const id = texto(raw.id_cita) ?? texto(raw.id)
  if (!id) return null
  const horario = esObjeto(raw.horario) ? raw.horario : {}
  return {
    id_cita: id,
    codigo_cita: texto(raw.codigo_cita) ?? id.slice(0, 8),
    estado_cita: texto(raw.estado_cita) ?? texto(raw.estado) ?? '',
    modalidad: texto(raw.modalidad) ?? '',
    fecha: texto(raw.fecha) ?? texto(horario.fecha) ?? texto(raw.fecha_cita),
    hora_inicio: texto(raw.hora_inicio) ?? texto(horario.hora_inicio),
    paciente: texto(raw.paciente_nombre) ?? nombreDe(raw.paciente) ?? '—',
    especialista: texto(raw.especialista_nombre) ?? nombreDe(raw.especialista) ?? '—',
  }
}

/** Citas virtuales del usuario (PKG-02, ya aisladas por rol en el backend). */
export async function listarTeleconsultas(filtros: FiltrosTeleconsultas): Promise<ListaPaginada<ResumenTeleconsulta>> {
  const params: Record<string, string | number> = { modalidad: 'VIRTUAL', page: filtros.page ?? 1 }
  if (filtros.estado) params.estado_cita = filtros.estado
  const { data } = await http.get<unknown>(rutaApi('citas/reservas/'), { params })
  const lista = normalizarLista(data)
  const results = lista.results.map(resumenCita).filter((r): r is ResumenTeleconsulta => r !== null)
  return { count: lista.count, results }
}

/** Solo necesitamos el paciente de la cita para redirigir a la evolución clínica (PKG-03). */
export async function obtenerCitaBasica(citaId: string): Promise<{ idPaciente: string | null }> {
  const { data } = await http.get<Obj>(rutaApi(`citas/reservas/${enc(citaId)}/`))
  const paciente = data.paciente
  const idPaciente =
    texto(data.id_paciente) ??
    (esObjeto(paciente) ? texto(paciente.id_paciente) ?? texto(paciente.id) : texto(paciente))
  return { idPaciente }
}

export async function listarEspecialidades(): Promise<OpcionCatalogo[]> {
  const { data } = await http.get<unknown>(rutaApi('citas/especialidades/'))
  return normalizarLista(data)
    .results.map((e) => ({ id: texto(e.id_especialidad) ?? texto(e.id) ?? '', nombre: texto(e.nombre) ?? '' }))
    .filter((o) => o.id && o.nombre)
}
