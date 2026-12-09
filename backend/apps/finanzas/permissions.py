from django.db.models import Q
from rest_framework.permissions import BasePermission

from . import constants as C
from .exceptions import FinanzasError


def rol_de(user):
    return getattr(getattr(user, "rol", None), "nombre_rol", None)


class RolPorAccion(BasePermission):
    """La vista declara `roles_por_accion = {"list": (...), "*": (...)}`."""

    message = "Su rol no tiene permiso para esta operación financiera."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        mapa = getattr(view, "roles_por_accion", {})
        roles = mapa.get(getattr(view, "action", None)) or mapa.get("*") or ()
        return rol_de(user) in roles


def _or(lookups, valor):
    q = Q()
    for lk in lookups:
        q |= Q(**{lk: valor})
    return q


def filtrar_alcance(qs, user, *, area_lookups, apoderado_lookups, especialista_lookups=()):
    """Gerente/Secretaría: todo · Admin de área: su(s) área(s) · Apoderado: sus hijos · Especialista: lo propio."""
    rol = rol_de(user)
    if rol in (C.ROL_GERENTE, C.ROL_SECRETARIA):
        return qs
    if rol in C.AREAS_POR_ADMIN:
        return qs.filter(_or(area_lookups, C.AREAS_POR_ADMIN[rol]))
    if rol == C.ROL_APODERADO:
        return qs.filter(_or(apoderado_lookups, user.persona_id))
    if rol == C.ROL_ESPECIALISTA and especialista_lookups:
        return qs.filter(_or(especialista_lookups, user.persona_id))
    return qs.none()


def asegurar_area(user, area_clinica):
    areas = C.AREAS_POR_ADMIN.get(rol_de(user))
    if areas is not None and area_clinica not in areas:
        raise FinanzasError("FUERA_DE_ALCANCE", "El registro pertenece a un área fuera de su alcance.", status_code=403)
