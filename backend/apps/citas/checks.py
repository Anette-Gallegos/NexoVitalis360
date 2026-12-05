from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.security, deploy=True)
def verificar_respaldo_financiero(app_configs, **kwargs):
    """`manage.py check --deploy` falla si el bypass de desarrollo sigue activo."""
    if not getattr(settings, "CITAS_OMITIR_RESPALDO_FINANCIERO", False):
        return []
    return [
        Error(
            "CITAS_OMITIR_RESPALDO_FINANCIERO=True permite agendar sin paquete ni pago validado.",
            hint="Solo para desarrollo mientras PKG-05 no exista. Desactívelo y configure "
            "CITAS_MODELO_PAQUETES / CITAS_MODELO_PAGOS.",
            id="citas.E001",
        )
    ]
