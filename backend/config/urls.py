from django.urls import include, path

urlpatterns = [
    path("api/v1/auth/", include("apps.core.urls")),
    path("api/v1/gobernanza/", include("apps.gobernanza.urls")),
    path("api/v1/filiacion/", include("apps.filiacion.urls")),
    path("api/v1/citas/", include("apps.citas.urls")),
    path("api/v1/historia-clinica/", include("apps.historia_clinica.urls")),
    path("api/v1/finanzas/", include("apps.finanzas.urls")),
    path("api/v1/telemedicina/", include("apps.telemedicina.urls")),
]