from django.apps import AppConfig


class GobernanzaConfig(AppConfig):
    name = "apps.gobernanza"

    def ready(self):
        from . import signals  # noqa: F401
