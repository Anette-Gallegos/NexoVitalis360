import uuid

from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache
from django.db import models, transaction

from . import audit
from .managers import (
    AllObjectsManager,
    AppendOnlyQuerySet,
    SoftDeleteManager,
    UsuarioManager,
)


class AuditoriaInmutableError(Exception):
    """Se intentó modificar o eliminar un registro de TB_AUDITORIA_LOGS."""


# ───────────────────────── Bases abstractas ─────────────────────────
class SoftDeleteModel(models.Model):
    eliminacion_logica = models.BooleanField(default=False)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False):
        """Prohibido el DELETE físico: marca eliminacion_logica=True."""
        self.eliminacion_logica = True
        self.save(update_fields=["eliminacion_logica"])
        return 1, {self._meta.label: 1}


class AuditableModel(SoftDeleteModel):
    """
    Mixin de auditoría reutilizable: toda operación CUD (save / delete lógico)
    se ejecuta en transaction.atomic() junto con su registro en TB_AUDITORIA_LOGS.

    Las subclases pueden declarar CAMPOS_ESTADO para que su cambio se
    registre como STATE_CHG (p. ej. ('estado_cita',)).

    Aviso: bulk_create / bulk_update / QuerySet.update() NO pasan por save();
    en entidades auditadas usar siempre instancia.save().
    """

    CAMPOS_ESTADO: tuple[str, ...] = ()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        with transaction.atomic():
            antes = None
            if not self._state.adding:
                previo = type(self)._base_manager.filter(pk=self.pk).first()
                antes = audit.snapshot(previo) if previo else None
            super().save(*args, **kwargs)
            despues = audit.snapshot(type(self)._base_manager.get(pk=self.pk))
            audit.registrar_cambio(self, antes, despues, self.CAMPOS_ESTADO)


# ───────────────────────── Grupo A: seguridad ─────────────────────────
class Rol(AuditableModel):
    id_rol = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nombre_rol = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(blank=True, default="")
    nivel_acceso = models.IntegerField()
    matriz_configurada = models.BooleanField(default=False)

    class Meta:
        db_table = "TB_ROLES"

    def __str__(self):
        return self.nombre_rol


class Permiso(AuditableModel):
    id_permiso = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    codigo_permiso = models.CharField(max_length=100, unique=True)
    modulo = models.CharField(max_length=50)
    descripcion = models.TextField(blank=True, default="")

    class Meta:
        db_table = "TB_PERMISOS"

    def __str__(self):
        return self.codigo_permiso


class RolPermiso(AuditableModel):
    id_rol_permiso = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rol = models.ForeignKey(
        Rol, on_delete=models.PROTECT, db_column="id_rol", related_name="rol_permisos"
    )
    permiso = models.ForeignKey(
        Permiso, on_delete=models.PROTECT, db_column="id_permiso", related_name="rol_permisos"
    )

    class Meta:
        db_table = "TB_ROL_PERMISOS"
        constraints = [
            models.UniqueConstraint(
                fields=["rol", "permiso"],
                condition=models.Q(eliminacion_logica=False),
                name="uq_rol_permiso_activo",
            )
        ]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # F20: propagación inmediata de la matriz RBAC
        transaction.on_commit(lambda rid=self.rol_id: cache.delete(f"permisos:rol:{rid}"))


# ───────────────────────── Grupo B: personas (base mínima) ─────────────────────────
class Persona(AuditableModel):
    class TipoDocumento(models.TextChoices):
        DNI = "DNI", "DNI"
        CE = "CE", "Carné de extranjería"
        PASAPORTE = "PASAPORTE", "Pasaporte"

    id_persona = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tipo_documento = models.CharField(max_length=10, choices=TipoDocumento.choices)
    nro_documento = models.CharField(max_length=12, unique=True)
    nombres = models.CharField(max_length=150)
    apellidos = models.CharField(max_length=150)
    fecha_nacimiento = models.DateField(null=True, blank=True)
    sexo = models.CharField(max_length=1, blank=True, default="")
    telefono = models.CharField(max_length=30, blank=True, default="")
    email = models.CharField(max_length=254, blank=True, default="")
    direccion = models.TextField(blank=True, default="")

    class Meta:
        db_table = "TB_PERSONAS"

    def __str__(self):
        return f"{self.nombres} {self.apellidos}"


class Usuario(AuditableModel, AbstractBaseUser):
    id_usuario = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    persona = models.ForeignKey(
        Persona,
        on_delete=models.PROTECT,
        db_column="id_persona",
        null=True,
        blank=True,
        related_name="usuarios",
    )
    rol = models.ForeignKey(
        Rol, on_delete=models.PROTECT, db_column="id_rol", related_name="usuarios"
    )
    username = models.CharField(max_length=150, unique=True)
    email = models.EmailField(max_length=254, unique=True)
    # Columnas de AbstractBaseUser renombradas según el esquema de Vitalis_BD
    password = models.CharField(max_length=255, db_column="password_hash")  # Argon2id
    last_login = models.DateTimeField(null=True, blank=True, db_column="ultimo_acceso")
    activo = models.BooleanField(default=True)
    jwt_version = models.CharField(max_length=32, default="", editable=False)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]
    CAMPOS_ESTADO = ("activo",)

    objects = UsuarioManager()

    class Meta:
        db_table = "TB_USUARIOS"

    @property
    def is_active(self) -> bool:
        return self.activo

    def __str__(self):
        return self.username


# ───────────────────────── Auditoría forense (append-only) ─────────────────────────
class AuditoriaLog(models.Model):
    class Operacion(models.TextChoices):
        INSERT = "INSERT", "INSERT"
        UPDATE = "UPDATE", "UPDATE"
        DELETE_LOGICO = "DELETE_LOGICO", "DELETE_LOGICO"
        STATE_CHG = "STATE_CHG", "STATE_CHG"

    id_auditoria = models.BigAutoField(primary_key=True)
    usuario_responsable = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        db_column="id_usuario_responsable",
        null=True,
        blank=True,
        related_name="+",
    )
    entidad_auditada = models.CharField(max_length=100)
    id_registro_afectado = models.UUIDField()
    operacion = models.CharField(max_length=15, choices=Operacion.choices)
    payload_before = models.JSONField(null=True, blank=True)
    payload_after = models.JSONField(null=True, blank=True)
    ip_origen = models.GenericIPAddressField(null=True, blank=True)
    timestamp_utc = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        db_table = "TB_AUDITORIA_LOGS"
        indexes = [
            models.Index(fields=["entidad_auditada", "id_registro_afectado"], name="idx_audit_entidad_reg"),
            models.Index(fields=["-timestamp_utc"], name="idx_audit_ts"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AuditoriaInmutableError("No se puede modificar un registro de auditoría.")
        kwargs["force_insert"] = True
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AuditoriaInmutableError("No se puede eliminar un registro de auditoría.")