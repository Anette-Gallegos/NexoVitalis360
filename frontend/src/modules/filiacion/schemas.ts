import { z } from 'zod'
import { calcularEdad } from './utils'

const hoy = () => new Date()

// ───────── Helpers ─────────
const reqTexto = (max: number, etiqueta = 'Campo') =>
  z.string().trim().min(1, `${etiqueta} obligatorio`).max(max, `Máximo ${max} caracteres`)

const TELEFONO = /^[0-9+()\s-]{6,30}$/
const telefonoReq = z.string().trim().regex(TELEFONO, 'Teléfono inválido (6 a 30 dígitos)')
const telefonoOpc = z
  .string()
  .trim()
  .refine((v) => v === '' || TELEFONO.test(v), 'Teléfono inválido (6 a 30 dígitos)')
const correoOpc = z
  .string()
  .trim()
  .refine((v) => v === '' || z.string().email().safeParse(v).success, 'Correo electrónico inválido')

function validarNumero(v: string, min: number, max: number, decimales: number): boolean {
  if (v === '') return true
  const norm = v.replace(',', '.')
  if (!/^\d+(\.\d+)?$/.test(norm)) return false
  if ((norm.split('.')[1]?.length ?? 0) > decimales) return false
  const n = Number(norm)
  return n >= min && n <= max
}

const numeroOpcional = (min: number, max: number, decimales: number, mensaje: string) =>
  z
    .string()
    .trim()
    .refine((v) => validarNumero(v, min, max, decimales), mensaje)

// ───────── Paciente (MOD_CREAR_PACIENTE_001) ─────────
export const pacienteSchema = z.object({
  nombres: reqTexto(150, 'Los nombres son'),
  apellidos: reqTexto(150, 'Los apellidos son'),
  nro_documento: z.string().trim().regex(/^\d{8}$/, 'El DNI debe tener exactamente 8 dígitos'),
  genero: z.enum(['', 'Masculino', 'Femenino', 'Otro']),
  fecha_nacimiento: z
    .string()
    .min(1, 'La fecha de nacimiento es obligatoria')
    .superRefine((v, ctx) => {
      const edad = calcularEdad(v, hoy())
      if (!edad) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, message: 'Fecha inválida o futura' })
      } else if (edad.anios >= 18) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, message: 'El paciente debe ser menor de 18 años' })
      }
    }),
  telefono_principal: telefonoReq,
  telefono_secundario: telefonoOpc,
  correo: correoOpc,
  es_tea: z.boolean(),
  es_tdah: z.boolean(),
  caso_psicologico_complejo: z.enum(['SI', 'NO']),
  estado_operativo: z.enum(['Activo', 'Reingreso', 'Inactivo']),
  comorbilidades: z.string().max(2000, 'Máximo 2000 caracteres'),
})
export type PacienteForm = z.infer<typeof pacienteSchema>

// ───────── Apoderado ─────────
export const apoderadoSchema = z
  .object({
    tipo_documento: z.enum(['DNI', 'CE', 'PASAPORTE']),
    nro_documento: z.string().trim().min(1, 'El documento es obligatorio').max(12),
    nombres: reqTexto(150, 'Los nombres son'),
    apellidos: reqTexto(150, 'Los apellidos son'),
    fecha_nacimiento: z.string().refine((v) => {
      if (v === '') return true
      const edad = calcularEdad(v, hoy())
      return !!edad && edad.anios >= 18
    }, 'Fecha inválida: el apoderado debe ser mayor de edad'),
    telefono: telefonoReq,
    correo: correoOpc,
    vinculo_parentesco: z.enum(['PADRE', 'MADRE', 'TUTOR_LEGAL']),
    ocupacion: z.string().trim().max(150),
    contacto_emergencia: z.string().trim().max(150),
  })
  .superRefine((v, ctx) => {
    if (v.tipo_documento === 'DNI' && !/^\d{8}$/.test(v.nro_documento)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['nro_documento'],
        message: 'El DNI debe tener exactamente 8 dígitos',
      })
    } else if (v.tipo_documento !== 'DNI' && !/^[A-Za-z0-9]{5,12}$/.test(v.nro_documento)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['nro_documento'],
        message: 'Documento inválido (5 a 12 caracteres alfanuméricos)',
      })
    }
  })
