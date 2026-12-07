// Tipos alineados con apps/historia_clinica/serializers.py y services.py

export type AreaClinica = 'MEDICINA' | 'PSICOLOGIA' | 'NUTRICION' | 'LENGUAJE' | 'ESTIMULACION'
export type ModoContenido = 'COMPLETO' | 'RESUMEN_EJECUTIVO' | 'SOLO_METADATOS'
export type TipoDiagnostico = 'PRESUNTIVO' | 'DEFINITIVO' | 'REPETIDO'
export type SistemaCodificacion = 'CIE10' | 'DSM5'
export type TipoDocumento = 'LABORATORIO' | 'IMAGEN' | 'INFORME_ESCOLAR' | 'INFORME_TERAPIA'
export type Urgencia = 'RUTINA' | 'PRIORITARIA'
export type EstadoDerivacion = 'PENDIENTE' | 'VALIDADA' | 'ATENDIDA' | 'RECHAZADA'

export interface Paginado<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface EspecialidadRef {
  id_especialidad: string
  nombre: string
  area_clinica: AreaClinica
}

export interface Diagnostico {
  id_diagnostico: string
  codigo_cie10: string
  descripcion_cie10: string
  tipo_diagnostico: TipoDiagnostico
  sistema_codificacion: SistemaCodificacion
}

export type DatosEstructurados = Record<string, string | number | boolean>

export interface Evolucion {
  id_evolucion: string
  id_historia: string
  id_paciente: string
  id_cita: string
  codigo_cita: string
  fecha_atencion: string // YYYY-MM-DD (fecha civil de Lima)
  id_especialista: string
  especialista: string
  especialidad: EspecialidadRef
  id_evolucion_origen: string | null
  nro_sesion_consecutivo: number
  estado: 'BORRADOR' | 'CERRADA'
  firmado_cerrado: boolean
  fecha_cierre: string | null
  fecha_registro: string
  editable: boolean
  ventana_edicion_vence: string
  contenido: ModoContenido
  // Ausentes cuando el rol solo ve resumen ejecutivo o metadatos
  anamnesis?: string
  examen_fisico_mental?: string
  plan_terapeutico?: string
  datos_estructurados?: DatosEstructurados
  notas_libres?: string
  diagnosticos?: Diagnostico[]
}

export interface Expediente {
  contenido: ModoContenido
  tiene_historia: boolean
  fecha_apertura: string | null
  cabecera: {
    id_paciente: string
    codigo_paciente: string
    nombre_completo: string
    tipo_documento: string
    nro_documento: string
    edad: string
    caso_psicologico_complejo: boolean
    nro_expediente_clinico: string | null
    tipo_sangre?: string
    alergias_cronicas?: string
  }
  alerta_roja: {
    activa: boolean
    clasificacion_urgencia?: string
    fecha_registro?: string
    signos_vitales?: {
      peso_kg: string | number | null
      talla_cm: string | number | null
      temperatura_c: string | number | null
      presion_arterial: string
      frecuencia_cardiaca: number | null
      saturacion_o2: number | null
    }
  }
  resumen_basal: string | null
  conteos: {
    evoluciones: number
    borradores: number
    cerradas: number
    recetas: number
    derivaciones_pendientes: number
    documentos?: number
  }
}

export interface Medicamento {
  nombre_generico: string
  concentracion: string
  forma_farmaceutica: string
  dosis: string
  frecuencia: string
  duracion_dias: number
  via_administracion: string
}

export interface Receta {
  id_receta: string
  id_evolucion: string
  id_paciente: string
  fecha_emision: string
  anulada: boolean
  firma_digital_hash: string
  contenido: ModoContenido
  medicamentos_posologia?: Medicamento[]
  indicaciones_generales?: string
  motivo_anulacion?: string
}

export interface DocumentoComp {
  id_documento: string
  id_historia: string
  id_evolucion: string | null
  tipo_documento: TipoDocumento
  titulo: string
  mime_type: string
  tamano_bytes: number
  hash_integridad: string
  fecha_subida: string
}

export interface Derivacion {
  id_derivacion: string
  id_evolucion: string
  id_paciente: string
  paciente: string
  especialista_origen: string
  especialidad_destino: EspecialidadRef
  motivo_derivacion?: string // oculto para Secretaria
  urgencia: Urgencia
  estado_validacion: EstadoDerivacion
  fecha_derivacion: string
  id_cita_atencion: string | null
  motivo_rechazo?: string
  fecha_resolucion: string | null
}

export interface ResultadoCie10 {
  codigo: string
  descripcion: string
  sistema: SistemaCodificacion
}

// ── Vistas normalizadas de endpoints de otros paquetes (PKG-01 / PKG-02) ──
export interface PacienteResumen {
  id_paciente: string
  nombre_completo: string
  nro_documento: string
  codigo_paciente: string
  edad: string
}

export interface CitaResumen {
  id_cita: string
  codigo_cita: string
  estado_cita: string
  fecha: string | null
}

export interface FiltrosEvolucion {
  especialidad?: string
  especialista?: string
  estado?: '' | 'borrador' | 'cerrada'
  nro_sesion?: string
  cie10?: string
}

export interface CuerpoEdicionEvolucion {
  anamnesis?: string
  examen_fisico_mental?: string
  plan_terapeutico?: string
  notas_libres?: string
  datos_estructurados?: DatosEstructurados
}

export interface CuerpoDiagnostico {
  codigo_cie10: string
  descripcion_cie10: string
  tipo_diagnostico: TipoDiagnostico
  sistema_codificacion: SistemaCodificacion
}

export interface CuerpoReceta {
  medicamentos_posologia: Medicamento[]
  indicaciones_generales: string
}

export interface CuerpoDerivacion {
  id_evolucion: string
  id_especialidad_destino: string
  urgencia: Urgencia
  motivo_derivacion: string
}

export interface CuerpoEstadoDerivacion {
  estado_validacion: EstadoDerivacion
  motivo?: string
  id_cita?: string | null
}
