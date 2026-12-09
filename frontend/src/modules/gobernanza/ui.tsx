import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { axiosClient } from '../../api/axiosClient'

export const campo = 'w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm'
export const boton = 'rounded-md bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50'
export const panel = 'rounded-lg border border-slate-200 bg-white p-4'
export const ruta = '/gobernanza'

export type Parametros = Record<string, string | number>
export type Paginado<T> = { results: T[]; count: number; next: string | null; previous: string | null }

export function useGobernanza<T>(endpoint: string, params: Parametros = {}, enabled = true) {
  return useQuery({
    queryKey: ['gobernanza', endpoint, params],
    queryFn: async () => (await axiosClient.get<T>(ruta + endpoint, { params })).data,
    enabled,
    retry: false,
  })
}

export function Fecha({ valor }: { valor: string }) {
  return <time dateTime={valor}>{new Date(valor).toLocaleString('es-PE', { timeZone: 'UTC' })} UTC</time>
}

export function Campo({ titulo, children }: { titulo: string; children: ReactNode }) {
  return <label className="block text-sm font-medium text-slate-700">
    <span className="mb-1 block">{titulo}</span>
    {children}
  </label>
}

export function Pagina({ titulo, children }: { titulo: string; children: ReactNode }) {
  return <section className="space-y-5">
    <h1 className="text-2xl font-semibold text-slate-900">{titulo}</h1>
    {children}
  </section>
}

export function Estado({ error, cargando, vacio }: { error?: boolean; cargando?: boolean; vacio?: boolean }) {
  if (error) return <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-800">La operación no se pudo completar. Se requiere revisar los permisos o los datos ingresados.</p>
  if (cargando) return <p role="status" className="text-sm text-slate-600">Cargando…</p>
  if (vacio) return <p className="p-3 text-sm text-slate-600">Sin resultados para estos filtros.</p>
  return null
}

export function Tabla({ columnas, children }: { columnas: string[]; children: ReactNode }) {
  return <div className="overflow-auto rounded-lg border border-slate-200 bg-white">
    <table className="w-full text-left text-sm [&_td]:px-3 [&_td]:py-2 [&_th]:px-3 [&_th]:py-3">
      <thead className="bg-slate-100 text-slate-700"><tr>{columnas.map((columna) => <th scope="col" key={columna}>{columna}</th>)}</tr></thead>
      <tbody className="divide-y divide-slate-100">{children}</tbody>
    </table>
  </div>
}

export function Paginador({ datos, pagina, cambiar }: { datos: Paginado<unknown>; pagina: number; cambiar: (n: number) => void }) {
  return <div className="flex flex-wrap items-center gap-3 text-sm">
    <button className={boton} disabled={!datos.previous} onClick={() => cambiar(pagina - 1)}>Anterior</button>
    <span>Página {pagina} · {datos.count} registros</span>
    <button className={boton} disabled={!datos.next} onClick={() => cambiar(pagina + 1)}>Siguiente</button>
  </div>
}

export function Filtros({ campos, aplicar }: { campos: { id: string; titulo: string; tipo?: string; opciones?: [string, string][] }[]; aplicar: (filtros: Parametros) => void }) {
  return <form className={`${panel} grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-4`} onSubmit={(evento) => {
    evento.preventDefault()
    const valores = new FormData(evento.currentTarget)
    aplicar(Object.fromEntries(Array.from(valores, ([clave, valor]) => [clave, String(valor).trim()]).filter(([, valor]) => valor)))
  }}>
    {campos.map(({ id, titulo, tipo, opciones }) => <Campo key={id} titulo={titulo}>
      {opciones ? <select className={campo} name={id}>
        <option value="">Todos</option>
        {opciones.map(([valor, etiqueta]) => <option key={valor} value={valor}>{etiqueta}</option>)}
      </select> : <input className={campo} type={tipo ?? 'text'} name={id} />}
    </Campo>)}
    <button className={boton}>Aplicar filtros</button>
  </form>
}
