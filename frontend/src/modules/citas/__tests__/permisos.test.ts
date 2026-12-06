import { describe, expect, it } from 'vitest'
import { ROL, areasPermitidas, evaluarVentana, puedeReprogramar, transicionesPermitidas } from '../permisos'

const lima = (iso: string) => Date.parse(`${iso}-05:00`) // Perú es UTC-5 todo el año
const FECHA = '2026-12-14'

describe('evaluarVentana (regla de reprogramación)', () => {
  it('con más de 24 h es NORMAL', () => {
    const v = evaluarVentana(FECHA, '15:00:00', ROL.SECRETARIA, lima('2026-12-10T08:00:00'))
    expect(v.estado).toBe('NORMAL')
    expect(v.minMotivo).toBe(3)
  })

  it('exactamente 24 h sigue siendo NORMAL', () => {
    expect(evaluarVentana(FECHA, '15:00:00', ROL.SECRETARIA, lima('2026-12-13T15:00:00')).estado).toBe('NORMAL')
  })

  it('menos de 24 h, mismo día, antes de las 08:00 y rol autorizado: EXCEPCION con motivo de 15', () => {
    const v = evaluarVentana(FECHA, '15:00:00', ROL.GERENTE, lima('2026-12-14T06:30:00'))
    expect(v.estado).toBe('EXCEPCION')
    expect(v.minMotivo).toBe(15)
  })

  it('la excepción exige rol Gerente o Secretaria', () => {
    const v = evaluarVentana(FECHA, '15:00:00', ROL.ADMIN_MEDICINA, lima('2026-12-14T06:30:00'))
    expect(v.estado).toBe('BLOQUEADA')
    expect(v.minMotivo).toBe(15)
  })

  it('a las 08:00 en punto ya no aplica la excepción', () => {
    expect(evaluarVentana(FECHA, '15:00:00', ROL.GERENTE, lima('2026-12-14T08:00:00')).estado).toBe('BLOQUEADA')
    expect(evaluarVentana(FECHA, '15:00:00', ROL.GERENTE, lima('2026-12-14T09:00:00')).estado).toBe('BLOQUEADA')
  })

  it('la víspera no cuenta como mismo día aunque falten menos de 24 h', () => {
    const v = evaluarVentana(FECHA, '07:00:00', ROL.GERENTE, lima('2026-12-13T20:00:00'))
    expect(v.estado).toBe('BLOQUEADA')
  })

  it('una cita ya iniciada no se reprograma', () => {
    const v = evaluarVentana(FECHA, '15:00:00', ROL.GERENTE, lima('2026-12-14T16:00:00'))
    expect(v.estado).toBe('BLOQUEADA')
    expect(v.mensaje).toContain('ya inició')
  })
})

describe('transicionesPermitidas', () => {
  it('el administrador ve el grafo sin REPROGRAMADA (tiene su propio flujo)', () => {
    expect(transicionesPermitidas(ROL.GERENTE, 'PENDIENTE')).toEqual(['CONFIRMADA', 'CANCELADA'])
  })

  it('el especialista solo inicia, cierra o marca inasistencia', () => {
    expect(transicionesPermitidas(ROL.ESPECIALISTA, 'CONFIRMADA')).toEqual(['EN_ATENCION', 'NO_ASISTIO'])
    expect(transicionesPermitidas(ROL.ESPECIALISTA, 'EN_ATENCION')).toEqual(['ATENDIDA'])
  })

  it('el apoderado solo cancela', () => {
    expect(transicionesPermitidas(ROL.APODERADO, 'CONFIRMADA')).toEqual(['CANCELADA'])
    expect(transicionesPermitidas(ROL.APODERADO, 'EN_ATENCION')).toEqual([])
  })

  it('los estados terminales y los roles desconocidos no tienen acciones', () => {
    for (const estado of ['ATENDIDA', 'CANCELADA', 'REPROGRAMADA', 'NO_ASISTIO'] as const) {
      expect(transicionesPermitidas(ROL.GERENTE, estado)).toEqual([])
    }
    expect(transicionesPermitidas('Rol inventado', 'PENDIENTE')).toEqual([])
    expect(transicionesPermitidas(undefined, 'PENDIENTE')).toEqual([])
  })
})

describe('puedeReprogramar', () => {
  it('solo administrativos y apoderado, y solo desde PENDIENTE o CONFIRMADA', () => {
    expect(puedeReprogramar(ROL.SECRETARIA, 'PENDIENTE')).toBe(true)
    expect(puedeReprogramar(ROL.APODERADO, 'CONFIRMADA')).toBe(true)
    expect(puedeReprogramar(ROL.ESPECIALISTA, 'CONFIRMADA')).toBe(false)
    expect(puedeReprogramar(ROL.GERENTE, 'EN_ATENCION')).toBe(false)
  })
})

describe('areasPermitidas', () => {
  it('Gerente y Secretaria gestionan todas; un admin de área, solo la suya', () => {
    expect(areasPermitidas(ROL.GERENTE)).toHaveLength(5)
    expect(areasPermitidas(ROL.SECRETARIA)).toHaveLength(5)
    expect(areasPermitidas(ROL.ADMIN_PSICOLOGIA)).toEqual(['PSICOLOGIA'])
    expect(areasPermitidas(ROL.ESPECIALISTA)).toEqual([])
  })
})
