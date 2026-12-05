export type EstadoOperativo = 'Activo' | 'Reingreso' | 'Inactivo'
export type Genero = 'Masculino' | 'Femenino' | 'Otro'
export type Clasificacion = 'ROJO' | 'AMARILLO' | 'VERDE'
export type Vinculo = 'PADRE' | 'MADRE' | 'TUTOR_LEGAL'
export type TipoDocumento = 'DNI' | 'CE' | 'PASAPORTE'
export type TipoConsentimiento = 'GENERAL' | 'TELECONSULTA' | 'TERAPIA'
export type Etiqueta = 'TEA' | 'TDAH' | 'COMPLEJO'
export type TabPaciente = 'apoderados' | 'pretriaje' | 'consentimiento'

export interface Pagina<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface Apoderado {
  id_apoderado: string
  tipo_documento: TipoDocumento
  nro_documento: string
  nombres: string
  apellidos: string
  fecha_nacimiento: string | null
  telefono: string
  correo: string
  vinculo_parentesco: Vinculo
  ocupacion: string
  contacto_emergencia: string
  estado: 'Activo' | 'Inactivo'
}

export interface Paciente {
  id_paciente: string
  codigo_paciente: string
  nombres: string
  apellidos: string
  nro_documento: string
  genero: Genero | ''
  fecha_nacimiento: string
  edad_anios: number | null
  edad_meses: number | null
  edad_calculada: string
  telefono_principal: string
  telefono_secundario: string
  correo: string
  direccion: string
  es_tea: boolean
  es_tdah: boolean
  caso_psicologico_complejo: boolean
  estado_operativo: EstadoOperativo
  comorbilidades: string
  tipo_sangre: string
  alergias_cronicas: string
  antecedentes_perinatales: string
  colegio_grado: string
  apoderado: Apoderado | null
  alerta_roja: boolean
}

export interface Pretriaje {
  id_pretriaje: string
  id_paciente: string
  id_apoderado: string
  peso_kg: string | null
  talla_cm: string | null
  imc: string | null
  temperatura_c: string | null
  presion_arterial: string
  frecuencia_cardiaca: number | null
  saturacion_o2: number | null
  clasificacion_urgencia: Clasificacion
  alerta_roja: boolean
  condiciones_riesgo: string[]
  condiciones_criticas: string[]
  antecedentes: string
  observaciones: string
  fecha_registro: string
  usuario_responsable: string | null
}

export interface EventoAuditoria {
  operacion: string
  usuario: string | null
  timestamp_utc: string
}

export interface PretriajeAuditado extends Pretriaje {
  auditoria: {
    id_pretriaje: string
    usuario_responsable: string | null
    fecha_registro: string
    historial: EventoAuditoria[]
  }
}

export interface Consentimiento {
  id_consentimiento: string
  id_paciente: string
  id_apoderado: string
  tipo_consentimiento: TipoConsentimiento
  version: string
  numero_version: number
  firmado: boolean
  fecha_firma: string | null
  vigente: boolean
  hash_integridad: string
  mime_type: string
  tamano_bytes: number
  url_documento: string | null
  usuario_responsable: string | null
}

export type RequisitoClave =
  | 'paciente_activo'
  | 'apoderado_vinculado'
  | 'pretriaje_registrado'
  | 'consentimiento_vigente'

export interface Requisito {
  cumple: boolean
  detalle: string
}

export interface Semaforo {
  id_paciente: string
  estado_operativo: EstadoOperativo
  habilitado_citas: boolean
  habilitado_historia_clinica: boolean
  alerta_roja: boolean
  modalidades_permitidas: string[]
  requisitos: Record<RequisitoClave, Requisito>
  bloqueos: { requisito: RequisitoClave; motivo: string }[]
}

export interface Campana {
  id_campana: string
  nombre: string
  descripcion: string
  especialidad_objetivo: string
  fecha_inicio: string
  fecha_fin: string
  descuento_porcentaje: string
  cupos_totales: number
  activo: boolean
}

// ───────── Payloads ─────────
export interface PacientePayload {
  nombres: string
  apellidos: string
  nro_documento: string
  genero: Genero | ''
  fecha_nacimiento: string
  telefono_principal: string
  telefono_secundario: string
  correo: string
  es_tea: boolean
  es_tdah: boolean
  caso_psicologico_complejo: boolean
  comorbilidades: string
  estado_operativo?: EstadoOperativo
}

export interface ApoderadoPayload {
  tipo_documento?: TipoDocumento
  nro_documento?: string
  nombres: string
  apellidos: string
  fecha_nacimiento?: string
  telefono: string
  correo: string
  vinculo_parentesco: Vinculo
  ocupacion: string
  contacto_emergencia: string
}

export interface PretriajePayload {
  peso_kg: string | null
  talla_cm: string | null
  presion_arterial: string
  frecuencia_cardiaca: number | null
  antecedentes: string
  observaciones: string
  temperatura_c?: string | null
  saturacion_o2?: number | null
  condiciones_riesgo?: string[]
  nivel_riesgo?: Clasificacion
}

export interface CampanaPayload {
  nombre: string
  descripcion: string
  especialidad_objetivo: string
  fecha_inicio: string
  fecha_fin: string
  descuento_porcentaje: string
  cupos_totales: number
  activo: boolean
}

export interface FiltrosPacientes {
  search?: string
  estado?: EstadoOperativo | ''
  etiqueta?: Etiqueta | ''
  page?: number
}

export type FiltroCampanas = '' | 'vigente' | 'activo' | 'inactivo'
