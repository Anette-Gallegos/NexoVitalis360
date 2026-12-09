import { useState } from 'react'
import { Aviso, BloqueError, Boton, Cargando, claseInput } from '../../citas/components/ui'
import { BadgeSunat, BadgeValidacion } from '../components/Insignias'
import ModalConvenios from '../components/ModalConvenios'
import ModalEmitirComprobante from '../components/ModalEmitirComprobante'
import ModalRegistrarPago from '../components/ModalRegistrarPago'
import ModalValidarVoucher from '../components/ModalValidarVoucher'
import Paginador from '../components/Paginador'
import { interpretarError, type ErrorFinanzas } from '../errores'
import { useDescargarComprobante, usePagos, useReintentarSunat, useUsuarioActual } from '../hooks'
import { permisosFinanzas, type PermisosFinanzas } from '../permisos'
import type { EstadoSunat, EstadoValidacionFiltro, FiltrosPagos, MedioPago, Pago } from '../types'
import { ETIQUETA_MEDIO, formatoFecha, soles } from '../utils'

type Modal = { tipo: 'registrar' } | { tipo: 'validar'; pago: Pago } | { tipo: 'emitir'; pago: Pago } | { tipo: 'convenios' } | null

export default function CajaPagosPage() {
  const { data: usuario, isLoading, isError, error } = useUsuarioActual()
  if (isLoading) return <Cargando texto="Cargando…" />
  if (isError || !usuario) return <BloqueError error={interpretarError(error)} testId="ERR_CAJA_005" />
  const permisos = permisosFinanzas(usuario.rol)
  if (!permisos.verCaja) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="AVISO_SIN_PERMISO_CAJA_005">Su rol no tiene acceso a Caja y Facturación.</Aviso>
      </div>
    )
  }
  return <CajaContenido permisos={permisos} />
}

