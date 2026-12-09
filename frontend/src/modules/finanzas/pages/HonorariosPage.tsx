import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Aviso, BloqueError, Boton, Campo, Cargando, claseInput } from '../../citas/components/ui'
import { BadgeLiquidacion } from '../components/Insignias'
import ModalConfirmar from '../components/ModalConfirmar'
import Paginador from '../components/Paginador'
import { interpretarError, type ErrorFinanzas } from '../errores'
import {
  useAprobarLiquidacion, useCalcularPeriodo, useEspecialistasLista, useExportarLiquidacion, useLiquidacion,
  useLiquidaciones, useMarcarPagada, useUsuarioActual,
} from '../hooks'
import { permisosFinanzas } from '../permisos'
import { cortePeriodoSchema, type CorteForm } from '../schemas'
import type { EstadoLiquidacion, Liquidacion } from '../types'
import { ETIQUETA_LIQUIDACION, formatoFecha, formatoFechaHora, num, periodoActual, soles } from '../utils'

const PASOS: EstadoLiquidacion[] = ['CALCULADA', 'APROBADA', 'PAGADA']

export default function HonorariosPage() {
  const { data: usuario, isLoading, isError, error } = useUsuarioActual()
  if (isLoading) return <Cargando texto="Cargando…" />
  if (isError || !usuario) return <BloqueError error={interpretarError(error)} testId="ERR_HONORARIOS_005" />
  const permisos = permisosFinanzas(usuario.rol)
  if (!permisos.verHonorarios) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="AVISO_SIN_PERMISO_HONORARIOS_005">Su rol no tiene acceso a Honorarios Médicos.</Aviso>
      </div>
    )
  }
  return <HonorariosContenido puedeGestionar={permisos.gestionarHonorarios} />
}

