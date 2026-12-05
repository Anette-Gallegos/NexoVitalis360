import uuid

from django.db import models
from django.utils import timezone

from apps.core.models import AuditableModel, Persona, Usuario

from . import constants as C
from .rules import calcular_edad

# NOTA: TB_PERSONAS ya está definida en core (core.Persona). No se redefine aquí
# para no duplicar db_table; Apoderado y Paciente la extienden por OneToOne (PK = FK).


def generar_codigo_paciente() -> str:
    return f"PAC-{uuid.uuid4().hex[:10].upper()}"


# ───────────────────────── TB_APODERADOS ─────────────────────────
class Apoderado(AuditableModel):
    class Vinculo(models.TextChoices):
        PADRE = "PADRE", "Padre"
        MADRE = "MADRE", "Madre"
        TUTOR_LEGAL = "TUTOR_LEGAL", "Tutor legal"

    class Estado(models.TextChoices):
        ACTIVO = "Activo", "Activo"
        INACTIVO = "Inactivo", "Inactivo"

    persona = models.OneToOneField(
        Persona,
        primary_key=True,
        on_delete=models.PROTECT,
        db_column="id_apoderado",
        related_name="apoderado",
    )
    vinculo_parentesco = models.CharField(max_length=15, choices=Vinculo.choices)
    ocupacion = models.CharField(max_length=150, blank=True, default="")
    contacto_emergencia = models.CharField(max_length=150, blank=True, default="")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ACTIVO)

    CAMPOS_ESTADO = ("estado",)

    class Meta:
        db_table = "TB_APODERADOS"

    @property
    def id_apoderado(self):
        return self.persona_id

    @property
    def esta_activo(self) -> bool:
        return self.estado == self.Estado.ACTIVO and not self.eliminacion_logica

    def __str__(self):
        return f"Apoderado {self.persona_id}"


# ───────────────────────── TB_PACIENTES ─────────────────────────
class Paciente(AuditableModel):
    class EstadoOperativo(models.TextChoices):
        ACTIVO = C.ESTADO_ACTIVO, "Activo"
        REINGRESO = C.ESTADO_REINGRESO, "Reingreso"
        INACTIVO = C.ESTADO_INACTIVO, "Inactivo"

    persona = models.OneToOneField(
        Persona,
        primary_key=True,
        on_delete=models.PROTECT,
        db_column="id_paciente",
        related_name="paciente",
    )
    apoderado = models.ForeignKey(
        Apoderado,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_apoderado",
        related_name="pacientes",
    )
    codigo_paciente = models.CharField(
        max_length=20, unique=True, default=generar_codigo_paciente, editable=False
    )
    tipo_sangre = models.CharField(max_length=5, blank=True, default="")
    alergias_cronicas = models.TextField(blank=True, default="")
    antecedentes_perinatales = models.TextField(blank=True, default="")
    colegio_grado = models.CharField(max_length=150, blank=True, default="")

    # Campos exigidos por la especificación PKG-01 (MOD_CREAR_PACIENTE_001)
    estado_operativo = models.CharField(
        max_length=10, choices=EstadoOperativo.choices, default=EstadoOperativo.ACTIVO
    )
    fecha_reingreso = models.DateTimeField(null=True, blank=True)
    telefono_secundario = models.CharField(max_length=30, blank=True, default="")
    es_tea = models.BooleanField(default=False)
    es_tdah = models.BooleanField(default=False)
    caso_psicologico_complejo = models.BooleanField(default=False)
    comorbilidades = models.TextField(blank=True, default="")

    CAMPOS_ESTADO = ("estado_operativo",)

    class Meta:
        db_table = "TB_PACIENTES"
        indexes = [models.Index(fields=["estado_operativo"], name="idx_paciente_estado")]

    @property
    def id_paciente(self):
        return self.persona_id

    @property
    def edad_anios(self) -> int | None:
        fn = self.persona.fecha_nacimiento
        return calcular_edad(fn)[0] if fn else None

    @property
    def edad_meses(self) -> int | None:
        fn = self.persona.fecha_nacimiento
        return calcular_edad(fn)[1] if fn else None

    @property
    def edad_calculada(self) -> str:
        if not self.persona.fecha_nacimiento:
            return ""
        anios, meses = calcular_edad(self.persona.fecha_nacimiento)
        return f"{anios} años, {meses} meses"

    def __str__(self):
        return f"{self.codigo_paciente} · {self.persona}"


