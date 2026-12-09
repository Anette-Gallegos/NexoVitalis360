from rest_framework.permissions import BasePermission

from . import constants as K


def nombre_rol(usuario):
    return getattr(getattr(usuario, "rol", None), "nombre_rol", None)


def autorizar(usuario, cita, accion: str) -> bool:
    """Autorización a nivel de cita (aislamiento de agendas)."""
    rol = nombre_rol(usuario)
    persona_id = getattr(usuario, "persona_id", None)
    es_su_cita = persona_id is not None and cita.especialista_id == persona_id

    if rol == K.ROL_ESPECIALISTA:
        return es_su_cita  # todas las acciones, solo sobre su propia cita
    if rol == K.ROL_GERENTE:
        return accion in (K.ACCION_VER, K.ACCION_GESTIONAR, K.ACCION_CONTINGENCIA)
    if rol in K.AREAS_POR_ADMIN:
        area = cita.especialista.especialidad.area_clinica
        return area in K.AREAS_POR_ADMIN[rol] and accion in (
            K.ACCION_VER, K.ACCION_GESTIONAR, K.ACCION_CONTINGENCIA,
        )
    if rol == K.ROL_SECRETARIA:
        return accion in (K.ACCION_VER, K.ACCION_GESTIONAR)  # sin contingencia
    if rol == K.ROL_APODERADO:
        apoderado_id = cita.paciente.apoderado_id
        return accion == K.ACCION_VER and apoderado_id is not None and apoderado_id == persona_id
    return False


class EsAdministradorClinico(BasePermission):
    """Métricas de calidad: Gerente General y administradores de área."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and nombre_rol(request.user) in K.ROLES_ADMINISTRADORES
        )
