import { z } from 'zod'

export const schemaRegenerar = z.object({
  motivo: z
    .string({ required_error: 'Indique el motivo de la contingencia.' })
    .trim()
    .min(10, 'Describa el motivo (mínimo 10 caracteres).')
    .max(500, 'Máximo 500 caracteres.'),
})
export type DatosRegenerar = z.infer<typeof schemaRegenerar>

const puntuacion = (mensaje: string) =>
  z.number({ required_error: mensaje, invalid_type_error: mensaje }).int(mensaje).min(1, mensaje).max(5, mensaje)

export const schemaEncuesta = z.object({
  puntuacion_atencion: puntuacion('Seleccione una calificación de 1 a 5 estrellas.'),
  puntuacion_plataforma: puntuacion('Seleccione una calificación de 1 a 5 estrellas.'),
  comentario: z.string().trim().max(1000, 'El comentario admite como máximo 1000 caracteres.'),
})
export type DatosEncuesta = z.infer<typeof schemaEncuesta>

const fechaIso = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Fecha inválida.').or(z.literal(''))

export const schemaFiltrosCalidad = z
  .object({
    desde: fechaIso.optional(),
    hasta: fechaIso.optional(),
    especialidad: z.string().optional(),
    especialista: z.string().optional(),
    solo_alertas: z.boolean().optional(),
  })
  .refine((f) => !f.desde || !f.hasta || f.desde <= f.hasta, {
    message: "'Desde' no puede ser posterior a 'Hasta'.",
    path: ['desde'],
  })
