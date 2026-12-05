from django.db.models import Q
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.filiacion.models import Paciente

from . import constants as C


def nombre_rol(user) -> str:
    return getattr(getattr(user, "rol", None), "nombre_rol", "") or ""


def _autenticado(user) -> bool:
    return bool(user and user.is_authenticated)


class EsPersonalAdministrativo(BasePermission):
    def has_permission(self, request, view):
        return _autenticado(request.user) and nombre_rol(request.user) in C.ROLES_ADMINISTRATIVOS


class LecturaAutenticadaEscrituraAdmin(BasePermission):
    def has_permission(self, request, view):
        if not _autenticado(request.user):
            return False
        if request.method in SAFE_METHODS:
            return True
        return nombre_rol(request.user) in C.ROLES_ADMINISTRATIVOS


class PuedeAgendar(BasePermission):
    ROLES = C.ROLES_ADMINISTRATIVOS | C.ROLES_ESPECIALISTAS | {C.ROL_APODERADO}

    def has_permission(self, request, view):
        return _autenticado(request.user) and nombre_rol(request.user) in self.ROLES


# ───────────── Aislamiento de datos (RBAC) ─────────────
def filtrar_citas(qs, user):
    rol = nombre_rol(user)
    if rol in C.ROLES_ACCESO_TOTAL:
        return qs
    if rol in C.AREA_POR_ADMIN:
        return qs.filter(especialista__especialidad__area_clinica=C.AREA_POR_ADMIN[rol])
    if rol in C.ROLES_ESPECIALISTAS:
        return qs.filter(especialista_id=user.persona_id)
    if rol == C.ROL_APODERADO:
        return qs.filter(Q(paciente__apoderado_id=user.persona_id) | Q(paciente_id=user.persona_id))
    return qs.none()


def filtrar_horarios(qs, user):
    rol = nombre_rol(user)
    if rol in C.ROLES_ACCESO_TOTAL:
        return qs
    if rol in C.AREA_POR_ADMIN:
        return qs.filter(especialista__especialidad__area_clinica=C.AREA_POR_ADMIN[rol])
    if rol in C.ROLES_ESPECIALISTAS:
        return qs.filter(especialista_id=user.persona_id)
    if rol == C.ROL_APODERADO:
        return qs.filter(estado_slot__in=[C.EstadoSlot.LIBRE, C.EstadoSlot.RESERVADO_TEMP])
    return qs.none()


def filtrar_especialistas(qs, user):
    rol = nombre_rol(user)
    if rol in C.AREA_POR_ADMIN:
        return qs.filter(especialidad__area_clinica=C.AREA_POR_ADMIN[rol])
    if rol in C.ROLES_ESPECIALISTAS:
        return qs.filter(pk=user.persona_id)
    return qs


# ───────────── Autorización por objeto / acción ─────────────
def autorizar_area(user, area_clinica: str) -> None:
    """Admins de área solo gestionan su área; Gerente/Secretaria, todas."""
    rol = nombre_rol(user)
    if rol in C.ROLES_ACCESO_TOTAL:
        return
    if C.AREA_POR_ADMIN.get(rol) == area_clinica:
        return
    raise PermissionDenied("No tiene permisos sobre esta área clínica.")


def autorizar_transicion(user, cita, nuevo_estado: str) -> None:
    rol = nombre_rol(user)
    if rol in C.ROLES_ADMINISTRATIVOS:
        return
    if rol in C.ROLES_ESPECIALISTAS and nuevo_estado in C.TRANSICIONES_ESPECIALISTA:
        return
    if rol == C.ROL_APODERADO and nuevo_estado in C.TRANSICIONES_APODERADO:
        return
    raise PermissionDenied(f"Su rol no puede ejecutar la transición a {nuevo_estado}.")


def autorizar_reprogramacion(user, cita) -> None:
    if nombre_rol(user) in (C.ROLES_ADMINISTRATIVOS | {C.ROL_APODERADO}):
        return
    raise PermissionDenied("Su rol no puede reprogramar citas.")


def autorizar_reserva(user, id_paciente, horario) -> None:
    rol = nombre_rol(user)
    if rol in C.ROLES_ACCESO_TOTAL:
        return
    if rol in C.AREA_POR_ADMIN:
        autorizar_area(user, horario.especialista.especialidad.area_clinica)
        return
    if rol in C.ROLES_ESPECIALISTAS and horario.especialista_id == user.persona_id:
        return
    if rol == C.ROL_APODERADO and Paciente.objects.filter(
        Q(pk=id_paciente), Q(apoderado_id=user.persona_id) | Q(pk=user.persona_id)
    ).exists():
        return
    raise PermissionDenied("No puede agendar para este paciente o esta agenda.")
