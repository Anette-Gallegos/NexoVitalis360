import { z } from 'zod'

export const DIAS_SEMANA = ['LUN', 'MAR', 'MIE', 'JUE', 'VIE', 'SAB', 'DOM'] as const
export const AREAS_CLINICAS = ['MEDICINA', 'PSICOLOGIA', 'NUTRICION', 'LENGUAJE', 'ESTIMULACION'] as const
const HORA_RE = /^\d{2}:\d{2}$/
const FECHA_RE = /^\d{4}-\d{2}-\d{2}$/

// ───────── Reserva (MDL_RESERVAR_CITA_001) ─────────
export const reservaSchema = z
  .object({
    id_paciente: z.string().uuid('Seleccione un paciente'),
    id_especialidad: z.string().uuid('Seleccione una especialidad'),
    id_especialista: z.string().uuid('Seleccione un especialista'),
    modalidad: z.enum(['PRESENCIAL', 'VIRTUAL', 'DOMICILIO']),
    direccion_domicilio: z.string(),
    motivo_consulta: z.string().trim().min(5, 'Describa el motivo (mínimo 5 caracteres)'),
  })
  .superRefine((v, ctx) => {
    if (v.modalidad === 'DOMICILIO' && v.direccion_domicilio.trim().length < 5) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['direccion_domicilio'],
        message: 'La dirección es obligatoria para atención a domicilio',
      })
    }
  })
export type ReservaForm = z.infer<typeof reservaSchema>

// ───────── Cambio de estado / reprogramación (validación manual) ─────────
export const motivoSchema = (obligatorio: boolean, min = 3) =>
  obligatorio
    ? z.string().trim().min(min, `El motivo debe tener al menos ${min} caracteres`)
    : z.string().trim()

export const reprogramarSchema = (minMotivo: number) =>
  z.object({
    id_nuevo_horario: z.string().uuid('Seleccione una nueva franja'),
    motivo_cambio: z.string().trim().min(minMotivo, `El motivo debe tener al menos ${minMotivo} caracteres`),
  })

// ───────── Validadores reutilizables ─────────
/** Devuelve el mensaje de error, o null si el documento es válido para su tipo. */
export function validarDocumento(tipo: string, valor: string): string | null {
  if (!valor) return 'Ingrese el número de documento'
  if (tipo === 'DNI') {
    return /^\d{8}$/.test(valor) ? null : 'El DNI debe tener exactamente 8 dígitos numéricos'
  }
  if (tipo === 'CE') {
    return /^[A-Za-z0-9]{9,12}$/.test(valor)
      ? null
      : 'El carné de extranjería debe tener de 9 a 12 caracteres alfanuméricos'
  }
  return /^[A-Za-z0-9]{6,12}$/.test(valor) ? null : 'El pasaporte debe tener de 6 a 12 caracteres alfanuméricos'
}

/** Número > 0 con hasta 2 decimales (punto decimal) y, opcionalmente, un máximo. */
function validarDecimalPositivo(valor: string, articulo: 'La' | 'El', nombre: string, max?: number): string | null {
  if (!valor) return `Ingrese ${articulo.toLowerCase()} ${nombre}`
  if (!/^\d+(\.\d{1,2})?$/.test(valor)) {
    return `${articulo} ${nombre} debe ser un número válido (use punto y hasta 2 decimales)`
  }
  const n = Number(valor)
  if (!(n > 0)) return `${articulo} ${nombre} debe ser mayor que 0`
  if (max !== undefined && n > max) return `${articulo} ${nombre} no puede superar ${max}`
  return null
}

