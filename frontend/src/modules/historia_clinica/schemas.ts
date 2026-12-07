import { z } from 'zod'

export const esquemaFirmaEvolucion = z.object({
  anamnesis: z.string().trim().min(1, 'Describa el motivo actual y el relato de evolución.'),
  examen_fisico_mental: z.string().trim().min(1, 'Registre el examen físico o la evaluación conductual-mental.'),
  plan_terapeutico: z.string().trim().min(1, 'Registre los objetivos y el plan de intervención.'),
})

const req = (max: number) => z.string().trim().min(1, 'Campo obligatorio.').max(max, `Máximo ${max} caracteres.`)

export const esquemaMedicamento = z.object({
  nombre_generico: req(150),
  concentracion: req(50),
  forma_farmaceutica: req(80),
  dosis: req(100),
  frecuencia: req(100),
  duracion_dias: z
    .number({ invalid_type_error: 'Ingrese los días.' })
    .int('Debe ser entero.')
    .min(1, 'Mínimo 1 día.')
    .max(365, 'Máximo 365 días.'),
  via_administracion: req(50),
})

export const esquemaReceta = z.object({
  medicamentos: z.array(esquemaMedicamento),
  indicaciones_generales: z
    .string()
    .trim()
    .min(5, 'Indique las medidas generales y los signos de alarma (mínimo 5 caracteres).'),
})
export type FormReceta = z.infer<typeof esquemaReceta>

export const esquemaDerivacion = z.object({
  id_especialidad_destino: z.string().min(1, 'Seleccione la especialidad de destino.'),
  urgencia: z.enum(['RUTINA', 'PRIORITARIA']),
  motivo_derivacion: z.string().trim().min(10, 'Describa el motivo (mínimo 10 caracteres).'),
})
export type FormDerivacion = z.infer<typeof esquemaDerivacion>

export const esquemaDocumento = z.object({
  tipo_documento: z.enum(['LABORATORIO', 'IMAGEN', 'INFORME_ESCOLAR', 'INFORME_TERAPIA']),
  titulo: z.string().trim().min(3, 'Mínimo 3 caracteres.').max(200, 'Máximo 200 caracteres.'),
  id_evolucion: z.string().optional(),
})
export type FormDocumento = z.infer<typeof esquemaDocumento>

export const esquemaResumenBasal = z.object({
  resumen_basal: z.string().max(10000, 'Máximo 10 000 caracteres.'),
})
export type FormResumenBasal = z.infer<typeof esquemaResumenBasal>

export const TIPOS_ARCHIVO_PERMITIDOS = ['application/pdf', 'image/jpeg', 'image/png']
export const MAX_ARCHIVO_BYTES = 15 * 1024 * 1024
