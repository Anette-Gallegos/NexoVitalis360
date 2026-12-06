import { AxiosError, type AxiosResponse } from 'axios'
import { describe, expect, it } from 'vitest'
import { interpretarError } from '../errors'

function errorHttp(status: number, data: unknown) {
  const respuesta = { status, data, statusText: '', headers: {}, config: {} } as unknown as AxiosResponse
  return new AxiosError('fallo', 'ERR_BAD_REQUEST', undefined, undefined, respuesta)
}

describe('interpretarError', () => {
  it('409 por lock ajeno: mensaje claro y marca de concurrencia', () => {
    const e = interpretarError(errorHttp(409, { codigo: 'HORARIO_LOCK_AJENO', detalle: 'x' }))
    expect(e.status).toBe(409)
    expect(e.codigo).toBe('HORARIO_LOCK_AJENO')
    expect(e.esConcurrencia).toBe(true)
    expect(e.titulo).toContain('Otra persona está reservando')
  })

  it('422 de precondiciones: lista los fallos', () => {
    const e = interpretarError(
      errorHttp(422, {
        codigo: 'SIN_CONSENTIMIENTO',
        detalle: 'Falta consentimiento: GENERAL',
        fallos: ['SIN_CONSENTIMIENTO: Falta consentimiento: GENERAL', 'SIN_PRETRIAJE: No existe pre-triaje'],
      }),
    )
    expect(e.esConcurrencia).toBe(false)
    expect(e.titulo).toContain('consentimiento informado')
    expect(e.detalles).toContain('SIN_PRETRIAJE: No existe pre-triaje')
  })

  it('código desconocido: usa el detalle del servidor como título', () => {
    const e = interpretarError(errorHttp(422, { codigo: 'NUEVO_CODIGO', detalle: 'Mensaje del servidor' }))
    expect(e.titulo).toBe('Mensaje del servidor')
  })

  it('400 de campos: aplana los errores de DRF', () => {
    const e = interpretarError(errorHttp(400, { nombre: ['Ya existe una especialidad con este nombre.'] }))
    expect(e.titulo).toBe('Revise los datos ingresados.')
    expect(e.detalles).toEqual(['nombre: Ya existe una especialidad con este nombre.'])
  })

  it('403, 404 y 5xx tienen mensajes propios', () => {
    expect(interpretarError(errorHttp(403, { detail: 'x' })).titulo).toContain('No tiene permisos')
    expect(interpretarError(errorHttp(404, {})).titulo).toContain('no existe')
    expect(interpretarError(errorHttp(500, '<html>')).titulo).toContain('Error interno')
  })

  it('sin respuesta del servidor: SIN_CONEXION', () => {
    const e = interpretarError(new AxiosError('Network Error', 'ERR_NETWORK'))
    expect(e.codigo).toBe('SIN_CONEXION')
    expect(e.status).toBeNull()
  })

  it('un error que no es de Axios no revienta', () => {
    const e = interpretarError(new Error('boom'))
    expect(e.status).toBeNull()
    expect(e.codigo).toBeNull()
  })
})
