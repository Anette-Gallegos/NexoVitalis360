from django.apps import AppConfig


class TelemedicinaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.telemedicina"
    label = "telemedicina"
    verbose_name = "Telemedicina y Calidad de Atención"

    def ready(self):
        from . import checks, signals  # noqa: F401
