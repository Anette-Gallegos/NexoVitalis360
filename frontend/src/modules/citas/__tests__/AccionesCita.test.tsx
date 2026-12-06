import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import AccionesCita from '../components/AccionesCita'
import { ROL } from '../permisos'
import type { CitaLista } from '../types'

const cita: CitaLista = {
  id_cita: 'c1',
  codigo_cita: 'CIT-1',
  id_paciente: 'p1',
  paciente_nombre: 'Sofía Mendoza',
  id_especialista: 'e1',
  especialista_nombre: 'Carlos Mendoza',
  especialidad: 'Pediatría',
  id_horario: 'h1',
  fecha: '2999-01-01', // siempre en el futuro
  hora_inicio: '08:00:00',
  hora_fin: '08:30:00',
  modalidad: 'PRESENCIAL',
  estado_cita: 'CONFIRMADA',
  alerta_roja_activa: false,
}

describe('AccionesCita', () => {
  it('especialista: inicia atención; la inasistencia se bloquea antes de la hora; no cancela ni reprograma', () => {
    render(<AccionesCita cita={cita} rol={ROL.ESPECIALISTA} onAccion={vi.fn()} />)
    expect(screen.getByTestId('BTN_ACCION_EN_ATENCION_c1')).toBeEnabled()
    expect(screen.getByTestId('BTN_ACCION_NO_ASISTIO_c1')).toBeDisabled()
    expect(screen.queryByTestId('BTN_ACCION_CANCELADA_c1')).toBeNull()
    expect(screen.queryByTestId('BTN_REPROGRAMAR_c1')).toBeNull()
  })

  it('apoderado: solo cancelar y reprogramar', () => {
    render(<AccionesCita cita={cita} rol={ROL.APODERADO} onAccion={vi.fn()} />)
    expect(screen.getByTestId('BTN_ACCION_CANCELADA_c1')).toBeInTheDocument()
    expect(screen.getByTestId('BTN_REPROGRAMAR_c1')).toBeInTheDocument()
    expect(screen.queryByTestId('BTN_ACCION_EN_ATENCION_c1')).toBeNull()
  })

  it('estado terminal: sin acciones de estado ni reprogramación', () => {
    render(<AccionesCita cita={{ ...cita, estado_cita: 'ATENDIDA' }} rol={ROL.GERENTE} onAccion={vi.fn()} />)
    expect(screen.queryByTestId('BTN_REPROGRAMAR_c1')).toBeNull()
    expect(screen.queryByTestId('BTN_ACCION_CANCELADA_c1')).toBeNull()
    expect(screen.getByTestId('BTN_DETALLE_c1')).toBeInTheDocument()
  })

  it('emite la acción elegida y respeta ocultarDetalle', async () => {
    const onAccion = vi.fn()
    render(<AccionesCita cita={cita} rol={ROL.GERENTE} onAccion={onAccion} ocultarDetalle />)
    expect(screen.queryByTestId('BTN_DETALLE_c1')).toBeNull()
    await userEvent.setup().click(screen.getByTestId('BTN_ACCION_EN_ATENCION_c1'))
    expect(onAccion).toHaveBeenCalledWith('EN_ATENCION')
  })
})