// Tipos alineados 1:1 con backend/apps/finanzas/serializers.py (DRF serializa Decimal como string).
export type Decimal = string

export type MedioPago = 'EFECTIVO' | 'TARJETA' | 'TRANSFERENCIA' | 'YAPE_PLIN'
export type EstadoPaquete = 'ACTIVO' | 'PENDIENTE_PAGO' | 'AGOTADO' | 'VENCIDO'
export type TipoComprobante = 'BOLETA' | 'FACTURA'
export type EstadoSunat = 'PENDIENTE' | 'EMITIDO' | 'ACEPTADO' | 'RECHAZADO'
export type EstadoLiquidacion = 'CALCULADA' | 'APROBADA' | 'PAGADA'
export type FormatoComprobante = 'pdf' | 'xml' | 'cdr'
export type EstadoValidacionFiltro = '' | 'pendientes' | 'validados'

export interface Pagina<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

// ───────── Paquetes (PaqueteSerializer / PaqueteCrearSerializer) ─────────
export interface Paquete {
  id_paquete: string
  paciente: string
  paciente_nombre: string
  especialidad: string
  especialidad_nombre: string
  nombre_plan: string
  sesiones_totales: number
  sesiones_restantes: number
  sesiones_usadas: number
  precio_lista: Decimal
  monto_pagado: Decimal
  fecha_compra: string
  fecha_vencimiento: string
  estado: EstadoPaquete
}

export interface PaqueteCrearPayload {
  paciente_id: string
  especialidad_id: string
  nombre_plan: string
  sesiones_totales: number
  precio_lista: string
  fecha_vencimiento?: string | null
}

export interface FiltrosPaquetes {
  paciente_id?: string
  especialidad_id?: string
  estado?: EstadoPaquete | ''
  page?: number
  page_size?: number
}

// ───────── Convenios ─────────
export interface Convenio {
  id_convenio: string
  institucion_aliada: string
  porcentaje_descuento: Decimal
  fecha_vigencia_hasta: string
  activo: boolean
}
export type ConvenioPayload = Omit<Convenio, 'id_convenio'>
export interface FiltrosConvenios {
  activo?: boolean
  page?: number
  page_size?: number
}

// ───────── Pagos (PagoSerializer / PagoCrearSerializer) ─────────
export interface Pago {
  id_pago: string
  cita: string | null
  paquete: string | null
  convenio: string | null
  campana: string | null
  paciente_nombre: string
  medio_pago: MedioPago
  entidad_bancaria: string
  nro_operacion_bancaria: string
  fecha_operacion: string
  monto_base: Decimal
  porcentaje_descuento: Decimal
  monto_descuento: Decimal
  monto_pagado: Decimal
  tiene_voucher: boolean
  mime_type: string
  validado: boolean
  fecha_validacion: string | null
  fecha_pago: string
  id_comprobante: string | null
  serie_correlativo: string | null
  estado_sunat: EstadoSunat | null
}

export interface PagoCrearPayload {
  cita_id?: string
  paquete_id?: string
  convenio_id?: string
  campana_id?: string
  medio_pago: MedioPago
  monto_base?: string
  entidad_bancaria?: string
  nro_operacion_bancaria?: string
  fecha_operacion?: string
  voucher?: File | null
}

export interface FiltrosPagos {
  fecha_desde?: string
  fecha_hasta?: string
  medio_pago?: MedioPago | ''
  estado_validacion?: EstadoValidacionFiltro
  estado_sunat?: EstadoSunat | ''
  paciente_id?: string
  paquete_id?: string
  cita_id?: string
  page?: number
  page_size?: number
}

// ───────── Comprobantes ─────────
export interface Comprobante {
  id_comprobante: string
  id_pago: string
  medio_pago: MedioPago
  tipo_comprobante: TipoComprobante
  serie_correlativo: string
  doc_receptor: string
  nombre_razon_social: string
  monto_subtotal: Decimal
  monto_igv: Decimal
  monto_total: Decimal
  estado_sunat: EstadoSunat
  intentos_sunat: number
  ultimo_error: string
  fecha_emision: string
}

export interface EmitirComprobantePayload {
  tipo_comprobante: TipoComprobante
  doc_receptor: string
  nombre_razon_social: string
  simular_fallo?: boolean
}

// ───────── Honorarios ─────────
export interface DetalleLiquidacion {
  id_cita: string
  codigo_cita: string
  fecha: string
  paciente: string
  modalidad: string
  tarifa_aplicada: Decimal
  porcentaje: Decimal
  honorario: Decimal
}

export interface Liquidacion {
  id_liquidacion: string
  especialista: string
  especialista_nombre: string
  especialidad: string
  periodo_mes_anio: string
  total_citas_atendidas: number
  monto_bruto: Decimal
  retencion_impuesto: Decimal
  monto_neto: Decimal
  retencion_exonerada: boolean
  estado_pago: EstadoLiquidacion
  fecha_generacion: string
  fecha_aprobacion: string | null
  fecha_pago: string | null
}
export interface LiquidacionDetalle extends Liquidacion {
  detalle: DetalleLiquidacion[]
}

export interface CalcularPeriodoPayload {
  especialista_id: string
  periodo: string
  suspension_4ta: boolean
}

export interface FiltrosLiquidaciones {
  periodo?: string
  especialista_id?: string
  estado_pago?: EstadoLiquidacion | ''
  page?: number
  page_size?: number
}

// ───────── Datos de otros paquetes (normalizados en api.ts) ─────────
export interface EspecialistaOpcion {
  id_especialista: string
  nombre_completo: string
  especialidad_nombre: string
}
export interface CampanaOpcion {
  id_campana: string
  nombre: string
  descuento_porcentaje: Decimal
  fecha_inicio: string
  fecha_fin: string
  especialidad_objetivo: string
  activo: boolean
}
export interface CitaOpcion {
  id_cita: string
  codigo_cita: string
  estado_cita: string
  fecha: string
}

export interface ArchivoDescargado {
  blob: Blob
  nombre: string
}
