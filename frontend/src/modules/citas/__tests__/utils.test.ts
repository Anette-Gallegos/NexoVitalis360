import { describe, expect, it } from 'vitest'
import { ahoraLima, formatoMmSs, lunesDe, minutosDe, sumarDias } from '../utils'

describe('fechas', () => {
  it('sumarDias cruza meses y años', () => {
    expect(sumarDias('2026-12-30', 3)).toBe('2027-01-02')
    expect(sumarDias('2026-12-14', -14)).toBe('2026-11-30')
  })

  it('lunesDe devuelve el lunes de la semana (el domingo pertenece a la semana anterior)', () => {
    expect(lunesDe('2026-12-14')).toBe('2026-12-14') // lunes
    expect(lunesDe('2026-12-17')).toBe('2026-12-14') // jueves
    expect(lunesDe('2026-12-20')).toBe('2026-12-14') // domingo
  })

  it('ahoraLima aplica UTC-5 y puede cambiar de día', () => {
    expect(ahoraLima(Date.parse('2026-12-14T03:30:00Z'))).toEqual({ fecha: '2026-12-13', minutos: 22 * 60 + 30 })
  })

  it('minutosDe convierte HH:MM', () => {
    expect(minutosDe('08:30')).toBe(510)
  })
})

describe('formatoMmSs (contador del bloqueo)', () => {
  it('formatea el TTL de 600 s y los segundos sueltos', () => {
    expect(formatoMmSs(600)).toBe('10:00')
    expect(formatoMmSs(59)).toBe('00:59')
    expect(formatoMmSs(0)).toBe('00:00')
  })
})