# ───────────────────────── TB_PRETRIAJE_CLINICO ─────────────────────────
class Pretriaje(AuditableModel):
    class Clasificacion(models.TextChoices):
        ROJO = C.CLAS_ROJO, "Rojo"
        AMARILLO = C.CLAS_AMARILLO, "Amarillo"
        VERDE = C.CLAS_VERDE, "Verde"

    id_pretriaje = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, db_column="id_paciente", related_name="pretriajes"
    )
    apoderado = models.ForeignKey(
        Apoderado, on_delete=models.PROTECT, db_column="id_apoderado", related_name="pretriajes"
    )
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    talla_cm = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    imc = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    temperatura_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    presion_arterial = models.CharField(max_length=15, blank=True, default="")
    frecuencia_cardiaca = models.IntegerField(null=True, blank=True)
    saturacion_o2 = models.IntegerField(null=True, blank=True)
    clasificacion_urgencia = models.CharField(
        max_length=10, choices=Clasificacion.choices, default=Clasificacion.VERDE
    )
    alerta_roja = models.BooleanField(default=False)
    condiciones_riesgo = models.JSONField(default=list, blank=True)
    antecedentes = models.TextField(blank=True, default="")
    observaciones = models.TextField(blank=True, default="")
    fecha_registro = models.DateTimeField(default=timezone.now, editable=False)
    registrado_por = models.ForeignKey(
        Usuario,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_usuario_registro",
        related_name="+",
    )

    CAMPOS_ESTADO = ("clasificacion_urgencia",)

    class Meta:
        db_table = "TB_PRETRIAJE_CLINICO"
        indexes = [
            models.Index(fields=["paciente", "-fecha_registro"], name="idx_pretriaje_pac_fecha"),
        ]

    def __str__(self):
        return f"Pretriaje {self.id_pretriaje} ({self.clasificacion_urgencia})"


# ───────────────────────── TB_CONSENTIMIENTOS ─────────────────────────
class Consentimiento(AuditableModel):
    class Tipo(models.TextChoices):
        GENERAL = "GENERAL", "General"
        TELECONSULTA = "TELECONSULTA", "Teleconsulta"
        TERAPIA = "TERAPIA", "Terapia"

    id_consentimiento = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        db_column="id_paciente",
        related_name="consentimientos",
    )
    apoderado = models.ForeignKey(
        Apoderado,
        on_delete=models.PROTECT,
        db_column="id_apoderado",
        related_name="consentimientos",
    )
    tipo_consentimiento = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.GENERAL)
    numero_version = models.PositiveIntegerField(default=1)  # v1.0, v2.0, ...
    firmado = models.BooleanField(default=False)
    fecha_firma = models.DateTimeField(null=True, blank=True)
    url_documento_s3 = models.TextField(blank=True, default="")
    hash_integridad = models.CharField(max_length=64, blank=True, default="")
    mime_type = models.CharField(max_length=50, blank=True, default="")
    tamano_bytes = models.PositiveIntegerField(default=0)
    vigente = models.BooleanField(default=False)
    registrado_por = models.ForeignKey(
        Usuario,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_usuario_registro",
        related_name="+",
    )
    fecha_creacion = models.DateTimeField(default=timezone.now, editable=False)

    CAMPOS_ESTADO = ("vigente",)

    class Meta:
        db_table = "TB_CONSENTIMIENTOS"
        constraints = [
            models.UniqueConstraint(
                fields=["paciente", "tipo_consentimiento", "numero_version"],
                name="uq_consent_version",
            ),
            models.UniqueConstraint(
                fields=["paciente", "tipo_consentimiento"],
                condition=models.Q(vigente=True, eliminacion_logica=False),
                name="uq_consent_vigente_unico",
            ),
        ]

    @property
    def version(self) -> str:
        return f"v{self.numero_version}.0"

    def __str__(self):
        return f"{self.tipo_consentimiento} {self.version} · {self.paciente_id}"


# ───────────────────────── TB_CAMPANAS_SALUD ─────────────────────────
class CampanaSalud(AuditableModel):
    id_campana = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True, default="")
    especialidad_objetivo = models.CharField(max_length=100, blank=True, default="")
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    descuento_porcentaje = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    cupos_totales = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)
    registrado_por = models.ForeignKey(
        Usuario,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="id_usuario_registro",
        related_name="+",
    )

    CAMPOS_ESTADO = ("activo",)

    class Meta:
        db_table = "TB_CAMPANAS_SALUD"

    def __str__(self):
        return self.nombre
