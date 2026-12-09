import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { axiosClient } from '../../api/axiosClient'
import { useAuth } from '../../auth/AuthContext'
import { boton, campo, Campo, Estado, Filtros, Pagina, type Paginado, Paginador, panel, type Parametros, ruta, Tabla, useGobernanza } from './ui'

type Usuario = { id_usuario: string; username: string; email: string; nombre: string | null; id_rol: string; id_persona: string | null; activo: boolean }
type Rol = { id_rol: string; nombre_rol: string }
type Permiso = { id_permiso: string; codigo_permiso: string; descripcion: string; modulo: string; asignado: boolean }

const datosUsuario = z.object({
  username: z.string().trim().min(1).max(150),
  email: z.string().email(),
  id_rol: z.string().uuid(),
  id_persona: z.union([z.string().uuid(), z.literal('')]).transform((valor) => valor || null),
  password: z.union([z.string().min(10).max(128), z.literal('')]).transform((valor) => valor || undefined),
})

export function SeguridadPage() {
  const [pagina, cambiar] = useState(1)
  const [filtros, setFiltros] = useState<Parametros>({})
  const [editor, setEditor] = useState<Usuario | 'nuevo' | null>(null)
  const { user: usuario } = useAuth()
  const roles = useGobernanza<Rol[]>('/roles/')
  const lista = useGobernanza<Paginado<Usuario>>('/usuarios/', { ...filtros, page: pagina })
  const cache = useQueryClient()
  const cambiarEstado = useMutation({
    mutationFn: (fila: Usuario) => axiosClient.post(`${ruta}/usuarios/${fila.id_usuario}/toggle-activo/`, { activo: !fila.activo }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['gobernanza', '/usuarios/'] }),
  })

  return <Pagina titulo="Usuarios y control de acceso">
    <Filtros aplicar={(valores) => { setFiltros(valores); cambiar(1) }} campos={[
      { id: 'search', titulo: 'Usuario, correo, documento o nombre' },
      { id: 'id_rol', titulo: 'Rol', opciones: roles.data?.map((rol) => [rol.id_rol, rol.nombre_rol]) ?? [] },
      { id: 'activo', titulo: 'Estado', opciones: [['true', 'Activos'], ['false', 'Suspendidos']] },
    ]} />
    <button className={boton} disabled={!roles.data?.length} onClick={() => setEditor('nuevo')}>Crear usuario</button>
    <Estado error={roles.isError || lista.isError || cambiarEstado.isError} cargando={lista.isLoading} vacio={lista.data?.count === 0} />
    {lista.data && <>
      <Tabla columnas={['Usuario', 'Correo', 'Rol', 'Estado', 'Acciones']}>
        {lista.data.results.map((fila) => <tr key={fila.id_usuario}>
          <td><strong>{fila.username}</strong>{fila.nombre && <div>{fila.nombre}</div>}</td><td>{fila.email}</td>
          <td>{roles.data?.find((rol) => rol.id_rol === fila.id_rol)?.nombre_rol ?? '—'}</td>
          <td>{fila.activo ? 'Activo' : 'Suspendido'}</td>
          <td className="space-x-2">
            <button className={boton} onClick={() => setEditor(fila)}>Editar</button>
            {usuario?.id_usuario !== fila.id_usuario && <button className={boton} disabled={cambiarEstado.isPending}
              onClick={() => cambiarEstado.mutate(fila)}>{fila.activo ? 'Suspender' : 'Reactivar'}</button>}
          </td>
        </tr>)}
      </Tabla>
      <Paginador datos={lista.data} pagina={pagina} cambiar={cambiar} />
    </>}
    {editor && roles.data && <Editor key={editor === 'nuevo' ? editor : editor.id_usuario}
      fila={editor === 'nuevo' ? undefined : editor} roles={roles.data} cerrar={() => setEditor(null)} />}
    {roles.data && <Matriz roles={roles.data} />}
  </Pagina>
}

