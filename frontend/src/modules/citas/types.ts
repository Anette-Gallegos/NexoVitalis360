export type EstadoCita =
  | 'SOLICITADA'
  | 'PENDIENTE'
  | 'CONFIRMADA'
  | 'EN_ATENCION'
  | 'ATENDIDA'
  | 'CANCELADA'
  | 'REPROGRAMADA'
  | 'NO_ASISTIO'

export const ESTADOS_CITA: EstadoCita[] = [
  'SOLICITADA',
  'PENDIENTE',
  'CONFIRMADA',
  'EN_ATENCION',
  'ATENDIDA',
  'CANCELADA',
  'REPROGRAMADA',
  'NO_ASISTIO',
]

export type Modalidad = 'PRESENCIAL' | 'VIRTUAL' | 'DOMICILIO'
export const MODALIDADES: Modalidad[] = ['PRESENCIAL', 'VIRTUAL', 'DOMICILIO']

export type EstadoSlot = 'LIBRE' | 'RESERVADO_TEMP' | 'OCUPADO' | 'BLOQUEADO'
export type AreaClinica = 'MEDICINA' | 'PSICOLOGIA' | 'NUTRICION' | 'LENGUAJE' | 'ESTIMULACION'
export type TipoDocumento = 'DNI' | 'CE' | 'PASAPORTE'
export type DiaSemana = 'LUN' | 'MAR' | 'MIE' | 'JUE' | 'VIE' | 'SAB' | 'DOM'

export interface Paginado<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface UsuarioActual {
  id_usuario: string
  username: string
  email: string
  nombre_completo: string
  rol: string
  nivel_acceso: number
}

export interface Especialidad {
  id_especialidad: string
  nombre: string
  area_clinica: AreaClinica
  duracion_default_min: number
}

export interface Especialista {
  id_especialista: string
  nombre_completo: string
  id_especialidad: string
  especialidad_nombre: string
  area_clinica: AreaClinica
  nro_colegiatura_cmp: string | null
  rne_subespecialidad: string
  tarifa_base_consulta: string
  /** Solo lo devuelve el backend a roles administrativos y al propio especialista. */
  porcentaje_honorario?: string
  activo: boolean
}

export interface Horario {
  id_horario: string
  id_especialista: string
  especialista_nombre: string
  id_especialidad: string
  fecha: string // YYYY-MM-DD (hora local de Lima)
  hora_inicio: string // HH:MM:SS
  hora_fin: string
  consultorio_ubicacion: string
  estado_slot: EstadoSlot
}

export interface CitaLista {
  id_cita: string
  codigo_cita: string
  id_paciente: string
  paciente_nombre: string
  id_especialista: string
  especialista_nombre: string
  especialidad: string
  id_horario: string
  fecha: string
  hora_inicio: string
  hora_fin: string
  modalidad: Modalidad
  estado_cita: EstadoCita
  alerta_roja_activa: boolean
}

export interface HistorialCita {
  id_historial_cita: string
  estado_anterior: string
  estado_nuevo: string
  motivo_cambio: string
  usuario: string | null
  fecha_cambio: string
}

export interface EnlaceCita {
  proveedor: string
  url_enlace_meet: string
  codigo_sala: string
  pin_acceso: string
  pendiente_aprovisionamiento: boolean
}

export interface CitaDetalle extends CitaLista {
  consultorio_ubicacion: string
  direccion_domicilio: string | null
  motivo_consulta: string
  id_paquete_usado: string | null
  id_cita_origen: string | null
  elegible_liquidacion: boolean
  fecha_creacion: string
  enlace: EnlaceCita | null
  historial: HistorialCita[]
}

export interface Verificacion {
  codigo: string
  ok: boolean
  mensaje: string
}

export interface Precondiciones {
  ok: boolean
  alerta_roja: boolean
  verificaciones: Verificacion[]
}

export interface LockTemporal {
  id_horario: string
  estado_slot: EstadoSlot
  ttl_segundos: number
  expira_en: string
}

export interface PacienteOpcion {
  id_paciente: string
  nombre: string
  documento: string
}

// ───────── Payloads ─────────
export interface PayloadPrecondiciones {
  id_paciente: string
  id_horario: string
  modalidad: Modalidad
  direccion_domicilio?: string
}

export interface PayloadReserva extends PayloadPrecondiciones {
  motivo_consulta: string
  id_paquete?: string | null
  id_pago?: string | null
}

export interface PayloadReprogramar {
  id_nuevo_horario: string
  motivo_cambio: string
}

export interface PayloadGenerarLote {
  id_especialista: string
  fecha_inicio: string
  fecha_fin: string
  dias_semana: DiaSemana[]
  hora_inicio_jornada: string
  hora_fin_jornada: string
  duracion_bloque_min: number
  consultorio_ubicacion?: string
}

export interface PayloadCrearEspecialista {
  persona: {
    tipo_documento: TipoDocumento
    nro_documento: string
    nombres: string
    apellidos: string
    email?: string
    telefono?: string
  }
  id_especialidad: string
  nro_colegiatura_cmp?: string
  rne_subespecialidad?: string
  tarifa_base_consulta: string
  porcentaje_honorario: string
}

export interface PayloadActualizarEspecialista {
  id_especialidad?: string
  nro_colegiatura_cmp?: string
  rne_subespecialidad?: string
  tarifa_base_consulta?: string
  porcentaje_honorario?: string
  activo?: boolean
}

export interface PayloadCrearEspecialidad {
  nombre: string
  area_clinica: AreaClinica
  duracion_default_min: number
}

// ───────── Filtros ─────────
export interface FiltrosCitas {
  fecha_desde?: string
  fecha_hasta?: string
  especialista_id?: string
  especialidad_id?: string
  paciente_id?: string
  estado?: string
  modalidad?: string
  alerta_roja?: boolean
  page?: number
}

export interface FiltrosHorarios {
  especialista_id?: string
  especialidad_id?: string
  fecha_desde?: string
  fecha_hasta?: string
  solo_libres?: boolean
  page_size?: number
}

export interface FiltrosEspecialistas {
  especialidad_id?: string
  activo?: boolean
}