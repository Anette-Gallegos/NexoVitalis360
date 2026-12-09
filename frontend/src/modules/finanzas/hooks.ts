import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { finanzasApi as api } from './api'
import type {
  CalcularPeriodoPayload, ConvenioPayload, EmitirComprobantePayload, FiltrosConvenios, FiltrosLiquidaciones,
  FiltrosPagos, FiltrosPaquetes, FormatoComprobante, PagoCrearPayload, PaqueteCrearPayload,
} from './types'
import { guardarArchivo, hoyLima } from './utils'

export { useUsuarioActual } from '../citas/hooks'
export { useEspecialidades } from '../citas/hooks'

const K = {
  paquetes: ['finanzas', 'paquetes'] as const,
  convenios: ['finanzas', 'convenios'] as const,
  pagos: ['finanzas', 'pagos'] as const,
  liquidaciones: ['finanzas', 'liquidaciones'] as const,
}

// ───────── Paquetes ─────────
export function usePaquetes(f: FiltrosPaquetes, habilitado = true) {
  return useQuery({
    queryKey: [...K.paquetes, f],
    queryFn: () => api.paquetes.listar(f),
    enabled: habilitado,
    placeholderData: keepPreviousData,
  })
}
export function useCrearPaquete() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: PaqueteCrearPayload) => api.paquetes.crear(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.paquetes }),
  })
}

// ───────── Convenios ─────────
export function useConvenios(f: FiltrosConvenios = {}) {
  return useQuery({ queryKey: [...K.convenios, f], queryFn: () => api.convenios.listar(f) })
}
export function useCrearConvenio() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: ConvenioPayload) => api.convenios.crear(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.convenios }),
  })
}
export function useActualizarConvenio() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, datos }: { id: string; datos: Partial<ConvenioPayload> }) => api.convenios.actualizar(id, datos),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.convenios }),
  })
}

// ───────── Pagos ─────────
export function usePagos(f: FiltrosPagos) {
  return useQuery({ queryKey: [...K.pagos, f], queryFn: () => api.pagos.listar(f), placeholderData: keepPreviousData })
}

/** Un pago validado activa paquetes y habilita comprobantes: se invalidan ambos listados. */
function useInvalidarFinanzas() {
  const qc = useQueryClient()
  return () => Promise.all([qc.invalidateQueries({ queryKey: K.pagos }), qc.invalidateQueries({ queryKey: K.paquetes })])
}

export function useRegistrarPago() {
  const invalidar = useInvalidarFinanzas()
  return useMutation({ mutationFn: (p: PagoCrearPayload) => api.pagos.registrar(p), onSuccess: invalidar })
}
export function useValidarVoucher() {
  const invalidar = useInvalidarFinanzas()
  return useMutation({ mutationFn: (id: string) => api.pagos.validarVoucher(id), onSuccess: invalidar })
}
export function useRechazarVoucher() {
  const invalidar = useInvalidarFinanzas()
  return useMutation({
    mutationFn: ({ id, motivo }: { id: string; motivo: string }) => api.pagos.rechazarVoucher(id, motivo),
    onSuccess: invalidar,
  })
}
export function useVoucherBlob(idPago: string, habilitado: boolean) {
  return useQuery({
    queryKey: ['finanzas', 'voucher', idPago],
    queryFn: () => api.pagos.voucher(idPago),
    enabled: habilitado,
    staleTime: 5 * 60_000,
    retry: false,
  })
}

// ───────── Comprobantes ─────────
export function useEmitirComprobante() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ idPago, datos }: { idPago: string; datos: EmitirComprobantePayload }) =>
      api.pagos.emitirComprobante(idPago, datos),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.pagos }),
  })
}
export function useReintentarSunat() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (idComprobante: string) => api.comprobantes.reintentarSunat(idComprobante),
    onSettled: () => qc.invalidateQueries({ queryKey: K.pagos }),
  })
}
export function useDescargarComprobante() {
  return useMutation({
    mutationFn: ({ id, formato }: { id: string; formato: FormatoComprobante }) => api.comprobantes.descargar(id, formato),
    onSuccess: (a) => guardarArchivo(a.blob, a.nombre),
  })
}

// ───────── Honorarios ─────────
export function useLiquidaciones(f: FiltrosLiquidaciones) {
  return useQuery({
    queryKey: [...K.liquidaciones, 'lista', f],
    queryFn: () => api.liquidaciones.listar(f),
    placeholderData: keepPreviousData,
  })
}
export function useLiquidacion(id: string | null) {
  return useQuery({
    queryKey: [...K.liquidaciones, 'detalle', id],
    queryFn: () => api.liquidaciones.obtener(id as string),
    enabled: !!id,
  })
}
export function useCalcularPeriodo() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: CalcularPeriodoPayload) => api.liquidaciones.calcularPeriodo(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.liquidaciones }),
  })
}
export function useAprobarLiquidacion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.liquidaciones.aprobar(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.liquidaciones }),
  })
}
export function useMarcarPagada() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.liquidaciones.marcarPagada(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: K.liquidaciones }),
  })
}
export function useExportarLiquidacion() {
  return useMutation({
    mutationFn: ({ id, periodo, formato }: { id: string; periodo: string; formato: 'excel' | 'pdf' }) =>
      formato === 'excel' ? api.liquidaciones.exportarExcel(id, periodo) : api.liquidaciones.exportarPdf(id, periodo),
    onSuccess: (a) => guardarArchivo(a.blob, a.nombre),
  })
}

// ───────── Datos de apoyo (otros paquetes) ─────────
export function useEspecialistasLista(habilitado = true) {
  return useQuery({
    queryKey: ['finanzas', 'ext', 'especialistas'],
    queryFn: api.externos.especialistas,
    enabled: habilitado,
    staleTime: 5 * 60_000,
  })
}
export function useCampanasVigentes() {
  return useQuery({
    queryKey: ['finanzas', 'ext', 'campanas'],
    queryFn: async () => {
      const hoy = hoyLima()
      return (await api.externos.campanas()).filter(
        (c) => c.activo && (!c.fecha_inicio || c.fecha_inicio <= hoy) && (!c.fecha_fin || c.fecha_fin >= hoy),
      )
    },
    staleTime: 5 * 60_000,
    retry: false, // si el rol no puede leer campañas, el selector simplemente queda vacío
  })
}
export function useCitasDePaciente(idPaciente: string | null) {
  return useQuery({
    queryKey: ['finanzas', 'ext', 'citas', idPaciente],
    queryFn: () => api.externos.citasDePaciente(idPaciente as string),
    enabled: !!idPaciente,
  })
}