function Editor({ fila, roles, cerrar }: { fila?: Usuario; roles: Rol[]; cerrar: () => void }) {
  const cache = useQueryClient()
  const { user: usuario } = useAuth()
  const cuentaActual = fila && fila.id_usuario === usuario?.id_usuario
  const [invalido, setInvalido] = useState(false)
  const guardar = useMutation({
    mutationFn: (datos: z.output<typeof datosUsuario>) => fila
      ? axiosClient.patch(`${ruta}/usuarios/${fila.id_usuario}/`, datos)
      : axiosClient.post(`${ruta}/usuarios/`, datos),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ['gobernanza', '/usuarios/'] })
      cerrar()
    },
  })
  return <form className={`${panel} grid gap-3 sm:grid-cols-2`} onSubmit={(evento) => {
    evento.preventDefault()
    const datos = Object.fromEntries(new FormData(evento.currentTarget))
    if (cuentaActual) datos.id_rol = fila.id_rol
    const resultado = datosUsuario.safeParse(datos)
    const error = !resultado.success || (!fila && !resultado.data.password)
    setInvalido(error)
    if (!error && resultado.success) guardar.mutate(resultado.data)
  }}>
    <h2 className="text-lg font-semibold sm:col-span-2">{fila ? 'Edición de usuario' : 'Alta de usuario'}</h2>
    <Campo titulo="Usuario"><input name="username" className={campo} defaultValue={fila?.username} required maxLength={150} /></Campo>
    <Campo titulo="Correo"><input name="email" type="email" className={campo} defaultValue={fila?.email} required /></Campo>
    <Campo titulo="Rol"><select name="id_rol" className={campo} defaultValue={fila?.id_rol ?? ''} required disabled={!!cuentaActual}>
      <option value="" disabled>Selección de rol</option>
      {roles.map((rol) => <option key={rol.id_rol} value={rol.id_rol}>{rol.nombre_rol}</option>)}
    </select></Campo>
    <Campo titulo="UUID de persona (opcional)"><input name="id_persona" className={campo} defaultValue={fila?.id_persona ?? ''} /></Campo>
    <Campo titulo={fila ? 'Nueva contraseña (opcional)' : 'Contraseña'}><input name="password" type="password" autoComplete="new-password"
      className={campo} minLength={10} maxLength={128} required={!fila} /></Campo>
    <div className="flex items-end gap-2">
      <button className={boton} disabled={guardar.isPending}>Guardar usuario</button>
      <button type="button" onClick={cerrar} className="rounded border px-4 py-2 text-sm">Cancelar</button>
    </div>
    <Estado error={invalido || guardar.isError} />
  </form>
}

function Matriz({ roles }: { roles: Rol[] }) {
  const [rol, setRol] = useState('')
  const [cambios, setCambios] = useState<Record<string, boolean>>({})
  const endpoint = `/roles/${rol}/permisos/`
  const consulta = useGobernanza<Permiso[]>(endpoint, {}, !!rol)
  const cache = useQueryClient()
  const guardar = useMutation({
    mutationFn: (permisos: string[]) => axiosClient.put(ruta + endpoint, { permisos }),
    onSuccess: ({ data }) => {
      cache.setQueryData(['gobernanza', endpoint, {}], data)
      setCambios({})
      void cache.invalidateQueries({ queryKey: ['auth', 'me'] })
    },
  })
  const catalogo = consulta.data ?? []
  const modulos = Array.from(new Set(catalogo.map((permiso) => permiso.modulo)))
  return <section className={`${panel} space-y-3`}>
    <h2 className="text-lg font-semibold">Matriz de permisos</h2>
    <div className="max-w-sm"><Campo titulo="Rol">
      <select className={campo} value={rol} disabled={guardar.isPending} onChange={(evento) => {
        setRol(evento.target.value)
        setCambios({})
        guardar.reset()
      }}>
        <option value="">Selección de rol</option>
        {roles.map((fila) => <option key={fila.id_rol} value={fila.id_rol}>{fila.nombre_rol}</option>)}
      </select>
    </Campo></div>
    <Estado error={consulta.isError || guardar.isError} cargando={consulta.isLoading} />
    {modulos.map((modulo) => <fieldset key={modulo} className="rounded border px-3 py-2">
      <legend className="px-2 text-sm font-semibold">{modulo}</legend>
      {catalogo.filter((permiso) => permiso.modulo === modulo).map((permiso) =>
        <label className="flex items-center gap-2 py-1 text-sm" key={permiso.id_permiso}>
          <input type="checkbox" checked={cambios[permiso.id_permiso] ?? permiso.asignado} disabled={guardar.isPending}
            onChange={(evento) => setCambios({ ...cambios, [permiso.id_permiso]: evento.target.checked })} />
          {permiso.descripcion} <code className="text-xs text-slate-500">{permiso.codigo_permiso}</code>
        </label>)}
    </fieldset>)}
    {catalogo.length > 0 && <button className={boton} disabled={guardar.isPending || !Object.keys(cambios).length}
      onClick={() => guardar.mutate(catalogo.filter((permiso) => cambios[permiso.id_permiso] ?? permiso.asignado).map((permiso) => permiso.id_permiso))}>
      Guardar matriz RBAC
    </button>}
    {guardar.isSuccess && <p role="status" className="text-sm text-teal-800">La matriz se guardó.</p>}
  </section>
}