export type ApoderadoForm = z.infer<typeof apoderadoSchema>

// ───────── Pre-triaje (MDL_TRIAJE_001) ─────────
export const pretriajeSchema = z
  .object({
    temperatura_c: numeroOpcional(30, 45, 1, 'Temperatura entre 30 y 45 °C (1 decimal)'),
    presion_arterial: z
      .string()
      .trim()
      .refine((v) => v === '' || /^\d{2,3}\/\d{2,3}$/.test(v), 'Formato requerido: SYS/DIA (ej. 110/70)'),
    frecuencia_cardiaca: numeroOpcional(20, 300, 0, 'Frecuencia cardíaca entre 20 y 300 lpm'),
    saturacion_o2: numeroOpcional(0, 100, 0, 'Saturación O₂ entre 0 y 100 %'),
    peso_kg: numeroOpcional(0.5, 200, 2, 'Peso entre 0.5 y 200 kg (2 decimales)'),
    talla_cm: numeroOpcional(20, 220, 2, 'Talla entre 20 y 220 cm (2 decimales)'),
    nivel_riesgo: z.enum(['', 'VERDE', 'AMARILLO', 'ROJO']).optional(),
    condiciones_riesgo: z.array(z.string()),
    antecedentes: z.string().max(4000, 'Máximo 4000 caracteres'),
    observaciones: z.string().max(4000, 'Máximo 4000 caracteres'),
  })
  .superRefine((v, ctx) => {
    if (v.presion_arterial) {
      const [sys, dia] = v.presion_arterial.split('/').map(Number)
      if (sys <= dia) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['presion_arterial'],
          message: 'La sistólica debe ser mayor que la diastólica',
        })
      }
    }
  })
export type PretriajeForm = z.infer<typeof pretriajeSchema>

// ───────── Consentimiento firmado ─────────
export const MAX_BYTES_CONSENTIMIENTO = 10 * 1024 * 1024

export const consentimientoSchema = z.object({
  tipo_consentimiento: z.enum(['GENERAL', 'TELECONSULTA', 'TERAPIA']),
  archivo: z
    .instanceof(File, { message: 'Seleccione el documento firmado' })
    .refine((f) => f.size > 0, 'El archivo está vacío')
    .refine((f) => f.size <= MAX_BYTES_CONSENTIMIENTO, 'El archivo excede el máximo de 10 MB')
    .refine((f) => /\.(pdf|jpe?g|png)$/i.test(f.name), 'Formato no permitido: use PDF, JPG o PNG'),
})
export type ConsentimientoForm = z.infer<typeof consentimientoSchema>

// ───────── Campaña de salud ─────────
export const campanaSchema = z
  .object({
    nombre: reqTexto(200, 'El nombre es'),
    descripcion: z.string().max(2000, 'Máximo 2000 caracteres'),
    especialidad_objetivo: z.string().trim().max(100),
    fecha_inicio: z.string().min(1, 'La fecha de inicio es obligatoria'),
    fecha_fin: z.string().min(1, 'La fecha de fin es obligatoria'),
    descuento_porcentaje: z
      .string()
      .trim()
      .min(1, 'El descuento es obligatorio')
      .refine((v) => validarNumero(v, 0, 100, 2), 'Descuento entre 0 y 100 (2 decimales)'),
    cupos_totales: z
      .string()
      .trim()
      .refine((v) => /^\d{1,6}$/.test(v), 'Cupos: entero mayor o igual a 0'),
    activo: z.boolean(),
  })
  .superRefine((v, ctx) => {
    if (v.fecha_inicio && v.fecha_fin && v.fecha_fin < v.fecha_inicio) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['fecha_fin'],
        message: 'No puede ser anterior a la fecha de inicio',
      })
    }
  })
export type CampanaForm = z.infer<typeof campanaSchema>
