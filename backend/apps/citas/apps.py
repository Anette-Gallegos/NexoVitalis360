from django.apps import AppConfig


class CitasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.citas"
    label = "citas"
    verbose_name = "PKG-02 · Citas y Agendas"

    def ready(self):
        from . import checks  # noqa: F401  (registra los system checks)
        from . import signals  # noqa: F401  (registra receptores de señales)
