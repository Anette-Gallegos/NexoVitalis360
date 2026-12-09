import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { axiosClient } from '../../api/axiosClient'
import { boton, Estado, Fecha, Filtros, Pagina, type Paginado, Paginador, panel, type Parametros, ruta, Tabla, useGobernanza } from './ui'

type Auditoria = {
  id_auditoria: number
  entidad_auditada: string
  id_registro_afectado: string
  operacion: string
  usuario: string | null
  ip_origen: string | null
  timestamp_utc: string
  payload_before: Record<string, unknown> | null
  payload_after: Record<string, unknown> | null
}

const opciones = (valores: string[]): [string, string][] => valores.map((valor) => [valor, valor])

export function AuditoriaPage() {
  const [pagina, cambiar] = useState(1)
  const [filtros, setFiltros] = useState<Parametros>({})
  const [id, setId] = useState<number>()
  const lista = useGobernanza<Paginado<Auditoria>>('/auditoria/', { ...filtros, page: pagina })
  const detalle = useGobernanza<Auditoria>(`/auditoria/${id}/`, {}, id !== undefined)
  return <Pagina titulo="Auditoría forense">
    <Filtros aplicar={(valores) => { setFiltros(valores); cambiar(1); setId(undefined) }} campos={[
      { id: 'fecha_desde', titulo: 'Desde', tipo: 'date' },
      { id: 'fecha_hasta', titulo: 'Hasta', tipo: 'date' },
      { id: 'usuario_responsable', titulo: 'UUID del usuario' },
      { id: 'entidad_auditada', titulo: 'Entidad' },
      { id: 'operacion', titulo: 'Operación', opciones: opciones(['INSERT', 'UPDATE', 'DELETE_LOGICO', 'STATE_CHG']) },
      { id: 'id_registro_afectado', titulo: 'UUID del registro' },
    ]} />
    <Estado error={lista.isError} cargando={lista.isLoading} vacio={lista.data?.count === 0} />
    {lista.data && <>
      <Tabla columnas={['Fecha', 'Usuario', 'Entidad', 'Operación', 'Detalle']}>
        {lista.data.results.map((fila) => <tr key={fila.id_auditoria}>
          <td><Fecha valor={fila.timestamp_utc} /></td><td>{fila.usuario ?? 'Sistema'}</td>
          <td>{fila.entidad_auditada}</td><td>{fila.operacion}</td>
          <td><button className={boton} onClick={() => setId(fila.id_auditoria)}>Comparar</button></td>
        </tr>)}
      </Tabla>
      <Paginador datos={lista.data} pagina={pagina} cambiar={cambiar} />
    </>}
    {id !== undefined && <section className={panel} aria-label="Comparación de auditoría">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Evento {id}</h2>
        <button className={boton} onClick={() => setId(undefined)}>Cerrar</button>
      </div>
      <Estado error={detalle.isError} cargando={detalle.isLoading} />
      {detalle.data && <Comparacion evento={detalle.data} />}
    </section>}
  </Pagina>
}

function Comparacion({ evento }: { evento: Auditoria }) {
  const antes = evento.payload_before ?? {}
  const despues = evento.payload_after ?? {}
  const campos = Array.from(new Set([...Object.keys(antes), ...Object.keys(despues)])).sort()
  return <>
    <p className="mb-3 break-all text-sm">{evento.id_registro_afectado} · IP {evento.ip_origen ?? 'Sin registro'} · <Fecha valor={evento.timestamp_utc} /></p>
    <Tabla columnas={['Campo', 'Antes', 'Después']}>
      {campos.map((campo) => {
        const previo = JSON.stringify(antes[campo])
        const nuevo = JSON.stringify(despues[campo])
        return <tr key={campo} className={previo !== nuevo ? 'bg-amber-50' : ''}>
          <th scope="row" className="text-left">{campo}</th>
          <td><code className="break-all">{previo ?? '—'}</code></td>
          <td><code className="break-all">{nuevo ?? '—'}</code></td>
        </tr>
      })}
    </Tabla>
  </>
}

type Notificacion = {
  id_notificacion: string
  codigo_cita: string
  estado_envio: string
  canal: string
  tipo_evento: string
  intentos: number
  fecha_programada: string
}

export function NotificacionesPage() {
  const [pagina, cambiar] = useState(1)
  const [filtros, setFiltros] = useState<Parametros>({})
  const lista = useGobernanza<Paginado<Notificacion>>('/notificaciones/', { ...filtros, page: pagina })
  const cache = useQueryClient()
  const reintentar = useMutation({
    mutationFn: (id: string) => axiosClient.post(`${ruta}/notificaciones/${id}/reintentar/`),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['gobernanza', '/notificaciones/'] }),
  })
  return <Pagina titulo="Monitor de notificaciones">
    <Filtros aplicar={(valores) => { setFiltros(valores); cambiar(1) }} campos={[
      { id: 'estado_envio', titulo: 'Estado', opciones: opciones(['PENDIENTE', 'ENVIADO', 'ENTREGADO', 'FALLIDO']) },
      { id: 'tipo_evento', titulo: 'Evento', opciones: opciones(['CONFIRMACION', 'RECORDATORIO_24H', 'REPROGRAMACION', 'CANCELACION', 'ALERTA_ROJA', 'ENCUESTA', 'ALERTA_CALIDAD']) },
      { id: 'canal', titulo: 'Canal', opciones: opciones(['WHATSAPP', 'EMAIL', 'SMS']) },
      { id: 'cita_id', titulo: 'UUID de la cita' },
    ]} />
    <Estado error={lista.isError || reintentar.isError} cargando={lista.isLoading} vacio={lista.data?.count === 0} />
    {reintentar.isSuccess && <p role="status" className="text-sm text-teal-800">El reenvío quedó en cola.</p>}
    {lista.data && <>
      <Tabla columnas={['Cita', 'Evento', 'Canal', 'Estado', 'Intentos', 'Programación', 'Acción']}>
        {lista.data.results.map((fila) => <tr key={fila.id_notificacion}>
          <td>{fila.codigo_cita}</td><td>{fila.tipo_evento}</td><td>{fila.canal}</td>
          <td className={fila.estado_envio === 'FALLIDO' ? 'font-semibold text-red-700' : ''}>{fila.estado_envio}</td>
          <td>{fila.intentos}</td><td><Fecha valor={fila.fecha_programada} /></td>
          <td>{fila.estado_envio === 'FALLIDO' && <button className={boton} disabled={reintentar.isPending} onClick={() => reintentar.mutate(fila.id_notificacion)}>Reenviar</button>}</td>
        </tr>)}
      </Tabla>
      <Paginador datos={lista.data} pagina={pagina} cambiar={cambiar} />
    </>}
  </Pagina>
}
