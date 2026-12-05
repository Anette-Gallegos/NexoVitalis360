from rest_framework.routers import DefaultRouter

from .views import CitaViewSet, EspecialidadViewSet, EspecialistaViewSet, HorarioViewSet

router = DefaultRouter()
router.register("especialidades", EspecialidadViewSet, basename="especialidad")
router.register("especialistas", EspecialistaViewSet, basename="especialista")
router.register("horarios", HorarioViewSet, basename="horario")
router.register("reservas", CitaViewSet, basename="cita")

urlpatterns = router.urls
