from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.security, deploy=True)
def telemedicina_en_produccion(app_configs, **kwargs):
    errores = []
    if getattr(settings, "TELEMEDICINA_SANDBOX", True):
        errores.append(
            Error(
                "TELEMEDICINA_SANDBOX=True en despliegue: las salas usan un proveedor de pruebas.",
                id="telemedicina.E001",
            )
        )
    else:
        faltan = [
            n
            for n in ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN")
            if not getattr(settings, n, "")
        ]
        if faltan:
            errores.append(
                Error(f"Faltan credenciales OAuth2 de Google: {', '.join(faltan)}.", id="telemedicina.E002")
            )
    return errores
