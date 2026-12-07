import { describe, expect, it } from 'vitest'
import { PLANTILLAS, construirDatos, valoresDatosIniciales } from '../plantillas'

describe('construirDatos', () => {
  const lenguaje = PLANTILLAS.LENGUAJE
  const medicina = PLANTILLAS.MEDICINA
  const psicologia = PLANTILLAS.PSICOLOGIA

  it('omite los campos vacíos y recorta los textos', () => {
    const { datos, errores } = construirDatos(lenguaje, { nivel_comprension: '  Adecuado  ', fluidez: '' })
    expect(errores).toEqual({})
    expect(datos).toEqual({ nivel_comprension: 'Adecuado' })
  })

  it('convierte números y acepta coma decimal', () => {
    const { datos, errores } = construirDatos(medicina, { peso_kg: '18,5', temperatura_c: '37.2', frecuencia_cardiaca: '96' })
    expect(errores).toEqual({})
    expect(datos).toEqual({ peso_kg: 18.5, temperatura_c: 37.2, frecuencia_cardiaca: 96 })
  })

  it('rechaza números inválidos y enteros con decimales', () => {
    const { datos, errores } = construirDatos(medicina, { peso_kg: 'abc', saturacion_o2: '97.5' })
    expect(errores.peso_kg).toMatch(/número válido/)
    expect(errores.saturacion_o2).toMatch(/entero/)
    expect(datos).toEqual({})
  })

  it('rechaza textos de más de 2000 caracteres', () => {
    const { errores } = construirDatos(lenguaje, { nivel_expresion: 'x'.repeat(2001) })
    expect(errores.nivel_expresion).toMatch(/2000/)
  })

  it('solo envía los booleanos marcados', () => {
    expect(construirDatos(psicologia, { ideacion_suicida: true }).datos).toEqual({ ideacion_suicida: true })
    expect(construirDatos(psicologia, { ideacion_suicida: false }).datos).toEqual({})
  })

  it('ignora claves que no pertenecen a la plantilla', () => {
    expect(construirDatos(lenguaje, { campo_inventado: 'x' }).datos).toEqual({})
  })
})

describe('valoresDatosIniciales', () => {
  it('rellena con cadenas vacías y false cuando no hay datos', () => {
    const v = valoresDatosIniciales(PLANTILLAS.PSICOLOGIA, undefined)
    expect(v.estado_animo).toBe('')
    expect(v.ideacion_suicida).toBe(false)
  })

  it('convierte los valores guardados a texto del formulario', () => {
    const v = valoresDatosIniciales(PLANTILLAS.NUTRICION, { peso_kg: 18.5 })
    expect(v.peso_kg).toBe('18.5')
  })
})
