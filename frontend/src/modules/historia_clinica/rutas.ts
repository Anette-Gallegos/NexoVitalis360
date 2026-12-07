import { NAV_ITEMS } from '@/config/navigation'

/** Ítem del menú lateral que corresponde a Historia Clínica (se detecta por clave, ruta o etiqueta). */
export const ITEM_NAV_HC = NAV_ITEMS.find((i) => /historia/i.test(`${i.key} ${i.to} ${i.label}`))

export const RUTA_BASE_HC: string = ITEM_NAV_HC?.to ?? '/historia-clinica'

export function rutaExpediente(pacienteId: string, citaId?: string | null): string {
  const base = `${RUTA_BASE_HC}/${pacienteId}`
  return citaId ? `${base}?cita=${encodeURIComponent(citaId)}` : base
}
