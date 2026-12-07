import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Diagnostico, Evolucion } from '../types'

const mocks = vi.hoisted(() => ({
  editar: vi.fn(),
  firmar: vi.fn(),
  asignar: vi.fn(),
  quitar: vi.fn(),
  evolucion: { current: null as unknown },
}))

vi.mock('../hooks', () => ({
  useEvolucion: () => ({ data: mocks.evolucion.current }),
  useEditarEvolucion: () => ({ mutateAsync: mocks.editar, isPending: false }),
  useFirmarCerrar: () => ({ mutateAsync: mocks.firmar, isPending: false }),
  useAsignarDiagnostico: () => ({ mutateAsync: mocks.asignar, isPending: false }),
  useQuitarDiagnostico: () => ({ mutate: mocks.quitar, isPending: false }),
  useCatalogoCie10: () => ({ data: [], isFetching: false }),
}))

import ModalEvolucion from '../components/ModalEvolucion'

const DIAG: Diagnostico = {
  id_diagnostico: 'd1',
  codigo_cie10: 'F84.0',
  descripcion_cie10: 'Autismo infantil',
  tipo_diagnostico: 'PRESUNTIVO',
  sistema_codificacion: 'CIE10',
}

function evolucion(parcial: Partial<Evolucion> = {}): Evolucion {
  return {
    id_evolucion: 'e1',
    id_historia: 'h1',
    id_paciente: 'p1',
    id_cita: 'c1',
    codigo_cita: 'CIT-20260205-ABC123',
    fecha_atencion: '2026-02-05',
    id_especialista: 's1',
    especialista: 'Dra. Prueba',
    especialidad: { id_especialidad: 'esp1', nombre: 'Pediatría', area_clinica: 'MEDICINA' },
    id_evolucion_origen: null,
    nro_sesion_consecutivo: 3,
    estado: 'BORRADOR',
    firmado_cerrado: false,
    fecha_cierre: null,
    fecha_registro: new Date().toISOString(),
    editable: true,
    ventana_edicion_vence: new Date(Date.now() + 40 * 3_600_000).toISOString(),
    contenido: 'COMPLETO',
    anamnesis: 'Relato inicial',
    examen_fisico_mental: 'Examen inicial',
    plan_terapeutico: 'Plan inicial',
    datos_estructurados: {},
    notas_libres: '',
    diagnosticos: [],
    ...parcial,
  }
}

function abrir(evo: Evolucion, soloLectura = false) {
  mocks.evolucion.current = evo
  const onClose = vi.fn()
  render(<ModalEvolucion evolucion={evo} pacienteId="p1" soloLectura={soloLectura} onClose={onClose} />)
  return { onClose }
}

beforeEach(() => {
  mocks.editar.mockReset().mockResolvedValue({})
  mocks.firmar.mockReset().mockResolvedValue({})
  mocks.asignar.mockReset().mockResolvedValue({})
  mocks.quitar.mockReset()
})
afterEach(() => cleanup())

