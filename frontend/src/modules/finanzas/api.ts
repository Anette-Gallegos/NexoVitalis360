import { descargar, eliminar, get, getExterno, patch, post } from './http'
import type {
  ArchivoDescargado, CalcularPeriodoPayload, CampanaOpcion, CitaOpcion, Comprobante, Convenio, ConvenioPayload,
  EmitirComprobantePayload, EspecialistaOpcion, FiltrosConvenios, FiltrosLiquidaciones, FiltrosPagos,
  FiltrosPaquetes, FormatoComprobante, Liquidacion, LiquidacionDetalle, Pagina, Pago, PagoCrearPayload, Paquete,
  PaqueteCrearPayload,
} from './types'

/** Quita claves vacías para no enviar filtros en blanco al backend. */
function limpiar<T extends object>(p: T | undefined): Record<string, unknown> {
  return Object.fromEntries(Object.entries(p ?? {}).filter(([, v]) => v !== '' && v !== undefined && v !== null))
}

function filas(data: unknown): Record<string, unknown>[] {
  if (Array.isArray(data)) return data as Record<string, unknown>[]
  const r = (data as { results?: unknown } | null)?.results
  return Array.isArray(r) ? (r as Record<string, unknown>[]) : []
}
const txt = (v: unknown): string => (v === null || v === undefined ? '' : String(v))

export const finanzasApi = {
  // ───────── Paquetes (EDU-0024) ─────────
  paquetes: {
    listar: (f?: FiltrosPaquetes) => get<Pagina<Paquete>>('/paquetes/', limpiar(f)),
    obtener: (id: string) => get<Paquete>(`/paquetes/${id}/`),
    crear: (p: PaqueteCrearPayload) => post<Paquete>('/paquetes/', limpiar(p)),
  },

  // ───────── Convenios (ILA-0080) ─────────
  convenios: {
    listar: (f?: FiltrosConvenios) => get<Pagina<Convenio>>('/convenios/', limpiar(f)),
    crear: (p: ConvenioPayload) => post<Convenio>('/convenios/', p),
    actualizar: (id: string, p: Partial<ConvenioPayload>) => patch<Convenio>(`/convenios/${id}/`, p),
    eliminar: (id: string) => eliminar(`/convenios/${id}/`), // baja lógica en backend
  },

  // ───────── Pagos y vouchers (EDU-0028) ─────────
  pagos: {
    listar: (f?: FiltrosPagos) => get<Pagina<Pago>>('/pagos/', limpiar(f)),
    obtener: (id: string) => get<Pago>(`/pagos/${id}/`),
    registrar: (p: PagoCrearPayload) => {
      const fd = new FormData()
      for (const [k, v] of Object.entries(p)) {
        if (v === undefined || v === null || v === '') continue
        fd.append(k, v instanceof File ? v : String(v))
      }
      return post<Pago>('/pagos/', fd) // axios fija multipart/form-data con su boundary
    },
    validarVoucher: (id: string) => post<Pago>(`/pagos/${id}/validar-voucher/`),
    rechazarVoucher: (id: string, motivo: string) => post<void>(`/pagos/${id}/rechazar-voucher/`, { motivo }),
    voucher: (id: string): Promise<ArchivoDescargado> => descargar(`/pagos/${id}/voucher/`, `voucher-${id}`),
    emitirComprobante: (id: string, p: EmitirComprobantePayload) =>
      post<Comprobante>(`/pagos/${id}/emitir-comprobante/`, p),
  },

  // ───────── Comprobantes SUNAT (EDU-0037) ─────────
  comprobantes: {
    listar: (f?: { estado_sunat?: string; tipo_comprobante?: string; fecha_desde?: string; fecha_hasta?: string; page?: number }) =>
      get<Pagina<Comprobante>>('/comprobantes/', limpiar(f)),
    reintentarSunat: (id: string) => post<Comprobante>(`/comprobantes/${id}/reintentar-sunat/`),
    descargar: (id: string, formato: FormatoComprobante): Promise<ArchivoDescargado> =>
      descargar(`/comprobantes/${id}/descargar/${formato}/`, `comprobante-${id}.${formato}`),
  },

  // ───────── Honorarios (B9) ─────────
  liquidaciones: {
    listar: (f?: FiltrosLiquidaciones) => get<Pagina<Liquidacion>>('/liquidaciones/', limpiar(f)),
    obtener: (id: string) => get<LiquidacionDetalle>(`/liquidaciones/${id}/`),
    calcularPeriodo: (p: CalcularPeriodoPayload) => post<LiquidacionDetalle>('/liquidaciones/calcular-periodo/', p),
    aprobar: (id: string) => post<Liquidacion>(`/liquidaciones/${id}/aprobar/`),
    marcarPagada: (id: string) => post<Liquidacion>(`/liquidaciones/${id}/marcar-pagada/`),
    exportarExcel: (id: string, periodo: string): Promise<ArchivoDescargado> =>
      descargar(`/liquidaciones/${id}/exportar-excel/`, `liquidacion-${periodo}.xlsx`),
    exportarPdf: (id: string, periodo: string): Promise<ArchivoDescargado> =>
      descargar(`/liquidaciones/${id}/exportar-pdf/`, `liquidacion-${periodo}.pdf`),
  },

  // ───────── Lecturas de otros paquetes (normalizadas; toleran lista o paginado) ─────────
  externos: {
    especialistas: async (): Promise<EspecialistaOpcion[]> => {
      const data = await getExterno<unknown>('/citas/especialistas/', { activo: true, page_size: 100 })
      return filas(data).map((r) => ({
        id_especialista: txt(r.id_especialista),
        nombre_completo: txt(r.nombre_completo ?? r.nombre),
        especialidad_nombre: txt(r.especialidad_nombre ?? (r.especialidad as { nombre?: string } | null)?.nombre),
      }))
    },
    campanas: async (): Promise<CampanaOpcion[]> => {
      const data = await getExterno<unknown>('/filiacion/campanas/', { page_size: 100 })
      return filas(data).map((r) => ({
        id_campana: txt(r.id_campana),
        nombre: txt(r.nombre),
        descuento_porcentaje: txt(r.descuento_porcentaje) || '0',
        fecha_inicio: txt(r.fecha_inicio),
        fecha_fin: txt(r.fecha_fin),
        especialidad_objetivo: txt(r.especialidad_objetivo),
        activo: r.activo !== false,
      }))
    },
    citasDePaciente: async (idPaciente: string): Promise<CitaOpcion[]> => {
      const data = await getExterno<unknown>('/citas/reservas/', { paciente_id: idPaciente, page_size: 50 })
      return filas(data)
        .filter((r) => !r.id_paciente || txt(r.id_paciente) === idPaciente)
        .map((r) => ({
          id_cita: txt(r.id_cita),
          codigo_cita: txt(r.codigo_cita),
          estado_cita: txt(r.estado_cita),
          fecha: txt(r.fecha ?? r.fecha_cita ?? r.horario_fecha),
        }))
        .filter((c) => c.id_cita && !['CANCELADA', 'REPROGRAMADA'].includes(c.estado_cita))
    },
  },
}
