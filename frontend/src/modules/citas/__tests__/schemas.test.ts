import type { ZodTypeAny } from 'zod'
import { describe, expect, it } from 'vitest'
import { especialidadSchema, especialistaSchema, generarLoteSchema, reservaSchema } from '../schemas'

const UUID = '3f2b8c1e-5a4d-4e6f-9b7a-1c2d3e4f5a6b'

/** Primer mensaje de error por campo (vacío si el esquema acepta los datos). */
function errores(schema: ZodTypeAny, datos: unknown): Record<string, string> {
  const r = schema.safeParse(datos)
  const salida: Record<string, string> = {}
  if (!r.success) {
    for (const i of r.error.issues) {
      const clave = i.path.join('.')
      if (!(clave in salida)) salida[clave] = i.message
    }
  }
  return salida
}

const valido = {
  tipo_documento: 'DNI',
  nro_documento: '12345678',
  nombres: 'Lucía',
  apellidos: 'Paredes',
  email: 'lucia@correo.pe',
  telefono: '987654321',
  id_especialidad: UUID,
  nro_colegiatura_cmp: '',
  rne_subespecialidad: '',
  tarifa_base_consulta: '120',
  porcentaje_honorario: '55.5',
  activo: true,
}
const crear = especialistaSchema('crear')

describe('especialistaSchema · alta', () => {
  it('acepta un alta válida sin CMP ni RNE (ambos opcionales)', () => {
    expect(errores(crear, valido)).toEqual({})
  })

  it('DNI: exactamente 8 dígitos numéricos', () => {
    const msg = 'El DNI debe tener exactamente 8 dígitos numéricos'
    expect(errores(crear, { ...valido, nro_documento: '1234567' }).nro_documento).toBe(msg)
    expect(errores(crear, { ...valido, nro_documento: '123456789' }).nro_documento).toBe(msg)
    expect(errores(crear, { ...valido, nro_documento: '1234567a' }).nro_documento).toBe(msg)
    expect(errores(crear, { ...valido, nro_documento: '' }).nro_documento).toBe('Ingrese el número de documento')
  })

  it('CE y pasaporte tienen sus propias reglas', () => {
    expect(errores(crear, { ...valido, tipo_documento: 'CE', nro_documento: '12345678' }).nro_documento).toContain('9 a 12')
    expect(errores(crear, { ...valido, tipo_documento: 'CE', nro_documento: 'X12345678' })).toEqual({})
    expect(errores(crear, { ...valido, tipo_documento: 'PASAPORTE', nro_documento: 'AB1234' })).toEqual({})
    expect(errores(crear, { ...valido, tipo_documento: 'PASAPORTE', nro_documento: 'AB12' }).nro_documento).toContain('6 a 12')
  })

  it('correo: obligatorio y con formato válido', () => {
    expect(errores(crear, { ...valido, email: '' }).email).toBe('Ingrese el correo')
    expect(errores(crear, { ...valido, email: 'no-es-correo' }).email).toBe('Ingrese un correo válido')
    expect(errores(crear, { ...valido, email: 'a@b' }).email).toBe('Ingrese un correo válido')
  })

  it('teléfono: obligatorio y de 7 a 15 dígitos', () => {
    expect(errores(crear, { ...valido, telefono: '' }).telefono).toBe('Ingrese el teléfono')
    expect(errores(crear, { ...valido, telefono: '12345' }).telefono).toContain('inválido')
    expect(errores(crear, { ...valido, telefono: 'abcdefghij' }).telefono).toContain('inválido')
    expect(errores(crear, { ...valido, telefono: '+51 987 654 321' })).toEqual({})
  })

  it('nombres, apellidos y especialidad son obligatorios', () => {
    const e = errores(crear, { ...valido, nombres: '  ', apellidos: '', id_especialidad: '' })
    expect(e.nombres).toBe('Ingrese los nombres')
    expect(e.apellidos).toBe('Ingrese los apellidos')
    expect(e.id_especialidad).toBe('Seleccione una especialidad')
  })

  it('tarifa: número positivo con hasta 2 decimales', () => {
    expect(errores(crear, { ...valido, tarifa_base_consulta: '' }).tarifa_base_consulta).toBe('Ingrese la tarifa')
    for (const malo of ['abc', '-5', '12.345', '1,5']) {
      expect(errores(crear, { ...valido, tarifa_base_consulta: malo }).tarifa_base_consulta).toContain('número válido')
    }
    expect(errores(crear, { ...valido, tarifa_base_consulta: '0' }).tarifa_base_consulta).toContain('mayor que 0')
    expect(errores(crear, { ...valido, tarifa_base_consulta: '0.01' })).toEqual({})
  })

  it('honorario: mayor que 0 y máximo 100', () => {
    expect(errores(crear, { ...valido, porcentaje_honorario: '' }).porcentaje_honorario).toBe('Ingrese el porcentaje')
    expect(errores(crear, { ...valido, porcentaje_honorario: '0' }).porcentaje_honorario).toContain('mayor que 0')
    expect(errores(crear, { ...valido, porcentaje_honorario: '100.01' }).porcentaje_honorario).toContain('no puede superar 100')
    expect(errores(crear, { ...valido, porcentaje_honorario: '100' })).toEqual({})
  })

  it('CMP y RNE: opcionales pero con máximo de 20 caracteres', () => {
    expect(errores(crear, { ...valido, nro_colegiatura_cmp: 'A'.repeat(20) })).toEqual({})
    expect(errores(crear, { ...valido, nro_colegiatura_cmp: 'A'.repeat(21) }).nro_colegiatura_cmp).toBe('Máximo 20 caracteres')
    expect(errores(crear, { ...valido, rne_subespecialidad: 'A'.repeat(21) }).rne_subespecialidad).toBe('Máximo 20 caracteres')
  })
})

