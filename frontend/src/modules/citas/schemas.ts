import { z } from 'zod'

export const DIAS_SEMANA = ['LUN', 'MAR', 'MIE', 'JUE', 'VIE', 'SAB', 'DOM'] as const
const HORA_RE = /^\d{2}:\d{2}$/
const FECHA_RE = /^\d{4}-\d{2}-\d{2}$/

const decimal = (etiqueta: string, max?: number) =>
  z
    .string()
    .trim()
    .min(1, `${etiqueta} es obligatoria`)
    .refine((v) => /^\d+(\.\d{1,2})?$/.test(v), 'Use un número con hasta 2 decimales')
    .refine((v) => max === undefined || Number(v) <= max, `El máximo es ${max}`)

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

// ───────── Especialista (GUI-0009) ─────────
export const especialistaSchema = (modo: 'crear' | 'editar') =>
  z
    .object({
      tipo_documento: z.enum(['DNI', 'CE', 'PASAPORTE']),
      nro_documento: z.string().trim(),
      nombres: z.string().trim(),
      apellidos: z.string().trim(),
      email: z.string().trim().email('Correo inválido').or(z.literal('')),
      telefono: z.string().trim().max(30),
      id_especialidad: z.string().uuid('Seleccione una especialidad'),
      nro_colegiatura_cmp: z.string().trim().min(1, 'El CMP es obligatorio').max(20, 'Máximo 20 caracteres'),
      rne_subespecialidad: z.string().trim().max(20, 'Máximo 20 caracteres'),
      tarifa_base_consulta: decimal('La tarifa'),
      porcentaje_honorario: decimal('El porcentaje', 100),
      activo: z.boolean(),
    })
    .superRefine((v, ctx) => {
      if (modo !== 'crear') return
      if (v.nro_documento.length < 8) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['nro_documento'], message: 'Documento inválido (mínimo 8)' })
      }
      if (!v.nombres) ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['nombres'], message: 'Obligatorio' })
      if (!v.apellidos) ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['apellidos'], message: 'Obligatorio' })
    })
export type EspecialistaForm = z.infer<ReturnType<typeof especialistaSchema>>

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