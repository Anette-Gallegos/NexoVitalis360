import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { axiosClient } from '../../api/axiosClient'
import { boton, Estado, Filtros, Pagina, panel, type Parametros, ruta, Tabla, useGobernanza } from './ui'

type Resumen = {
  ocupacion: number | null
  ausentismo: number | null
  ingresos: number
  honorarios: number
  csat: number | null
  csat_atencion: number | null
  csat_plataforma: number | null
  encuestas_respondidas: number
  alertas_rojas: number
}
type Series = {
  mensual: { mes: string; ingresos: number; honorarios: number }[]
  estados: Record<string, number>
  demanda: { especialidad: string; total: number }[]
  riesgos: Record<string, number>
}

const soles = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' })

export function BIPage() {
  const [filtros, setFiltros] = useState<Parametros>({})
  const resumen = useGobernanza<Resumen>('/bi/resumen-kpis/', filtros)
  const series = useGobernanza<Series>('/bi/series-mensuales/', filtros)
  const exportar = useMutation({
    mutationFn: async (formato: 'xlsx' | 'pdf') => {
      const { data } = await axiosClient.get<Blob>(ruta + '/bi/exportar-reporte/', {
        params: { ...filtros, formato }, responseType: 'blob',
      })
      const url = URL.createObjectURL(data)
      const enlace = document.createElement('a')
      enlace.href = url
      enlace.download = `reporte-gerencial.${formato}`
      enlace.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    },
  })
  const kpis = resumen.data
  return <Pagina titulo="BI gerencial">
    <Filtros aplicar={setFiltros} campos={[
      { id: 'fecha_desde', titulo: 'Desde', tipo: 'date' },
      { id: 'fecha_hasta', titulo: 'Hasta', tipo: 'date' },
      { id: 'area_clinica', titulo: 'Área clínica', opciones: [['MEDICINA', 'Medicina'], ['NUTRICION', 'Nutrición'], ['PSICOLOGIA', 'Psicología'], ['LENGUAJE', 'Lenguaje'], ['ESTIMULACION', 'Estimulación']] },
      { id: 'id_especialidad', titulo: 'UUID de la especialidad' },
      { id: 'id_especialista', titulo: 'UUID del especialista' },
      { id: 'modalidad', titulo: 'Modalidad', opciones: [['PRESENCIAL', 'Presencial'], ['VIRTUAL', 'Virtual'], ['DOMICILIO', 'Domicilio']] },
    ]} />
    <div className="flex gap-2">
      <button className={boton} disabled={exportar.isPending || !kpis} onClick={() => exportar.mutate('xlsx')}>Exportar Excel</button>
      <button className={boton} disabled={exportar.isPending || !kpis} onClick={() => exportar.mutate('pdf')}>Exportar PDF</button>
    </div>
    <Estado error={resumen.isError || series.isError || exportar.isError} cargando={resumen.isLoading || series.isLoading} />
    {kpis && <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {[
        ['Ocupación de agenda', kpis.ocupacion == null ? 'Sin datos' : `${kpis.ocupacion} %`],
        ['Ausentismo', kpis.ausentismo == null ? 'Sin datos' : `${kpis.ausentismo} %`],
        ['Ingresos facturados', soles.format(kpis.ingresos)],
        ['Honorarios liquidados', soles.format(kpis.honorarios)],
        ['Satisfacción (CSAT)', kpis.csat == null ? 'No disponible' : `${kpis.csat} / 5`],
        ['Pacientes con alerta roja', kpis.alertas_rojas],
      ].map(([etiqueta, valor]) => <div className={panel} key={etiqueta}>
        <dt className="text-sm text-slate-600">{etiqueta}</dt>
        <dd className="mt-1 text-xl font-semibold tabular-nums">{valor}</dd>
        {etiqueta === 'Satisfacción (CSAT)' && kpis.csat != null && (
          <dd className="mt-1 text-sm text-slate-600">
            Atención {kpis.csat_atencion} · Plataforma {kpis.csat_plataforma} · Respuestas {kpis.encuestas_respondidas}
          </dd>
        )}
      </div>)}
    </dl>}
    {series.data && <Graficos datos={series.data} />}
  </Pagina>
}

function Graficos({ datos }: { datos: Series }) {
  const maximo = Math.max(1, ...datos.mensual.flatMap((fila) => [fila.ingresos, fila.honorarios]))
  return <div className="grid gap-4 lg:grid-cols-2">
    <section className={`${panel} lg:col-span-2`}>
      <h2 className="mb-3 font-semibold">Ingresos y honorarios por mes</h2>
      <div className="space-y-3">
        {datos.mensual.map((fila) => <div key={fila.mes} className="grid gap-2 sm:grid-cols-[5rem_1fr_1fr]">
          <span className="text-sm font-medium">{fila.mes}</span>
          <Barra label={`Ingresos · ${soles.format(fila.ingresos)}`} valor={fila.ingresos} maximo={maximo} />
          <Barra label={`Honorarios · ${soles.format(fila.honorarios)}`} valor={fila.honorarios} maximo={maximo} color="bg-indigo-500" />
        </div>)}
        <Estado vacio={!datos.mensual.length} />
      </div>
    </section>
    <Barras titulo="Distribución de citas" filas={Object.entries(datos.estados)} />
    <Barras titulo="Demanda por especialidad" filas={datos.demanda.map((fila) => [fila.especialidad, fila.total])} />
    <section className={`${panel} lg:col-span-2`}>
      <h2 className="mb-3 font-semibold">Alertas rojas por condición</h2>
      <Tabla columnas={['Condición', 'Pacientes']}>{Object.entries(datos.riesgos).map(([riesgo, total]) =>
        <tr key={riesgo}><td>{riesgo}</td><td>{total}</td></tr>)}</Tabla>
      <Estado vacio={!Object.keys(datos.riesgos).length} />
    </section>
  </div>
}

function Barras({ titulo, filas }: { titulo: string; filas: [string, number][] }) {
  const maximo = Math.max(1, ...filas.map(([, valor]) => valor))
  return <section className={`${panel} space-y-3`}>
    <h2 className="font-semibold">{titulo}</h2>
    {filas.map(([etiqueta, valor]) => <Barra key={etiqueta} label={`${etiqueta} · ${valor}`} valor={valor} maximo={maximo} />)}
    <Estado vacio={!filas.length} />
  </section>
}

function Barra({ label, valor, maximo, color = 'bg-teal-600' }: { label: string; valor: number; maximo: number; color?: string }) {
  return <div className="space-y-1 text-sm">
    <span>{label}</span>
    <div aria-hidden="true" className="h-2 overflow-hidden rounded bg-slate-100">
      <div className={`h-full rounded ${color}`} style={{ width: `${Math.max(0, valor / maximo * 100)}%` }} />
    </div>
  </div>
}