function HonorariosContenido({ puedeGestionar }: { puedeGestionar: boolean }) {
  const [seleccion, setSeleccion] = useState<string | null>(null)
  const [pagina, setPagina] = useState(1)
  const [filtroEstado, setFiltroEstado] = useState<EstadoLiquidacion | ''>('')
  const [confirmar, setConfirmar] = useState<'aprobar' | 'pagar' | null>(null)
  const [errorGlobal, setErrorGlobal] = useState<ErrorFinanzas | null>(null)
  const [errorConfirmar, setErrorConfirmar] = useState<ErrorFinanzas | null>(null)
  const [mensaje, setMensaje] = useState<string | null>(null)

  const { register, handleSubmit, watch, setError, formState: { errors } } = useForm<CorteForm>({
    resolver: zodResolver(cortePeriodoSchema),
    defaultValues: { especialista_id: '', periodo: periodoActual(), suspension_4ta: false },
  })
  const periodo = watch('periodo')
  const especialistaSel = watch('especialista_id')

  const especialistas = useEspecialistasLista(puedeGestionar)
  const lista = useLiquidaciones({
    periodo: /^\d{4}-\d{2}$/.test(periodo) ? periodo : undefined,
    especialista_id: especialistaSel || undefined,
    estado_pago: filtroEstado,
    page: pagina,
  })
  const detalle = useLiquidacion(seleccion)
  const calcular = useCalcularPeriodo()
  const aprobar = useAprobarLiquidacion()
  const pagar = useMarcarPagada()
  const exportar = useExportarLiquidacion()
  const liq = detalle.data

  const generar = handleSubmit(async (v) => {
    setErrorGlobal(null)
    setMensaje(null)
    try {
      const r = await calcular.mutateAsync({ especialista_id: v.especialista_id, periodo: v.periodo, suspension_4ta: v.suspension_4ta })
      setSeleccion(r.id_liquidacion)
      setMensaje(`Corte ${r.periodo_mes_anio} generado: ${r.total_citas_atendidas} cita(s) atendida(s).`)
    } catch (e) {
      const err = interpretarError(e)
      setErrorGlobal(err)
      if (err.campos.periodo) setError('periodo', { message: err.campos.periodo })
      if (err.campos.especialista_id) setError('especialista_id', { message: err.campos.especialista_id })
    }
  })

  const ejecutarConfirmacion = async () => {
    if (!liq || !confirmar) return
    setErrorConfirmar(null)
    try {
      if (confirmar === 'aprobar') await aprobar.mutateAsync(liq.id_liquidacion)
      else await pagar.mutateAsync(liq.id_liquidacion)
      setMensaje(confirmar === 'aprobar' ? 'Liquidación aprobada.' : 'Liquidación marcada como pagada. Ya no admite cambios.')
      setConfirmar(null)
    } catch (e) {
      setErrorConfirmar(interpretarError(e))
    }
  }

  const exportarArchivo = (formato: 'excel' | 'pdf') => {
    if (!liq) return
    setErrorGlobal(null)
    exportar.mutate({ id: liq.id_liquidacion, periodo: liq.periodo_mes_anio, formato }, { onError: (e) => setErrorGlobal(interpretarError(e)) })
  }

  const filas: Liquidacion[] = lista.data?.results ?? []

  return (
    <div data-testid="GUI-HONORARIOS_001" className="space-y-4 p-4">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Honorarios Médicos</h1>
        <p className="text-sm text-slate-500">Corte mensual por especialista sobre citas atendidas no liquidadas.</p>
      </header>

      <form onSubmit={generar} noValidate className="grid gap-3 rounded-md border border-slate-200 bg-white p-3 md:grid-cols-5">
        <Campo etiqueta="Periodo" error={errors.periodo?.message}>
          <input type="month" data-testid="FLD_PERIODO_005" className={claseInput} max={periodoActual()} {...register('periodo')} />
        </Campo>
        {puedeGestionar && (
          <Campo etiqueta="Especialista" error={errors.especialista_id?.message}>
            <select data-testid="SEL_ESPECIALISTA_005" className={claseInput} {...register('especialista_id')}>
              <option value="">Seleccione…</option>
              {(especialistas.data ?? []).map((e) => (
                <option key={e.id_especialista} value={e.id_especialista}>{e.nombre_completo}{e.especialidad_nombre ? ` · ${e.especialidad_nombre}` : ''}</option>
              ))}
            </select>
          </Campo>
        )}
        {puedeGestionar && (
          <>
            <label className="flex items-end gap-2 pb-2 text-sm text-slate-700">
              <input type="checkbox" data-testid="CHK_SUSPENSION_4TA_005" {...register('suspension_4ta')} />
              Constancia de suspensión de retención de 4ta categoría
            </label>
            <div className="flex items-end">
              <Boton type="submit" data-testid="BTN_GENERAR_CORTE_005" variante="primario" cargando={calcular.isPending}>
                Generar corte
              </Boton>
            </div>
          </>
        )}
        <label className="text-xs text-slate-600">Estado
          <select data-testid="SEL_FILTRO_ESTADO_LIQ_005" className={claseInput} value={filtroEstado} onChange={(e) => { setFiltroEstado(e.target.value as EstadoLiquidacion | ''); setPagina(1) }}>
            <option value="">Todos</option>
            {PASOS.map((s) => <option key={s} value={s}>{ETIQUETA_LIQUIDACION[s]}</option>)}
          </select>
        </label>
      </form>

      {mensaje && <div role="status" data-testid="AVISO_HONORARIOS_005" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-800">{mensaje}</div>}
      <BloqueError error={errorGlobal} testId="ERR_ACCION_HONORARIOS_005" />
      {lista.isError && <BloqueError error={interpretarError(lista.error)} testId="ERR_LISTA_LIQ_005" />}

      <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
        <table data-testid="TBL_LIQUIDACIONES_005" className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
            <tr><th className="px-3 py-2">Periodo</th><th>Especialista</th><th>Citas</th><th className="text-right">Bruto</th><th className="text-right">Retención</th><th className="text-right">Neto</th><th>Estado</th></tr>
          </thead>
          <tbody>
            {lista.isLoading && <tr><td colSpan={7} className="p-4"><Cargando texto="Cargando liquidaciones…" /></td></tr>}
            {lista.isSuccess && filas.length === 0 && <tr><td colSpan={7} data-testid="SIN_LIQUIDACIONES_005" className="p-6 text-center text-slate-500">No hay liquidaciones para los filtros.</td></tr>}
            {filas.map((l) => (
              <tr key={l.id_liquidacion} data-testid="FILA_LIQUIDACION_005" aria-selected={seleccion === l.id_liquidacion}
                onClick={() => setSeleccion(l.id_liquidacion)}
                className={`cursor-pointer border-b border-slate-100 hover:bg-slate-50 ${seleccion === l.id_liquidacion ? 'bg-teal-50' : ''}`}>
                <td className="px-3 py-2 font-medium">{l.periodo_mes_anio}</td>
                <td>{l.especialista_nombre}<span className="block text-xs text-slate-500">{l.especialidad}</span></td>
                <td>{l.total_citas_atendidas}</td>
                <td className="text-right">{soles(l.monto_bruto)}</td>
                <td className="text-right">{soles(l.retencion_impuesto)}</td>
                <td className="text-right font-semibold">{soles(l.monto_neto)}</td>
                <td><BadgeLiquidacion estado={l.estado_pago} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Paginador testId="PAG_LIQUIDACIONES_005" pagina={pagina} total={lista.data?.count ?? 0} onCambiar={setPagina} cargando={lista.isFetching} />

      {seleccion && detalle.isLoading && <Cargando texto="Cargando detalle…" />}
      {seleccion && detalle.isError && <BloqueError error={interpretarError(detalle.error)} testId="ERR_DETALLE_LIQ_005" />}
      {liq && (
        <section data-testid="PANEL_DETALLE_LIQUIDACION_005" className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">{liq.especialista_nombre} · {liq.periodo_mes_anio}</h2>
              <p className="text-xs text-slate-500">
                Generada {formatoFechaHora(liq.fecha_generacion)}
                {liq.fecha_aprobacion ? ` · Aprobada ${formatoFechaHora(liq.fecha_aprobacion)}` : ''}
                {liq.fecha_pago ? ` · Pagada ${formatoFechaHora(liq.fecha_pago)}` : ''}
              </p>
            </div>
            <ol data-testid="STEPPER_LIQUIDACION_005" className="flex items-center gap-2 text-xs">
              {PASOS.map((s, i) => {
                const actual = PASOS.indexOf(liq.estado_pago)
                return (
                  <li key={s} aria-current={s === liq.estado_pago ? 'step' : undefined}
                    className={`rounded-full border px-3 py-1 font-semibold ${i <= actual ? 'border-teal-600 bg-teal-600 text-white' : 'border-slate-300 text-slate-500'}`}>
                    {ETIQUETA_LIQUIDACION[s]}
                  </li>
                )
              })}
            </ol>
          </div>

          <div className="overflow-x-auto">
            <table data-testid="TBL_DETALLE_CITAS_005" className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr><th className="py-2">Cita</th><th>Fecha</th><th>Paciente</th><th>Modalidad</th><th className="text-right">Tarifa</th><th className="text-right">%</th><th className="text-right">Honorario</th></tr>
              </thead>
              <tbody>
                {liq.detalle.map((d) => (
                  <tr key={d.id_cita} className="border-b border-slate-100">
                    <td className="py-1.5 font-mono text-xs">{d.codigo_cita}</td><td>{formatoFecha(d.fecha)}</td><td>{d.paciente}</td><td>{d.modalidad}</td>
                    <td className="text-right">{soles(d.tarifa_aplicada)}</td><td className="text-right">{num(d.porcentaje)} %</td><td className="text-right font-medium">{soles(d.honorario)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-end justify-between gap-4">
            <dl data-testid="TOTALES_LIQUIDACION_005" className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm">
              <dt className="text-slate-600">Monto bruto</dt><dd className="text-right">{soles(liq.monto_bruto)}</dd>
              <dt className="text-slate-600">Retención 4ta categoría{liq.retencion_exonerada ? ' (exonerada)' : ''}</dt><dd className="text-right">−{soles(liq.retencion_impuesto)}</dd>
              <dt className="font-semibold">Monto neto</dt><dd className="text-right font-semibold">{soles(liq.monto_neto)}</dd>
            </dl>
            <div className="flex flex-wrap gap-2">
              <Boton data-testid="BTN_EXPORTAR_EXCEL_005" disabled={exportar.isPending} onClick={() => exportarArchivo('excel')}>Exportar Excel</Boton>
              <Boton data-testid="BTN_EXPORTAR_PDF_005" disabled={exportar.isPending} onClick={() => exportarArchivo('pdf')}>Exportar PDF</Boton>
              {puedeGestionar && liq.estado_pago === 'CALCULADA' && (
                <Boton data-testid="BTN_APROBAR_LIQUIDACION_005" variante="primario" onClick={() => { setErrorConfirmar(null); setConfirmar('aprobar') }}>Aprobar</Boton>
              )}
              {puedeGestionar && liq.estado_pago === 'APROBADA' && (
                <Boton data-testid="BTN_MARCAR_PAGADA_005" variante="primario" onClick={() => { setErrorConfirmar(null); setConfirmar('pagar') }}>Marcar pagada</Boton>
              )}
            </div>
          </div>
          {liq.estado_pago === 'PAGADA' && <p className="text-xs text-slate-500">Liquidación pagada: es inmutable.</p>}
        </section>
      )}

      {confirmar && liq && (
        <ModalConfirmar
          titulo={confirmar === 'aprobar' ? 'Aprobar liquidación' : 'Marcar liquidación como pagada'}
          testId="MDL_CONFIRMAR_LIQUIDACION_001"
          confirmarTestId="BTN_CONFIRMAR_LIQUIDACION_005"
          cancelarTestId="BTN_CANCELAR_LIQUIDACION_005"
          confirmarTexto={confirmar === 'aprobar' ? 'Aprobar' : 'Marcar pagada'}
          enviando={aprobar.isPending || pagar.isPending}
          error={errorConfirmar}
          onConfirmar={() => void ejecutarConfirmacion()}
          onClose={() => setConfirmar(null)}
        >
          <p>
            {confirmar === 'aprobar'
              ? `Se aprobará la liquidación de ${liq.especialista_nombre} (${liq.periodo_mes_anio}) por un neto de ${soles(liq.monto_neto)}. Ya no podrá recalcularse.`
              : `Se registrará el pago de ${soles(liq.monto_neto)} a ${liq.especialista_nombre}. Esta acción es irreversible: la liquidación quedará inmutable.`}
          </p>
        </ModalConfirmar>
      )}
    </div>
  )
}
