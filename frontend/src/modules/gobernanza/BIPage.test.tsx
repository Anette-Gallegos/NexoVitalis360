import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { axiosClient } from '../../api/axiosClient'
import { BIPage } from './BIPage'

afterEach(() => vi.restoreAllMocks())

it('presenta el CSAT sin datos y aplica el mismo período a ambos endpoints', async () => {
  const api = vi.spyOn(axiosClient, 'get').mockImplementation(async (url: string) => ({
    data: url.endsWith('resumen-kpis/')
      ? { ocupacion: 50, ausentismo: 10, ingresos: 250, honorarios: 125, csat: null, alertas_rojas: 0 }
      : { mensual: [], estados: {}, demanda: [], riesgos: {} },
  }))
  render(<QueryClientProvider client={new QueryClient()}><BIPage /></QueryClientProvider>)
  expect(await screen.findByText('No disponible')).toBeInTheDocument()
  expect(screen.getByText('50 %')).toBeInTheDocument()

  await userEvent.type(screen.getByLabelText('Desde'), '2026-01-01')
  await userEvent.type(screen.getByLabelText('Hasta'), '2026-01-31')
  await userEvent.click(screen.getByRole('button', { name: 'Aplicar filtros' }))
  const params = { fecha_desde: '2026-01-01', fecha_hasta: '2026-01-31' }
  await waitFor(() => {
    expect(api).toHaveBeenCalledWith('/gobernanza/bi/resumen-kpis/', { params })
    expect(api).toHaveBeenCalledWith('/gobernanza/bi/series-mensuales/', { params })
  })
})