describe('especialistaSchema · edición', () => {
  const editar = especialistaSchema('editar')
  const sinPersonales = { ...valido, nro_documento: '', nombres: '', apellidos: '', email: '', telefono: '' }

  it('no exige los datos personales (no se editan)', () => {
    expect(errores(editar, sinPersonales)).toEqual({})
  })

  it('sigue validando tarifa y honorario', () => {
    const e = errores(editar, { ...sinPersonales, tarifa_base_consulta: '0', porcentaje_honorario: '150' })
    expect(e.tarifa_base_consulta).toContain('mayor que 0')
    expect(e.porcentaje_honorario).toContain('no puede superar 100')
  })
})

describe('especialidadSchema', () => {
  it('valida nombre, área y duración', () => {
    expect(errores(especialidadSchema, { nombre: 'Pediatría', area_clinica: 'MEDICINA', duracion_default_min: 30 })).toEqual({})
    const e = errores(especialidadSchema, { nombre: 'ab', area_clinica: 'ASTROLOGIA', duracion_default_min: 5 })
    expect(e.nombre).toContain('al menos 3')
    expect(e.area_clinica).toBe('Seleccione un área clínica')
    expect(e.duracion_default_min).toBe('Mínimo 10 minutos')
  })
})

describe('reservaSchema', () => {
  const base = {
    id_paciente: UUID,
    id_especialidad: UUID,
    id_especialista: UUID,
    modalidad: 'PRESENCIAL',
    direccion_domicilio: '',
    motivo_consulta: 'Control pediátrico',
  }

  it('acepta una reserva presencial y exige dirección solo a domicilio', () => {
    expect(errores(reservaSchema, base)).toEqual({})
    expect(errores(reservaSchema, { ...base, modalidad: 'DOMICILIO' }).direccion_domicilio).toContain('obligatoria')
    expect(errores(reservaSchema, { ...base, modalidad: 'DOMICILIO', direccion_domicilio: 'Calle 1, Yanahuara' })).toEqual({})
  })

  it('exige paciente y motivo', () => {
    const e = errores(reservaSchema, { ...base, id_paciente: '', motivo_consulta: 'ab' })
    expect(e.id_paciente).toBe('Seleccione un paciente')
    expect(e.motivo_consulta).toContain('mínimo 5')
  })
})

describe('generarLoteSchema', () => {
  const base = {
    id_especialista: UUID,
    fecha_inicio: '2026-12-14',
    fecha_fin: '2026-12-18',
    dias_semana: ['LUN', 'MAR'],
    hora_inicio_jornada: '08:00',
    hora_fin_jornada: '12:00',
    duracion_bloque_min: 30,
    consultorio_ubicacion: '',
  }

  it('acepta un lote válido y rechaza rangos incoherentes', () => {
    expect(errores(generarLoteSchema, base)).toEqual({})
    expect(errores(generarLoteSchema, { ...base, fecha_fin: '2026-12-01' }).fecha_fin).toContain('posterior')
    expect(errores(generarLoteSchema, { ...base, hora_fin_jornada: '07:00' }).hora_fin_jornada).toContain('posterior')
    expect(errores(generarLoteSchema, { ...base, dias_semana: [] }).dias_semana).toContain('al menos un día')
    expect(errores(generarLoteSchema, { ...base, fecha_fin: '2028-01-01' }).fecha_fin).toContain('366')
  })
})