export type EstadoAprovisionamiento = 'PENDIENTE' | 'LISTO' | 'FALLIDO'

export type EstadoCita =
  | 'SOLICITADA'
  | 'PENDIENTE'
  | 'CONFIRMADA'
  | 'EN_ATENCION'
  | 'ATENDIDA'
  | 'CANCELADA'
  | 'REPROGRAMADA'
  | 'NO_ASISTIO'

export interface VentanaAcceso {
  abierta: boolean
  desde: string
  hasta: string
  segundos_para_apertura: number
  segundos_para_cierre: number
}

export interface SalaInfo {
  estado_aprovisionamiento: EstadoAprovisionamiento | null
  url_enlace_meet: string | null
  codigo_sala: string | null
  pin_acceso: string | null
  inicio_real: string | null
  fin_real: string | null
  duracion_min: number | null
  regenerado_veces: number
}

export interface BloqueosSala {
  alerta_roja: boolean
  sin_consentimiento: boolean
}

export interface DetalleSala {
  cita_id: string
  codigo_cita: string
  modalidad: string
  estado_cita: EstadoCita
  especialista: string
  especialidad: string
  paciente: string
  sala: SalaInfo
  ventana: VentanaAcceso
  bloqueos: BloqueosSala
  puede_unirse: boolean
  enlace_acceso_apoderado: string | null
}

/** POST aprovisionar-sala: 200 (listo), 202 (reintento encolado) o 502 (fallido) devuelven el mismo cuerpo. */
export interface RespuestaAprovisionar {
  detalle: DetalleSala
  status: number
}

export interface InicioSesion {
  cita_id: string
  estado_cita: EstadoCita
  inicio_real: string
}

export interface FinSesion {
  cita_id: string
  inicio_real: string
  fin_real: string
  duracion_min: number
  habilita_evolucion: boolean
}

export interface AccesoPublico {
  redirect_url: string
  codigo_sala: string
  pin_acceso: string
  especialista: string
  especialidad: string
  ventana: VentanaAcceso
}

export interface ValidacionEncuesta {
  valida: boolean
  especialidad: string
  fecha_atencion: string
  especialista: string
  vence_en: string
}

export interface PayloadEncuesta {
  puntuacion_atencion: number
  puntuacion_plataforma: number
  comentario: string
}

export interface RespuestaEncuesta {
  codigo: string
  detalle: string
}

export interface FiltrosCalidad {
  especialidad?: string
  especialista?: string
  desde?: string
  hasta?: string
  solo_alertas?: boolean
  page?: number
  page_size?: number
}

export interface KpisCalidad {
  csat_atencion: number | null
  csat_plataforma: number | null
  encuestas_enviadas: number
  encuestas_respondidas: number
  tasa_respuesta_pct: number
  alertas_calidad: number
}

export interface FilaPorEspecialidad {
  especialista__especialidad__nombre: string
  enviadas: number
  respondidas: number
  prom_atencion: number | null
  prom_plataforma: number | null
  alertas: number
}

export interface FilaPorEspecialista {
  especialista_id: string
  especialista__persona__nombres: string
  especialista__persona__apellidos: string
  enviadas: number
  respondidas: number
  prom_atencion: number | null
  prom_plataforma: number | null
  alertas: number
}

export interface ComentarioCalidad {
  id_encuesta: string
  fecha_respuesta: string
  especialidad: string
  especialista: string
  puntuacion_atencion: number
  puntuacion_plataforma: number
  comentario: string
  alerta_calidad: boolean
}

export interface MetricasCalidad {
  kpis: KpisCalidad
  por_especialidad: FilaPorEspecialidad[]
  por_especialista: FilaPorEspecialista[]
  comentarios: {
    total: number
    page: number
    page_size: number
    resultados: ComentarioCalidad[]
  }
}

export interface UsuarioTele {
  rol: string | null
  nivel: number | null
  personaId: string | null
}

export interface ResumenTeleconsulta {
  id_cita: string
  codigo_cita: string
  estado_cita: string
  modalidad: string
  fecha: string | null
  hora_inicio: string | null
  paciente: string
  especialista: string
}

export interface ListaPaginada<T> {
  count: number
  results: T[]
}

export interface FiltrosTeleconsultas {
  estado?: string
  page?: number
}

export interface OpcionCatalogo {
  id: string
  nombre: string
}
