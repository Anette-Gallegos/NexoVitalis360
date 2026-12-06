import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { citasApi } from '../api'
import ModalEspecialista from '../components/ModalEspecialista'
import type { Especialidad, Especialista } from '../types'

vi.mock('../api', () => ({
  citasApi: {
    listarEspecialidades: vi.fn(),
    crearEspecialista: vi.fn(),
    actualizarEspecialista: vi.fn(),
  },
}))

const ID_ESPECIALIDAD = '3f2b8c1e-5a4d-4e6f-9b7a-1c2d3e4f5a6b'
const especialidad: Especialidad = {
  id_especialidad: ID_ESPECIALIDAD,
  nombre: 'Pediatría',
  area_clinica: 'MEDICINA',
  duracion_default_min: 30,
}
const existente: Especialista = {
  id_especialista: '9d1c2b3a-4e5f-4a6b-8c7d-0e1f2a3b4c5d',
  nombre_completo: 'Carlos Mendoza',
  id_especialidad: ID_ESPECIALIDAD,
  especialidad_nombre: 'Pediatría',
  area_clinica: 'MEDICINA',
  nro_colegiatura_cmp: null,
  rne_subespecialidad: '',
  tarifa_base_consulta: '80.00',
  porcentaje_honorario: '60.00',
  activo: true,
}

function montar(especialista: Especialista | null = null) {
  const onClose = vi.fn()
  const onGuardado = vi.fn()
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <ModalEspecialista especialista={especialista} onClose={onClose} onGuardado={onGuardado} />
    </QueryClientProvider>,
  )
  return { onClose, onGuardado }
}

const t = (id: string) => screen.getByTestId(id)

beforeEach(() => {
  vi.mocked(citasApi.listarEspecialidades).mockResolvedValue([especialidad])
})
afterEach(() => {
  vi.restoreAllMocks()
})

describe('ModalEspecialista · marcas de obligatorio', () => {
  it('alta: 9 asteriscos (documento x2, nombres, apellidos, correo, teléfono, especialidad, tarifa, honorario) y 2 (opcional)', () => {
    montar()
    expect(screen.getAllByTestId('MARCA_REQUERIDO')).toHaveLength(9)
    expect(screen.getAllByTestId('MARCA_OPCIONAL')).toHaveLength(2)
    expect(t('FLD_NRO_COLEGIATURA_CMP_001').closest('label')).toHaveTextContent('(opcional)')
    expect(t('FLD_RNE_SUBESPECIALIDAD_001').closest('label')).toHaveTextContent('(opcional)')
  })

  it('edición: solo especialidad, tarifa y honorario son obligatorios', () => {
    montar(existente)
    expect(screen.getAllByTestId('MARCA_REQUERIDO')).toHaveLength(3)
    expect(screen.queryByTestId('FLD_NOMBRES_001')).toBeNull()
  })
})

describe('ModalEspecialista · validación', () => {
  it('un envío vacío muestra los errores y no llama a la API', async () => {
    montar()
    await userEvent.setup().click(t('BTN_GUARDAR_ESPECIALISTA_001'))
    expect(await screen.findByText('Ingrese el número de documento')).toBeInTheDocument()
    expect(screen.getByText('Ingrese los nombres')).toBeInTheDocument()
    expect(screen.getByText('Ingrese los apellidos')).toBeInTheDocument()
    expect(screen.getByText('Ingrese el correo')).toBeInTheDocument()
    expect(screen.getByText('Ingrese el teléfono')).toBeInTheDocument()
    expect(screen.getByText('Seleccione una especialidad')).toBeInTheDocument()
    expect(screen.getByText('Ingrese la tarifa')).toBeInTheDocument()
    expect(screen.getByText('Ingrese el porcentaje')).toBeInTheDocument()
    expect(citasApi.crearEspecialista).not.toHaveBeenCalled()
  })

  it('DNI con una letra, correo inválido y números no positivos', async () => {
    const user = userEvent.setup()
    montar()
    await user.type(t('FLD_NRO_DOCUMENTO_001'), '1234567a')
    await user.type(t('FLD_EMAIL_001'), 'no-es-correo')
    await user.type(t('FLD_TARIFA_BASE_001'), '0')
    await user.type(t('FLD_PORCENTAJE_HONORARIO_001'), '101')
    await user.click(t('BTN_GUARDAR_ESPECIALISTA_001'))

    expect(await screen.findByText('El DNI debe tener exactamente 8 dígitos numéricos')).toBeInTheDocument()
    expect(screen.getByText('Ingrese un correo válido')).toBeInTheDocument()
    expect(screen.getByText(/La tarifa debe ser mayor que 0/)).toBeInTheDocument()
    expect(screen.getByText(/El porcentaje no puede superar 100/)).toBeInTheDocument()
    expect(citasApi.crearEspecialista).not.toHaveBeenCalled()
  })
})

describe('ModalEspecialista · envío', () => {
  it('un alta válida no envía CMP cuando se deja vacío', async () => {
    const user = userEvent.setup()
    vi.mocked(citasApi.crearEspecialista).mockResolvedValue({ ...existente, nombre_completo: 'Lucía Paredes' })
    const { onGuardado } = montar()

    await screen.findByRole('option', { name: 'Pediatría' })
    await user.type(t('FLD_NRO_DOCUMENTO_001'), '12345678')
    await user.type(t('FLD_NOMBRES_001'), 'Lucía')
    await user.type(t('FLD_APELLIDOS_001'), 'Paredes')
    await user.type(t('FLD_EMAIL_001'), 'lucia@correo.pe')
    await user.type(t('FLD_TELEFONO_001'), '987654321')
    await user.selectOptions(t('SEL_ESPECIALIDAD_001'), ID_ESPECIALIDAD)
    await user.type(t('FLD_TARIFA_BASE_001'), '120')
    await user.type(t('FLD_PORCENTAJE_HONORARIO_001'), '55.5')
    await user.click(t('BTN_GUARDAR_ESPECIALISTA_001'))

    await waitFor(() => expect(citasApi.crearEspecialista).toHaveBeenCalledTimes(1))
    const payload = vi.mocked(citasApi.crearEspecialista).mock.calls[0]?.[0]
    expect(payload?.nro_colegiatura_cmp).toBeUndefined()
    expect(payload?.persona.nro_documento).toBe('12345678')
    expect(payload?.id_especialidad).toBe(ID_ESPECIALIDAD)
    await waitFor(() => expect(onGuardado).toHaveBeenCalledWith(expect.stringContaining('Lucía')))
  })
})

describe('ModalEspecialista · cierre seguro', () => {
  it('sin cambios cierra directo, sin pedir confirmación', async () => {
    const confirmar = vi.spyOn(window, 'confirm')
    const { onClose } = montar()
    await userEvent.setup().click(t('BTN_CANCELAR_ESPECIALISTA_001'))
    expect(confirmar).not.toHaveBeenCalled()
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('con cambios pide confirmación: si se rechaza no cierra; si se acepta, cierra', async () => {
    const user = userEvent.setup()
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const { onClose } = montar()
    await user.type(t('FLD_NOMBRES_001'), 'Lu')

    await user.click(t('BTN_CANCELAR_ESPECIALISTA_001'))
    expect(confirmar).toHaveBeenCalledTimes(1)
    expect(onClose).not.toHaveBeenCalled()

    confirmar.mockReturnValue(true)
    await user.click(t('BTN_CANCELAR_ESPECIALISTA_001'))
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})