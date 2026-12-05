import { useMemo } from 'react'
import { useAuth } from '@/auth/AuthContext'

/**
 * Espejo de backend/apps/filiacion/constants.py. Solo oculta/deshabilita acciones en la UI:
 * el backend sigue siendo la autoridad (responde 403 si el rol no corresponde).
 */
const ADMINISTRACION = new Set(['Gerente General', 'Admin Medicina', 'Admin Nutrición', 'Admin Psicología'])
const ADMISION = new Set(['Administrador/Secretaria', 'Asistente de Admisión'])
const ESPECIALISTA = new Set(['Especialista Clínico', 'Especialista Tratante'])

export function usePermisos() {
  const { user } = useAuth()
  const rol = String(user?.rol ?? '')

  return useMemo(() => {
    const admin = ADMINISTRACION.has(rol)
    const gestion = admin || ADMISION.has(rol)
    const especialista = ESPECIALISTA.has(rol)
    return {
      rol,
      /** Crear/editar/dar de baja pacientes y apoderados; subir consentimientos. */
      gestionar: gestion,
      /** Registrar y editar pre-triaje. */
      registrarPretriaje: gestion || especialista,
      /** Editar/desmarcar condiciones críticas con alerta roja activa. */
      editarAlertaRoja: admin || especialista,
      anularConsentimiento: admin,
      gestionarCampanas: admin,
    }
  }, [rol])
}
