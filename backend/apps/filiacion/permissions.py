from rest_framework.permissions import BasePermission


def rol_de(usuario) -> str:
    rol = getattr(usuario, "rol", None)
    return getattr(rol, "nombre_rol", "") or ""


class RolPorAccionPermission(BasePermission):
    """
    Cada vista declara `roles_por_accion`:
        {"list": frozenset({...}), "apoderados": {"GET": frozenset({...}), "POST": frozenset({...})}}
    Deny-by-default: una acción sin regla queda prohibida.
    """

    message = "Su rol no tiene permiso para esta operación."

    def has_permission(self, request, view):
        usuario = request.user
        if not (usuario and usuario.is_authenticated):
            return False
        if request.method == "OPTIONS":
            return True
        regla = getattr(view, "roles_por_accion", {}).get(getattr(view, "action", None))
        if isinstance(regla, dict):
            regla = regla.get(request.method)
        if regla is None:
            return False
        return rol_de(usuario) in regla
