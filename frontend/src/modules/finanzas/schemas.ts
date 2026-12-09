import { z } from 'zod'
import { hoyLima, MEDIOS_CON_VOUCHER, num } from './utils'

const MAX_VOUCHER_BYTES = 10 * 1024 * 1024
const MIME_VOUCHER = ['application/pdf', 'image/jpeg', 'image/png']
const esDecimalPositivo = (v: string) => /^\d{1,8}([.,]\d{1,2})?$/.test(v.trim()) && num(v) > 0

// ───────── MDL_CREAR_PAQUETE_001 ─────────
export const paqueteSchema = z.object({
  id_paciente: z.string().min(1, 'Seleccione un paciente'),
  id_especialidad: z.string().min(1, 'Seleccione la especialidad'),
  nombre_plan: z.string().trim().min(3, 'Mínimo 3 caracteres').max(150, 'Máximo 150 caracteres'),
  sesiones_totales: z
    .string()
    .regex(/^\d+$/, 'Ingrese un número entero')
    .refine((v) => Number(v) >= 1 && Number(v) <= 200, 'Entre 1 y 200 sesiones'),
  precio_lista: z.string().refine(esDecimalPositivo, 'Monto mayor que 0 con hasta 2 decimales'),
  fecha_vencimiento: z.string().refine((v) => v === '' || v > hoyLima(), 'Debe ser una fecha futura'),
})
export type PaqueteForm = z.infer<typeof paqueteSchema>

// ───────── Registro de pago (GUI-CAJA_PAGOS_001) ─────────
export const pagoSchema = z
  .object({
    destino: z.enum(['CITA', 'PAQUETE']),
    id_paciente: z.string().min(1, 'Seleccione un paciente'),
    id_cita: z.string(),
    id_paquete: z.string(),
    medio_pago: z.enum(['EFECTIVO', 'TARJETA', 'TRANSFERENCIA', 'YAPE_PLIN']),
    monto_base: z.string(),
    convenio_id: z.string(),
    campana_id: z.string(),
    entidad_bancaria: z.string().trim().max(50, 'Máximo 50 caracteres'),
    nro_operacion_bancaria: z.string().trim().max(50, 'Máximo 50 caracteres'),
    fecha_operacion: z.string(),
    voucher: z.custom<File | null>().nullable(),
  })
  .superRefine((v, ctx) => {
    const err = (path: keyof typeof v, message: string) => ctx.addIssue({ code: 'custom', path: [path], message })
    if (v.destino === 'CITA' && !v.id_cita) err('id_cita', 'Seleccione la cita')
    if (v.destino === 'PAQUETE' && !v.id_paquete) err('id_paquete', 'Seleccione el paquete')
    if (v.monto_base.trim() && (v.destino === 'PAQUETE' || !esDecimalPositivo(v.monto_base))) {
      err('monto_base', v.destino === 'PAQUETE' ? 'El monto lo define el precio del paquete' : 'Monto inválido')
    }
    if (v.fecha_operacion && v.fecha_operacion > hoyLima()) err('fecha_operacion', 'No puede ser futura')
    if (MEDIOS_CON_VOUCHER.includes(v.medio_pago)) {
      if (!v.entidad_bancaria) err('entidad_bancaria', 'Indique la entidad (BCP, Yape, Plin…)')
      if (!v.nro_operacion_bancaria) err('nro_operacion_bancaria', 'Ingrese el número de operación')
      if (!v.voucher) err('voucher', 'Adjunte el comprobante del pago')
      else if (!MIME_VOUCHER.includes(v.voucher.type)) err('voucher', 'Solo PDF, JPG o PNG')
      else if (v.voucher.size > MAX_VOUCHER_BYTES) err('voucher', 'El archivo no puede superar 10 MB')
    }
  })
export type PagoForm = z.infer<typeof pagoSchema>

// ───────── MDL_VALIDAR_VOUCHER_001 (rechazo) ─────────
export const rechazoSchema = z.object({
  motivo: z.string().trim().min(5, 'Mínimo 5 caracteres').max(500, 'Máximo 500 caracteres'),
})
export type RechazoForm = z.infer<typeof rechazoSchema>

// ───────── MDL_EMITIR_COMPROBANTE_001 ─────────
export const comprobanteSchema = z
  .object({
    tipo_comprobante: z.enum(['BOLETA', 'FACTURA']),
    doc_receptor: z.string().trim(),
    nombre_razon_social: z.string().trim().max(255, 'Máximo 255 caracteres'),
    simular_fallo: z.boolean(),
  })
  .superRefine((v, ctx) => {
    const err = (path: keyof typeof v, message: string) => ctx.addIssue({ code: 'custom', path: [path], message })
    if (v.tipo_comprobante === 'BOLETA') {
      // Vacío = el backend usa DNI y nombre del apoderado; si se escribe, debe ser un DNI válido.
      if (v.doc_receptor && !/^\d{8}$/.test(v.doc_receptor)) err('doc_receptor', 'La boleta exige un DNI de 8 dígitos')
    } else {
      if (!/^\d{11}$/.test(v.doc_receptor) || !['10', '20'].includes(v.doc_receptor.slice(0, 2))) {
        err('doc_receptor', 'RUC de 11 dígitos que inicie con 10 o 20')
      }
      if (!v.nombre_razon_social) err('nombre_razon_social', 'La razón social es obligatoria en facturas')
    }
  })
export type ComprobanteForm = z.infer<typeof comprobanteSchema>

// ───────── Convenios ─────────
export const convenioSchema = z.object({
  institucion_aliada: z.string().trim().min(3, 'Mínimo 3 caracteres').max(200, 'Máximo 200 caracteres'),
  porcentaje_descuento: z
    .string()
    .refine((v) => /^\d{1,3}([.,]\d{1,2})?$/.test(v.trim()) && num(v) >= 0.01 && num(v) <= 100, 'Entre 0,01 y 100'),
  fecha_vigencia_hasta: z.string().refine((v) => v >= hoyLima(), 'Debe ser hoy o una fecha futura'),
})
export type ConvenioForm = z.infer<typeof convenioSchema>

// ───────── GUI-HONORARIOS_001 ─────────
export const cortePeriodoSchema = z.object({
  especialista_id: z.string().min(1, 'Seleccione el especialista'),
  periodo: z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/, 'Formato YYYY-MM'),
  suspension_4ta: z.boolean(),
})
export type CorteForm = z.infer<typeof cortePeriodoSchema>
