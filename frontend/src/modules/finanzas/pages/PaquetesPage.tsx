import { useState } from 'react'
import SelectorPaciente from '../../citas/components/SelectorPaciente'
import type { PacienteOpcion } from '../../citas/types'
import { Aviso, BloqueError, Boton, Cargando, claseInput } from '../../citas/components/ui'
import { BadgePaquete } from '../components/Insignias'
import ModalCrearPaquete from '../components/ModalCrearPaquete'
import ModalRegistrarPago from '../components/ModalRegistrarPago'
import Paginador from '../components/Paginador'
import { interpretarError } from '../errores'
import { useEspecialidades, usePaquetes, useUsuarioActual } from '../hooks'
import { permisosFinanzas } from '../permisos'
import type { EstadoPaquete, Paquete } from '../types'
import { ETIQUETA_PAQUETE, formatoFecha, porcentajeUsado, soles } from '../utils'

const TAMANO = 12

export default function PaquetesPage() {
  const { data: usuario, isLoading, isError, error } = useUsuarioActual()
  if (isLoading) return <Cargando texto="Cargando…" />
  if (isError || !usuario) return <BloqueError error={interpretarError(error)} testId="ERR_PAQUETES_005" />
  const permisos = permisosFinanzas(usuario.rol)
  if (!permisos.verPaquetes) {
    return (
      <div className="p-4">
        <Aviso tipo="alerta" testId="AVISO_SIN_PERMISO_PAQUETES_005">Su rol no tiene acceso a Paquetes de Sesiones.</Aviso>
      </div>
    )
  }
  return <PaquetesContenido puedeCrear={permisos.crearPaquete} puedeCobrar={permisos.registrarPago} />
}

