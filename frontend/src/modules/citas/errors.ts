import { isAxiosError } from 'axios'

export interface ErrorCitas {
  status: number | null
  codigo: string | null
  titulo: string
  detalles: string[]
  /** 409: el estado compartido cambió (slot tomado, lock ajeno, transición inválida...). */
  esConcurrencia: boolean
}

const MENSAJES: Record<string, string> = {
  // Precondiciones PKG-01 / ILA-0017
  PACIENTE_NO_HABILITADO: 'El paciente no está en estado Activo o Reingreso.',
  SIN_APODERADO: 'El menor no tiene un apoderado legal activo vinculado.',
  SIN_CONSENTIMIENTO: 'Falta el consentimiento informado firmado y vigente.',
  SIN_PRETRIAJE: 'El paciente no tiene un pre-triaje clínico vigente.',
  ALERTA_ROJA_MODALIDAD: 'Pre-triaje en Alerta Roja: la atención debe ser PRESENCIAL.',
  DOMICILIO_SIN_DIRECCION: 'La dirección de domicilio es obligatoria.',
  DOMICILIO_SIN_COBERTURA: 'La dirección está fuera de los distritos con cobertura domiciliaria.',
  SIN_RESPALDO_FINANCIERO: 'No hay un paquete con sesiones disponibles ni un pago validado.',
  PAGO_NO_VALIDADO: 'El pago indicado no está validado o ya fue utilizado.',
  ESPECIALISTA_INACTIVO: 'El especialista no está activo.',
  // Concurrencia
  HORARIO_PASADO: 'La franja seleccionada ya pasó.',
  HORARIO_NO_DISPONIBLE: 'La franja ya no está disponible: otra persona la tomó. Elija otra.',
  HORARIO_OCUPADO: 'La franja acaba de ser reservada por otra persona. Elija otra.',
  HORARIO_LOCK_AJENO: 'Otra persona está reservando esta franja en este momento. Elija otra.',
  HORARIO_BLOQUEADO: 'La franja está siendo modificada por otra operación. Reintente en unos segundos.',
  CITA_BLOQUEADA: 'La cita está siendo modificada por otra operación. Reintente en unos segundos.',
  CITA_MODIFICADA: 'La cita cambió mientras la editaba. Recargue la agenda.',
  PAQUETE_AGOTADO: 'El paquete se quedó sin sesiones disponibles.',
  PAGO_NO_DISPONIBLE: 'El pago ya fue utilizado o dejó de estar validado.',
  // Máquina de estados / reprogramación
  TRANSICION_INVALIDA: 'Esa transición de estado no está permitida para la cita.',
  MOTIVO_OBLIGATORIO: 'El motivo es obligatorio para esta acción.',
  NO_ASISTIO_PREMATURO: 'No se puede marcar inasistencia antes de la hora de la cita.',
  USAR_REPROGRAMAR: 'Para reprogramar use la acción Reprogramar (requiere una franja nueva).',
  REPROGRAMACION_FUERA_DE_VENTANA:
    'Faltan menos de 24 horas: solo se admite caso fortuito registrado antes de las 08:00 a. m. del día de la cita.',
  MOTIVO_EXCEPCION_CORTO: 'La excepción de caso fortuito exige un motivo de al menos 15 caracteres.',
  CITA_YA_INICIADA: 'La cita ya inició o ya pasó.',
  MISMO_HORARIO: 'La nueva franja debe ser distinta a la actual.',
  ESPECIALIDAD_DISTINTA: 'La nueva franja debe pertenecer a la misma especialidad.',
  // Horarios / especialistas
  HORARIO_SOLAPADO: 'Hay franjas que se solapan con horarios existentes. No se generó nada.',
  LOTE_VACIO: 'El rango y los días indicados no generan ninguna franja.',
  LOTE_EXCEDE_MAXIMO: 'El lote genera demasiadas franjas. Reduzca el rango.',
  LOTE_EN_CURSO: 'Hay otra generación de horarios en curso para este especialista.',
  HORARIO_NO_LIBRE: 'Solo se puede bloquear o eliminar una franja LIBRE. Cancele o reprograme la cita asociada.',
  HORARIO_NO_BLOQUEADO: 'La franja no está bloqueada.',
  ESPECIALISTA_CON_CITAS: 'El especialista tiene citas vigentes: cancélelas o reprográmelas antes de la baja.',
  PERSONA_DUPLICADA: 'Ya existe una persona con ese documento.',
  ESPECIALISTA_DUPLICADO: 'Esa persona ya es especialista.',
  // Infraestructura
  REDIS_NO_DISPONIBLE: 'El servicio de bloqueo de franjas no está disponible. Intente más tarde.',
  PKG05_NO_CONFIGURADO: 'El módulo de pagos y paquetes aún no está configurado.',
  PKG05_NO_DISPONIBLE: 'El módulo de pagos y paquetes no está disponible.',
}