function CajaContenido({ permisos }: { permisos: PermisosFinanzas }) {
  const [filtros, setFiltros] = useState<Omit<FiltrosPagos, 'page'>>({
    fecha_desde: '', fecha_hasta: '', medio_pago: '', estado_validacion: '', estado_sunat: '',
  })
  const [pagina, setPagina] = useState(1)
  const [modal, setModal] = useState<Modal>(null)
  const [mensaje, setMensaje] = useState<string | null>(null)
  const [errorGlobal, setErrorGlobal] = useState<ErrorFinanzas | null>(null)

  const pagos = usePagos({ ...filtros, page: pagina })
  const descargar = useDescargarComprobante()
  const reintentar = useReintentarSunat()

  const cambiar = <K extends keyof typeof filtros>(k: K, v: (typeof filtros)[K]) => {
    setFiltros((f) => ({ ...f, [k]: v }))
    setPagina(1)
  }
  const limpiar = () => {
    setFiltros({ fecha_desde: '', fecha_hasta: '', medio_pago: '', estado_validacion: '', estado_sunat: '' })
    setPagina(1)
  }
  const cerrarModal = () => setModal(null)

  const bajar = (id: string, formato: 'pdf' | 'xml' | 'cdr') => {
    setErrorGlobal(null)
    descargar.mutate({ id, formato }, { onError: (e) => setErrorGlobal(interpretarError(e)) })
  }
  const reintentarEnvio = (id: string) => {
    setErrorGlobal(null)
    setMensaje(null)
    reintentar.mutate(id, {
      onSuccess: (c) => setMensaje(`Comprobante ${c.serie_correlativo}: ${c.estado_sunat}.`),
      onError: (e) => setErrorGlobal(interpretarError(e)),
    })
  }

  const filas = pagos.data?.results ?? []

  return (
    <div data-testid="GUI-CAJA_PAGOS_001" className="space-y-4 p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Caja y Facturación</h1>
          <p className="text-sm text-slate-500">Pagos, conciliación de vouchers y comprobantes electrónicos SUNAT.</p>
        </div>
        <div className="flex gap-2">
          {permisos.gestionarConvenios && (
            <Boton data-testid="BTN_CONVENIOS_005" onClick={() => setModal({ tipo: 'convenios' })}>Convenios</Boton>
          )}
          {permisos.registrarPago && (
            <Boton data-testid="BTN_NUEVO_PAGO_005" variante="primario" onClick={() => setModal({ tipo: 'registrar' })}>
              Registrar pago
            </Boton>
          )}
        </div>
      </header>

      <section aria-label="Filtros" data-testid="FILTROS_CAJA_005" className="grid gap-3 rounded-md border border-slate-200 bg-white p-3 md:grid-cols-6">
        <label className="text-xs text-slate-600">Desde
          <input type="date" data-testid="FLD_FECHA_DESDE_005" className={claseInput} value={filtros.fecha_desde ?? ''} max={filtros.fecha_hasta || undefined}
            onChange={(e) => cambiar('fecha_desde', e.target.value)} />
        </label>
        <label className="text-xs text-slate-600">Hasta
          <input type="date" data-testid="FLD_FECHA_HASTA_005" className={claseInput} value={filtros.fecha_hasta ?? ''} min={filtros.fecha_desde || undefined}
            onChange={(e) => cambiar('fecha_hasta', e.target.value)} />
        </label>
        <label className="text-xs text-slate-600">Medio de pago
          <select data-testid="SEL_FILTRO_MEDIO_005" className={claseInput} value={filtros.medio_pago ?? ''} onChange={(e) => cambiar('medio_pago', e.target.value as MedioPago | '')}>
            <option value="">Todos</option>
            {(Object.keys(ETIQUETA_MEDIO) as MedioPago[]).map((m) => <option key={m} value={m}>{ETIQUETA_MEDIO[m]}</option>)}
          </select>
        </label>
        <label className="text-xs text-slate-600">Validación
          <select data-testid="SEL_FILTRO_VALIDACION_005" className={claseInput} value={filtros.estado_validacion ?? ''} onChange={(e) => cambiar('estado_validacion', e.target.value as EstadoValidacionFiltro)}>
            <option value="">Todos</option>
            <option value="pendientes">Pendientes de validar</option>
            <option value="validados">Validados</option>
          </select>
        </label>
        <label className="text-xs text-slate-600">Estado SUNAT
          <select data-testid="SEL_FILTRO_SUNAT_005" className={claseInput} value={filtros.estado_sunat ?? ''} onChange={(e) => cambiar('estado_sunat', e.target.value as EstadoSunat | '')}>
            <option value="">Todos</option>
            <option value="PENDIENTE">Pendiente</option>
            <option value="ACEPTADO">Aceptado</option>
            <option value="RECHAZADO">Rechazado</option>
          </select>
        </label>
        <div className="flex items-end">
          <Boton data-testid="BTN_LIMPIAR_FILTROS_005" onClick={limpiar}>Limpiar filtros</Boton>
        </div>
      </section>

      {mensaje && <div role="status" data-testid="AVISO_CAJA_005" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-800">{mensaje}</div>}
      <BloqueError error={errorGlobal} testId="ERR_ACCION_CAJA_005" />
      {pagos.isError && <BloqueError error={interpretarError(pagos.error)} testId="ERR_LISTA_PAGOS_005" />}

      <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
        <table data-testid="TBL_PAGOS_005" className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Fecha</th><th>Paciente</th><th>Concepto</th><th>Medio</th><th>N.º operación</th>
              <th className="text-right">Monto</th><th>Validación</th><th>SUNAT</th><th className="px-3 text-right">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {pagos.isLoading && <tr><td colSpan={9} className="p-4"><Cargando texto="Cargando pagos…" /></td></tr>}
            {pagos.isSuccess && filas.length === 0 && (
              <tr><td colSpan={9} data-testid="SIN_PAGOS_005" className="p-6 text-center text-slate-500">No hay pagos para los filtros seleccionados.</td></tr>
            )}
            {filas.map((p) => (
              <tr key={p.id_pago} data-testid="FILA_PAGO_005" data-pago-id={p.id_pago} className="border-b border-slate-100">
                <td className="px-3 py-2">{formatoFecha(p.fecha_pago)}</td>
                <td>{p.paciente_nombre}</td>
                <td>{p.paquete ? 'Paquete' : 'Cita'}</td>
                <td>{ETIQUETA_MEDIO[p.medio_pago]}</td>
                <td className="font-mono text-xs">{p.nro_operacion_bancaria || '—'}</td>
                <td className="text-right font-medium">{soles(p.monto_pagado)}</td>
                <td><BadgeValidacion validado={p.validado} /></td>
                <td>
                  <div className="flex flex-col items-start gap-0.5">
                    <BadgeSunat estado={p.estado_sunat} />
                    {p.serie_correlativo && <span className="font-mono text-xs text-slate-500">{p.serie_correlativo}</span>}
                  </div>
                </td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap justify-end gap-1">
                    {!p.validado && p.tiene_voucher && permisos.validarVoucher && (
                      <Boton data-testid="BTN_VALIDAR_VOUCHER_005" variante="primario" onClick={() => setModal({ tipo: 'validar', pago: p })}>Validar voucher</Boton>
                    )}
                    {p.validado && !p.id_comprobante && permisos.emitirComprobante && (
                      <Boton data-testid="BTN_EMITIR_SUNAT_005" variante="primario" onClick={() => setModal({ tipo: 'emitir', pago: p })}>Emitir SUNAT</Boton>
                    )}
                    {p.id_comprobante && (
                      <span data-testid="BTN_DESCARGAR_PDF_XML_005" className="flex gap-1">
                        <Boton data-testid="BTN_DESCARGAR_PDF_005" disabled={descargar.isPending} onClick={() => bajar(p.id_comprobante as string, 'pdf')}>PDF</Boton>
                        <Boton data-testid="BTN_DESCARGAR_XML_005" disabled={descargar.isPending} onClick={() => bajar(p.id_comprobante as string, 'xml')}>XML</Boton>
                        {p.estado_sunat === 'ACEPTADO' && (
                          <Boton data-testid="BTN_DESCARGAR_CDR_005" disabled={descargar.isPending} onClick={() => bajar(p.id_comprobante as string, 'cdr')}>CDR</Boton>
                        )}
                      </span>
                    )}
                    {p.estado_sunat === 'PENDIENTE' && p.id_comprobante && permisos.emitirComprobante && (
                      <Boton data-testid="BTN_REINTENTAR_SUNAT_005" cargando={reintentar.isPending && reintentar.variables === p.id_comprobante} disabled={reintentar.isPending}
                        onClick={() => reintentarEnvio(p.id_comprobante as string)}>
                        Reintentar envío
                      </Boton>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Paginador testId="PAG_PAGOS_005" pagina={pagina} total={pagos.data?.count ?? 0} onCambiar={setPagina} cargando={pagos.isFetching} />

      {modal?.tipo === 'registrar' && (
        <ModalRegistrarPago
          onClose={cerrarModal}
          onRegistrado={(p) => {
            cerrarModal()
            setMensaje(p.validado ? 'Pago registrado y validado.' : 'Pago registrado: queda pendiente de validación en Caja.')
          }}
        />
      )}
      {modal?.tipo === 'validar' && (
        <ModalValidarVoucher
          pago={modal.pago}
          onClose={cerrarModal}
          onResuelto={(r) => {
            cerrarModal()
            setMensaje(r === 'validado' ? 'Voucher aprobado: el pago quedó validado.' : 'Voucher rechazado: el pago fue dado de baja.')
          }}
        />
      )}
      {modal?.tipo === 'emitir' && (
        <ModalEmitirComprobante
          pago={modal.pago}
          onClose={cerrarModal}
          onEmitido={(c) => {
            cerrarModal()
            setMensaje(
              c.estado_sunat === 'ACEPTADO'
                ? `Comprobante ${c.serie_correlativo} aceptado por SUNAT.`
                : `Comprobante ${c.serie_correlativo} generado, pendiente de envío a SUNAT (se reintentará automáticamente). El pago no se ve afectado.`,
            )
          }}
        />
      )}
      {modal?.tipo === 'convenios' && <ModalConvenios onClose={cerrarModal} />}
    </div>
  )
}
