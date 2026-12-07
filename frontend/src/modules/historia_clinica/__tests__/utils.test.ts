import { describe, expect, it } from 'vitest'
import { permisosHC } from '../permisos'
import { formatoBytes, formatoFechaCivil, msRestantes, textoRestante } from '../utils'

describe('contador de la ventana de 72 h', () => {
  it('formatea horas y minutos', () => {
    expect(textoRestante(71 * 3_600_000 + 5 * 60_000)).toBe('71 h 05 min')
    expect(textoRestante(45 * 60_000)).toBe('45 min')
  })

  it('indica vencida en cero o negativo', () => {
    expect(textoRestante(0)).toBe('vencida')
    expect(textoRestante(-1000)).toBe('vencida')
  })

  it('calcula los milisegundos restantes', () => {
    const ahora = Date.parse('2026-02-05T12:00:00Z')
    expect(msRestantes('2026-02-05T13:00:00Z', ahora)).toBe(3_600_000)
  })
})

describe('formatoFechaCivil', () => {
  it('no desfasa el día al parsear YYYY-MM-DD', () => {
    expect(formatoFechaCivil('2026-02-05')).toContain('5')
    expect(formatoFechaCivil('2026-02-05')).toMatch(/2026/)
  })

  it('devuelve un guion si no hay fecha', () => {
    expect(formatoFechaCivil(null)).toBe('—')
  })
})

describe('formatoBytes', () => {
  it('escala unidades', () => {
    expect(formatoBytes(512)).toBe('512 B')
    expect(formatoBytes(2048)).toBe('2.0 KB')
    expect(formatoBytes(5 * 1024 * 1024)).toBe('5.0 MB')
  })
})

describe('permisosHC', () => {
  it('el Apoderado/Paciente no accede', () => {
    expect(permisosHC('Apoderado/Paciente').puedeAcceder).toBe(false)
    expect(permisosHC('').puedeAcceder).toBe(false)
  })

  it('la Secretaria no ve contenido clínico pero gestiona derivaciones', () => {
    const p = permisosHC('Administrador/Secretaria')
    expect(p).toMatchObject({ puedeAcceder: true, veContenidoClinico: false, puedeGestionarDerivaciones: true, esEspecialista: false })
  })

  it('solo el especialista escribe contenido clínico', () => {
    expect(permisosHC('Especialista Clínico')).toMatchObject({ esEspecialista: true, veContenidoClinico: true, puedeGestionarDerivaciones: false })
    expect(permisosHC('Gerente General').esEspecialista).toBe(false)
  })
})