describe('ModalEvolucion', () => {
  it('borrador editable: muestra el contador de 72 h y los controles', () => {
    abrir(evolucion())
    expect(screen.getByTestId('MDL_EVOLUCION_SESION_001')).toBeInTheDocument()
    expect(screen.getByTestId('BADGE_EVOLUCION_BORRADOR')).toHaveTextContent(/quedan 3\d h/)
    expect(screen.getByTestId('FLD_NRO_SESION_003')).toHaveValue('Sesión #3')
    expect(screen.getByTestId('FLD_NRO_SESION_003')).toHaveAttribute('readonly')
    expect(screen.getByTestId('FLD_FECHA_ATENCION_003')).toHaveAttribute('readonly')
    expect(screen.getByTestId('TXA_ANAMNESIS_003')).toBeEnabled()
    expect(screen.getByTestId('BTN_GUARDAR_BORRADOR_003')).toBeInTheDocument()
    expect(screen.getByTestId('BTN_FIRMAR_CERRAR_003')).toBeInTheDocument()
    expect(screen.getByTestId('CMP_BUSCADOR_CIE10_001')).toBeInTheDocument()
  })

  it('evolución firmada: todo queda bloqueado y sin acciones de edición', () => {
    abrir(evolucion({ firmado_cerrado: true, estado: 'CERRADA', fecha_cierre: new Date().toISOString(), editable: false, diagnosticos: [DIAG] }))
    expect(screen.getByTestId('BADGE_EVOLUCION_CERRADA')).toBeInTheDocument()
    expect(screen.getByTestId('AVISO_EVOLUCION_BLOQUEADA')).toBeInTheDocument()
    expect(screen.getByTestId('TXA_ANAMNESIS_003')).toBeDisabled()
    expect(screen.queryByTestId('BTN_GUARDAR_BORRADOR_003')).not.toBeInTheDocument()
    expect(screen.queryByTestId('BTN_FIRMAR_CERRAR_003')).not.toBeInTheDocument()
    expect(screen.queryByTestId('CMP_BUSCADOR_CIE10_001')).not.toBeInTheDocument()
    expect(screen.queryByTestId('BTN_QUITAR_DIAGNOSTICO_F84.0')).not.toBeInTheDocument()
  })

  it('ventana vencida: contenido bloqueado pero aún puede firmarse', () => {
    abrir(evolucion({ ventana_edicion_vence: new Date(Date.now() - 3_600_000).toISOString(), editable: false }))
    expect(screen.getByTestId('BADGE_EVOLUCION_VENCIDA')).toBeInTheDocument()
    expect(screen.getByTestId('AVISO_VENTANA_VENCIDA')).toBeInTheDocument()
    expect(screen.getByTestId('TXA_ANAMNESIS_003')).toBeDisabled()
    expect(screen.queryByTestId('BTN_GUARDAR_BORRADOR_003')).not.toBeInTheDocument()
    expect(screen.getByTestId('BTN_FIRMAR_CERRAR_003')).toBeInTheDocument()
  })

  it('modo solo lectura: no ofrece guardar ni firmar', () => {
    abrir(evolucion(), true)
    expect(screen.getByTestId('TXA_ANAMNESIS_003')).toBeDisabled()
    expect(screen.queryByTestId('BTN_FIRMAR_CERRAR_003')).not.toBeInTheDocument()
  })

  it('resumen ejecutivo: no muestra campos clínicos', () => {
    abrir(evolucion({ contenido: 'RESUMEN_EJECUTIVO', anamnesis: undefined, examen_fisico_mental: undefined, plan_terapeutico: undefined, diagnosticos: [DIAG] }))
    expect(screen.getByTestId('AVISO_CONTENIDO_RESTRINGIDO')).toHaveTextContent(/resumen ejecutivo/i)
    expect(screen.queryByTestId('TXA_ANAMNESIS_003')).not.toBeInTheDocument()
    expect(screen.getByTestId('FILA_DIAGNOSTICO_F84.0')).toBeInTheDocument()
  })

  it('adapta los campos estructurados a la especialidad', () => {
    abrir(evolucion({ especialidad: { id_especialidad: 'esp2', nombre: 'Psicología Infantil', area_clinica: 'PSICOLOGIA' } }))
    expect(screen.getByTestId('FLD_DATO_IDEACION_SUICIDA_003')).toBeInTheDocument()
    expect(screen.getByTestId('FLD_DATO_ESCALA_APLICADA_003')).toBeInTheDocument()
    expect(screen.queryByTestId('FLD_DATO_PESO_KG_003')).not.toBeInTheDocument()
    cleanup()
    abrir(evolucion())
    expect(screen.getByTestId('FLD_DATO_PESO_KG_003')).toBeInTheDocument()
    expect(screen.queryByTestId('FLD_DATO_IDEACION_SUICIDA_003')).not.toBeInTheDocument()
  })

  it('guardar borrador envía los campos y los datos estructurados convertidos', async () => {
    const user = userEvent.setup()
    abrir(evolucion())
    await user.clear(screen.getByTestId('TXA_ANAMNESIS_003'))
    await user.type(screen.getByTestId('TXA_ANAMNESIS_003'), 'Relato actualizado')
    await user.type(screen.getByTestId('FLD_DATO_PESO_KG_003'), '18.5')
    await user.click(screen.getByTestId('BTN_GUARDAR_BORRADOR_003'))

    await waitFor(() => expect(mocks.editar).toHaveBeenCalledTimes(1))
    expect(mocks.editar).toHaveBeenCalledWith({
      id: 'e1',
      pacienteId: 'p1',
      cambios: {
        anamnesis: 'Relato actualizado',
        examen_fisico_mental: 'Examen inicial',
        plan_terapeutico: 'Plan inicial',
        notas_libres: '',
        datos_estructurados: { peso_kg: 18.5 },
      },
    })
    expect(await screen.findByTestId('AVISO_BORRADOR_GUARDADO')).toBeInTheDocument()
  })

  it('no guarda si un dato numérico es inválido', async () => {
    const user = userEvent.setup()
    abrir(evolucion())
    await user.type(screen.getByTestId('FLD_DATO_FRECUENCIA_CARDIACA_003'), '96.5')
    await user.click(screen.getByTestId('BTN_GUARDAR_BORRADOR_003'))
    expect(await screen.findByText(/entero/i)).toBeInTheDocument()
    expect(mocks.editar).not.toHaveBeenCalled()
  })

  it('firmar sin diagnóstico: muestra el error y no pide confirmación', async () => {
    const user = userEvent.setup()
    abrir(evolucion({ diagnosticos: [] }))
    await user.click(screen.getByTestId('BTN_FIRMAR_CERRAR_003'))
    expect(await screen.findByTestId('ERR_EVOLUCION_003')).toHaveTextContent(/al menos un diagnóstico/i)
    expect(screen.queryByTestId('MDL_CONFIRMAR_FIRMA_001')).not.toBeInTheDocument()
    expect(mocks.firmar).not.toHaveBeenCalled()
  })

  it('firmar con campos obligatorios vacíos: marca los errores por campo', async () => {
    const user = userEvent.setup()
    abrir(evolucion({ anamnesis: '', diagnosticos: [DIAG] }))
    await user.click(screen.getByTestId('BTN_FIRMAR_CERRAR_003'))
    expect(await screen.findByText(/motivo actual y el relato/i)).toBeInTheDocument()
    expect(screen.queryByTestId('MDL_CONFIRMAR_FIRMA_001')).not.toBeInTheDocument()
  })

  it('firmar: pide confirmación irreversible, firma y cierra', async () => {
    const user = userEvent.setup()
    const { onClose } = abrir(evolucion({ diagnosticos: [DIAG] }))
    await user.click(screen.getByTestId('BTN_FIRMAR_CERRAR_003'))

    const confirmacion = await screen.findByTestId('MDL_CONFIRMAR_FIRMA_001')
    expect(confirmacion).toHaveTextContent(/irreversible/i)
    expect(mocks.firmar).not.toHaveBeenCalled()

    await user.click(screen.getByTestId('MDL_CONFIRMAR_FIRMA_001_CONFIRMAR'))
    await waitFor(() => expect(mocks.firmar).toHaveBeenCalledWith({ id: 'e1', pacienteId: 'p1' }))
    expect(mocks.editar).not.toHaveBeenCalled() // sin cambios pendientes no se re-guarda
    await waitFor(() => expect(onClose).toHaveBeenCalled())
  })

  it('firmar con cambios sin guardar: guarda primero y firma después', async () => {
    const user = userEvent.setup()
    abrir(evolucion({ diagnosticos: [DIAG] }))
    await user.type(screen.getByTestId('TXA_NOTAS_LIBRES_003'), 'Nota final')
    await user.click(screen.getByTestId('BTN_FIRMAR_CERRAR_003'))
    await user.click(await screen.findByTestId('MDL_CONFIRMAR_FIRMA_001_CONFIRMAR'))
    await waitFor(() => expect(mocks.firmar).toHaveBeenCalled())
    expect(mocks.editar).toHaveBeenCalledTimes(1)
    expect(mocks.editar.mock.invocationCallOrder[0]).toBeLessThan(mocks.firmar.mock.invocationCallOrder[0] ?? 0)
  })

  it('si el backend rechaza la firma, muestra el error y el modal sigue abierto', async () => {
    const user = userEvent.setup()
    mocks.firmar.mockRejectedValueOnce(new Error('El servidor rechazó la firma.'))
    const { onClose } = abrir(evolucion({ diagnosticos: [DIAG] }))
    await user.click(screen.getByTestId('BTN_FIRMAR_CERRAR_003'))
    await user.click(await screen.findByTestId('MDL_CONFIRMAR_FIRMA_001_CONFIRMAR'))
    expect(await screen.findByTestId('MDL_CONFIRMAR_FIRMA_001_ERROR')).toHaveTextContent('El servidor rechazó la firma.')
    expect(onClose).not.toHaveBeenCalled()
  })

  it('cierre seguro: con cambios sin guardar pide confirmación antes de cerrar', async () => {
    const user = userEvent.setup()
    const { onClose } = abrir(evolucion())
    await user.type(screen.getByTestId('TXA_NOTAS_LIBRES_003'), 'algo')
    await user.click(screen.getByTestId('BTN_CERRAR_EVOLUCION_003'))
    expect(await screen.findByTestId('MDL_DESCARTAR_EVOLUCION_001')).toBeInTheDocument()
    expect(onClose).not.toHaveBeenCalled()

    await user.click(screen.getByTestId('MDL_DESCARTAR_EVOLUCION_001_CONFIRMAR'))
    await waitFor(() => expect(onClose).toHaveBeenCalled())
  })

  it('cierre seguro: sin cambios cierra directamente', async () => {
    const user = userEvent.setup()
    const { onClose } = abrir(evolucion())
    await user.click(screen.getByTestId('BTN_CERRAR_EVOLUCION_003'))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(screen.queryByTestId('MDL_DESCARTAR_EVOLUCION_001')).not.toBeInTheDocument()
  })
})
