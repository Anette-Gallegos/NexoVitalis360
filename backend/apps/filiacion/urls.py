from rest_framework.routers import SimpleRouter

from .views import (
    ApoderadoViewSet,
    CampanaViewSet,
    ConsentimientoViewSet,
    PacienteViewSet,
    PretriajeViewSet,
)

app_name = "filiacion"

router = SimpleRouter()
router.register("pacientes", PacienteViewSet, basename="paciente")
router.register("apoderados", ApoderadoViewSet, basename="apoderado")
router.register("pretriaje", PretriajeViewSet, basename="pretriaje")
router.register("consentimientos", ConsentimientoViewSet, basename="consentimiento")
router.register("campanas", CampanaViewSet, basename="campana")

urlpatterns = router.urls