function aplanar(valor: unknown, prefijo = ''): string[] {
  if (typeof valor === 'string') return [prefijo ? `${prefijo}: ${valor}` : valor]
  if (Array.isArray(valor)) return valor.flatMap((v) => aplanar(v, prefijo))
  if (valor && typeof valor === 'object') {
    return Object.entries(valor as Record<string, unknown>).flatMap(([k, v]) =>
      aplanar(v, prefijo ? `${prefijo}.${k}` : k),
    )
  }
  return []
}

export function interpretarError(error: unknown): ErrorCitas {
  if (!isAxiosError(error)) {
    return {
      status: null,
      codigo: null,
      titulo: 'No se pudo completar la operación.',
      detalles: [],
      esConcurrencia: false,
    }
  }
  if (!error.response) {
    return {
      status: null,
      codigo: 'SIN_CONEXION',
      titulo: 'Sin conexión con el servidor. Verifique su red e inténtelo de nuevo.',
      detalles: [],
      esConcurrencia: false,
    }
  }

  const { status, data } = error.response
  const cuerpo = (data && typeof data === 'object' ? data : {}) as Record<string, unknown>
  const esConcurrencia = status === 409

  // Errores de negocio del backend: { codigo, detalle, fallos?, conflictos? }
  if (typeof cuerpo.codigo === 'string') {
    const codigo = cuerpo.codigo
    const detalle = typeof cuerpo.detalle === 'string' ? cuerpo.detalle : ''
    const titulo = MENSAJES[codigo] ?? (detalle || 'No se pudo completar la operación.')
    const detalles = [
      ...(detalle && MENSAJES[codigo] && detalle !== titulo ? [detalle] : []),
      ...aplanar(cuerpo.fallos),
      ...aplanar(cuerpo.conflictos),
    ]
    return { status, codigo, titulo, detalles, esConcurrencia }
  }

  if (status === 401) {
    return { status, codigo: null, titulo: 'Su sesión expiró. Inicie sesión de nuevo.', detalles: [], esConcurrencia }
  }
  if (status === 403) {
    return {
      status,
      codigo: null,
      titulo: 'No tiene permisos para realizar esta acción.',
      detalles: [],
      esConcurrencia,
    }
  }
  if (status === 404) {
    return {
      status,
      codigo: null,
      titulo: 'El registro no existe o no está dentro de su alcance.',
      detalles: [],
      esConcurrencia,
    }
  }
  if (status >= 500) {
    return {
      status,
      codigo: null,
      titulo: 'Error interno del servidor. Inténtelo de nuevo en unos minutos.',
      detalles: [],
      esConcurrencia,
    }
  }
  if (typeof cuerpo.detail === 'string') {
    return { status, codigo: null, titulo: cuerpo.detail, detalles: [], esConcurrencia }
  }
  return {
    status,
    codigo: null,
    titulo: 'Revise los datos ingresados.',
    detalles: aplanar(cuerpo),
    esConcurrencia,
  }
}