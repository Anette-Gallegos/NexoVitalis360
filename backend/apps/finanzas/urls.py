from rest_framework.routers import SimpleRouter

from .views import ComprobanteViewSet, ConvenioViewSet, LiquidacionViewSet, PagoViewSet, PaqueteViewSet

router = SimpleRouter()
router.register("paquetes", PaqueteViewSet, basename="finanzas-paquetes")
router.register("convenios", ConvenioViewSet, basename="finanzas-convenios")
router.register("pagos", PagoViewSet, basename="finanzas-pagos")
router.register("comprobantes", ComprobanteViewSet, basename="finanzas-comprobantes")
router.register("liquidaciones", LiquidacionViewSet, basename="finanzas-liquidaciones")

urlpatterns = router.urls