// ───────── Especialista (GUI-0009) ─────────
export const especialistaSchema = (modo: 'crear' | 'editar') =>
  z
    .object({
      tipo_documento: z.enum(['DNI', 'CE', 'PASAPORTE']),
      nro_documento: z.string().trim(),
      nombres: z.string().trim().max(150, 'Máximo 150 caracteres'),
      apellidos: z.string().trim().max(150, 'Máximo 150 caracteres'),
      email: z.string().trim().max(254, 'Máximo 254 caracteres'),
      telefono: z.string().trim().max(30, 'Máximo 30 caracteres'),
      id_especialidad: z.string().uuid('Seleccione una especialidad'),
      nro_colegiatura_cmp: z.string().trim().max(20, 'Máximo 20 caracteres'), // opcional
      rne_subespecialidad: z.string().trim().max(20, 'Máximo 20 caracteres'), // opcional
      tarifa_base_consulta: z.string().trim(),
      porcentaje_honorario: z.string().trim(),
      activo: z.boolean(),
    })
    .superRefine((v, ctx) => {
      const agregar = (path: string, message: string) =>
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: [path], message })

      if (modo === 'crear') {
        const doc = validarDocumento(v.tipo_documento, v.nro_documento)
        if (doc) agregar('nro_documento', doc)
        if (!v.nombres) agregar('nombres', 'Ingrese los nombres')
        if (!v.apellidos) agregar('apellidos', 'Ingrese los apellidos')

        if (!v.email) agregar('email', 'Ingrese el correo')
        else if (!z.string().email().safeParse(v.email).success) agregar('email', 'Ingrese un correo válido')

        const digitos = v.telefono.replace(/\D/g, '')
        if (!v.telefono) agregar('telefono', 'Ingrese el teléfono')
        else if (!/^[+\d\s()-]+$/.test(v.telefono) || digitos.length < 7 || digitos.length > 15) {
          agregar('telefono', 'Teléfono inválido (7 a 15 dígitos)')
        }
      }

      const tarifa = validarDecimalPositivo(v.tarifa_base_consulta, 'La', 'tarifa')
      if (tarifa) agregar('tarifa_base_consulta', tarifa)
      const honorario = validarDecimalPositivo(v.porcentaje_honorario, 'El', 'porcentaje', 100)
      if (honorario) agregar('porcentaje_honorario', honorario)
    })
export type EspecialistaForm = z.infer<ReturnType<typeof especialistaSchema>>

// ───────── Especialidad ─────────
export const especialidadSchema = z.object({
  nombre: z.string().trim().min(3, 'El nombre debe tener al menos 3 caracteres').max(100, 'Máximo 100 caracteres'),
  area_clinica: z.enum(AREAS_CLINICAS, { errorMap: () => ({ message: 'Seleccione un área clínica' }) }),
  duracion_default_min: z
    .number({ invalid_type_error: 'Indique la duración' })
    .int('Debe ser un número entero')
    .min(10, 'Mínimo 10 minutos')
    .max(240, 'Máximo 240 minutos'),
})
export type EspecialidadForm = z.infer<typeof especialidadSchema>

// ───────── Generador de horarios (MDL_GENERAR_HORARIOS_001) ─────────
export const generarLoteSchema = z
  .object({
    id_especialista: z.string().uuid('Seleccione un especialista'),
    fecha_inicio: z.string().regex(FECHA_RE, 'Fecha inválida'),
    fecha_fin: z.string().regex(FECHA_RE, 'Fecha inválida'),
    dias_semana: z.array(z.enum(DIAS_SEMANA)).min(1, 'Seleccione al menos un día'),
    hora_inicio_jornada: z.string().regex(HORA_RE, 'Hora inválida'),
    hora_fin_jornada: z.string().regex(HORA_RE, 'Hora inválida'),
    duracion_bloque_min: z.number({ invalid_type_error: 'Indique la duración' }).int().min(10).max(240),
    consultorio_ubicacion: z.string().trim().max(150),
  })
  .superRefine((v, ctx) => {
    if (v.fecha_fin < v.fecha_inicio) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['fecha_fin'], message: 'Debe ser igual o posterior al inicio' })
    } else {
      const dias =
        (new Date(`${v.fecha_fin}T00:00:00Z`).getTime() - new Date(`${v.fecha_inicio}T00:00:00Z`).getTime()) / 86_400_000
      if (dias > 366) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['fecha_fin'], message: 'El rango máximo es de 366 días' })
      }
    }
    if (v.hora_fin_jornada <= v.hora_inicio_jornada) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['hora_fin_jornada'],
        message: 'Debe ser posterior a la hora de inicio',
      })
    }
  })
export type GenerarLoteForm = z.infer<typeof generarLoteSchema>