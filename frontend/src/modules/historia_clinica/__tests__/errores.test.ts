import { AxiosError, type AxiosResponse } from 'axios'
import { describe, expect, it } from 'vitest'
import { interpretarErrorHC } from '../errores'

const conRespuesta = (status: number, data: unknown) =>
  new AxiosError('fallo', 'ERR_BAD_REQUEST', undefined, undefined, { status, data } as AxiosResponse)

describe('interpretarErrorHC', () => {
  it('usa codigo/detalle del backend', () => {
    const e = interpretarErrorHC(conRespuesta(403, { codigo: 'EVOLUCION_CERRADA', detalle: 'La evolución está firmada.', extra: {} }))
    expect(e).toMatchObject({ codigo: 'EVOLUCION_CERRADA', titulo: 'La evolución está firmada.', status: 403, detalles: [] })
  })

  it('aplana extra.campos y los estados permitidos', () => {
    const e = interpretarErrorHC(
      conRespuesta(400, {
        codigo: 'DATOS_ESTRUCTURADOS_INVALIDOS',
        detalle: 'Datos inválidos.',
        extra: { campos: { peso_kg: 'Se esperaba un valor de tipo num.' } },
      }),
    )
    expect(e.detalles).toEqual(['peso_kg: Se esperaba un valor de tipo num.'])

    const t = interpretarErrorHC(conRespuesta(409, { codigo: 'TRANSICION_INVALIDA', detalle: 'No permitido.', extra: { permitidas: ['VALIDADA', 'RECHAZADA'] } }))
    expect(t.detalles).toEqual(['Estados permitidos: VALIDADA, RECHAZADA'])
  })

  it('entiende los errores de campo de DRF', () => {
    const e = interpretarErrorHC(conRespuesta(400, { titulo: ['Este campo es requerido.'] }))
    expect(e.titulo).toBe('Revise los datos ingresados.')
    expect(e.detalles).toEqual(['titulo: Este campo es requerido.'])
  })

  it('usa detail de DRF y mensajes por status', () => {
    expect(interpretarErrorHC(conRespuesta(400, { detail: 'Solicitud malformada.' })).titulo).toBe('Solicitud malformada.')
    expect(interpretarErrorHC(conRespuesta(401, {})).titulo).toMatch(/sesión expiró/)
    expect(interpretarErrorHC(conRespuesta(413, '')).titulo).toMatch(/demasiado grande/)
  })

  it('no expone detalles en errores 5xx', () => {
    const e = interpretarErrorHC(conRespuesta(500, { traza: 'secreto interno' }))
    expect(e.detalles).toEqual([])
  })

  it('detecta la falta de conexión', () => {
    const e = interpretarErrorHC(new AxiosError('Network Error', 'ERR_NETWORK'))
    expect(e.codigo).toBe('SIN_CONEXION')
    expect(e.status).toBeNull()
  })

  it('maneja errores no HTTP', () => {
    expect(interpretarErrorHC(new Error('boom')).titulo).toBe('boom')
    expect(interpretarErrorHC('algo').titulo).toBe('Ocurrió un error inesperado.')
  })
})
