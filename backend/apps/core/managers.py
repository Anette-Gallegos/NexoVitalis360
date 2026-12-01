from django.db import models, transaction


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        """Borrado lógico fila a fila (cada una pasa por la auditoría)."""
        total = 0
        with transaction.atomic():
            for obj in self:
                obj.delete()
                total += 1
        return total, {self.model._meta.label: total}


class SoftDeleteManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Manager por defecto: solo registros con eliminacion_logica=False."""

    def get_queryset(self):
        return super().get_queryset().filter(eliminacion_logica=False)


class AllObjectsManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Incluye registros eliminados lógicamente (uso administrativo/forense)."""


class UsuarioManager(SoftDeleteManager):
    def get_by_natural_key(self, username):
        return self.get(**{self.model.USERNAME_FIELD: username})

    def create_user(self, username, email, password, rol, **extra):
        if not username or not email or not password:
            raise ValueError("username, email y password son obligatorios.")
        usuario = self.model(
            username=username,
            email=email.strip().lower(),
            rol=rol,
            **extra,
        )
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario


class AppendOnlyQuerySet(models.QuerySet):
    """QuerySet de TB_AUDITORIA_LOGS: solo lectura e INSERT."""

    def _bloquear(self, *args, **kwargs):
        from .models import AuditoriaInmutableError

        raise AuditoriaInmutableError("TB_AUDITORIA_LOGS es append-only.")

    update = _bloquear
    delete = _bloquear
    bulk_update = _bloquear