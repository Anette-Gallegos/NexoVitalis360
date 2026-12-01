from . import audit


class AuditViewMixin:
    """Mixin reutilizable para vistas/ViewSets DRF.

    Tras autenticar, publica el usuario en el contexto de auditoría para que
    cada save()/delete() de modelos AuditableModel quede atribuido a él.
    """

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        usuario = request.user if getattr(request.user, "is_authenticated", False) else None
        audit.asignar_usuario(usuario)