function PaquetesContenido({ puedeCrear, puedeCobrar }: { puedeCrear: boolean; puedeCobrar: boolean }) {
  const [paciente, setPaciente] = useState<PacienteOpcion | null>(null)
  const [especialidad, setEspecialidad] = useState('')
  const [estado, setEstado] = useState<EstadoPaquete | ''>('')
  const [pagina, setPagina] = useState(1)
  const [creando, setCreando] = useState(false)
  const [pagando, setPagando] = useState<Paquete | null>(null)
  const [mensaje, setMensaje] = useState<string | null>(null)

  const especialidades = useEspecialidades()
  const paquetes = usePaquetes({
    paciente_id: paciente?.id_paciente, especialidad_id: especialidad, estado, page: pagina, page_size: TAMANO,
  })
  const lista = paquetes.data?.results ?? []

  return (
    <div data-testid="GUI-PAQUETES_001" className="space-y-4 p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Paquetes de Sesiones</h1>
          <p className="text-sm text-slate-500">Saldos, vigencia y adquisición de paquetes terapéuticos.</p>
        </div>
        {puedeCrear && (
          <Boton data-testid="BTN_NUEVO_PAQUETE_005" variante="primario" onClick={() => setCreando(true)}>
            Nuevo paquete
          </Boton>
        )}
      </header>

      <section aria-label="Filtros" data-testid="FILTROS_PAQUETES_005" className="grid gap-3 rounded-md border border-slate-200 bg-white p-3 md:grid-cols-4">
        <div className="md:col-span-2">
          <span className="text-xs text-slate-600">Paciente</span>
          <SelectorPaciente valor={paciente} onChange={(p) => { setPaciente(p); setPagina(1) }} />
        </div>
        <label className="text-xs text-slate-600">Especialidad
          <select data-testid="SEL_FILTRO_ESPECIALIDAD_005" className={claseInput} value={especialidad} onChange={(e) => { setEspecialidad(e.target.value); setPagina(1) }}>
            <option value="">Todas</option>
            {(especialidades.data ?? []).map((e) => <option key={e.id_especialidad} value={e.id_especialidad}>{e.nombre}</option>)}
          </select>
        </label>
        <label className="text-xs text-slate-600">Estado
          <select data-testid="SEL_FILTRO_ESTADO_PAQUETE_005" className={claseInput} value={estado} onChange={(e) => { setEstado(e.target.value as EstadoPaquete | ''); setPagina(1) }}>
            <option value="">Todos</option>
            {(Object.keys(ETIQUETA_PAQUETE) as EstadoPaquete[]).map((s) => <option key={s} value={s}>{ETIQUETA_PAQUETE[s]}</option>)}
          </select>
        </label>
      </section>

      {mensaje && <div role="status" data-testid="AVISO_PAQUETES_005" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-800">{mensaje}</div>}
      {paquetes.isError && <BloqueError error={interpretarError(paquetes.error)} testId="ERR_LISTA_PAQUETES_005" />}
      {paquetes.isLoading && <Cargando texto="Cargando paquetes…" />}
      {paquetes.isSuccess && lista.length === 0 && (
        <p data-testid="SIN_PAQUETES_005" className="rounded-md border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">
          No hay paquetes para los filtros seleccionados.
        </p>
      )}

      <div data-testid="LISTA_PAQUETES_005" className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {lista.map((p) => {
          const pct = porcentajeUsado(p.sesiones_restantes, p.sesiones_totales)
          const bajo = p.sesiones_restantes <= 1 && p.estado === 'ACTIVO'
          return (
            <article key={p.id_paquete} data-testid="CARD_PAQUETE_005" data-paquete-id={p.id_paquete} className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">{p.nombre_plan}</h2>
                  <p className="text-xs text-slate-500">{p.paciente_nombre} · {p.especialidad_nombre}</p>
                </div>
                <BadgePaquete estado={p.estado} testId="BADGE_ESTADO_PAQUETE_005" />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-xs text-slate-600">
                  <span>Sesiones restantes</span>
                  <span data-testid="TXT_SALDO_PAQUETE_005" className="font-semibold">{p.sesiones_restantes} / {p.sesiones_totales}</span>
                </div>
                <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="Saldo de sesiones" className="h-2 w-full overflow-hidden rounded bg-slate-200">
                  <div className={`h-full ${bajo ? 'bg-amber-500' : 'bg-teal-500'}`} style={{ width: `${pct}%` }} />
                </div>
              </div>
              <dl className="grid grid-cols-2 gap-1 text-xs text-slate-600">
                <dt>Vence</dt><dd className="text-right font-medium text-slate-900">{formatoFecha(p.fecha_vencimiento)}</dd>
                <dt>Precio de lista</dt><dd className="text-right">{soles(p.precio_lista)}</dd>
                <dt>Pagado</dt><dd className="text-right">{soles(p.monto_pagado)}</dd>
              </dl>
              {p.estado === 'PENDIENTE_PAGO' && puedeCobrar && (
                <Boton data-testid="BTN_PAGAR_PAQUETE_005" variante="primario" onClick={() => setPagando(p)}>Registrar pago</Boton>
              )}
            </article>
          )
        })}
      </div>
      <Paginador testId="PAG_PAQUETES_005" pagina={pagina} total={paquetes.data?.count ?? 0} tamano={TAMANO} onCambiar={setPagina} cargando={paquetes.isFetching} />

      {creando && (
        <ModalCrearPaquete
          onClose={() => setCreando(false)}
          onCreado={(p) => { setCreando(false); setMensaje(`Paquete «${p.nombre_plan}» creado: queda pendiente de pago.`) }}
        />
      )}
      {pagando && (
        <ModalRegistrarPago
          paqueteInicial={pagando}
          onClose={() => setPagando(null)}
          onRegistrado={(pago) => {
            setPagando(null)
            setMensaje(pago.validado ? 'Pago validado: el paquete está activo.' : 'Pago registrado: el paquete se activará al validarse el voucher.')
          }}
        />
      )}
    </div>
  )
}
