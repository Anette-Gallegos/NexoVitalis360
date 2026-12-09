from django.urls import path

from . import views

urlpatterns = [
    # EDU-0019
    path("citas/<uuid:cita_id>/aprovisionar-sala/", views.AprovisionarSalaView.as_view(), name="tele-aprovisionar"),
    path("citas/<uuid:cita_id>/detalle-sala/", views.DetalleSalaView.as_view(), name="tele-detalle"),
    path("citas/<uuid:cita_id>/iniciar-sesion/", views.IniciarSesionView.as_view(), name="tele-iniciar"),
    path("citas/<uuid:cita_id>/finalizar-sesion/", views.FinalizarSesionView.as_view(), name="tele-finalizar"),
    path("citas/<uuid:cita_id>/regenerar-enlace/", views.RegenerarEnlaceView.as_view(), name="tele-regenerar"),
    path("acceso-publico/<str:token>/", views.AccesoPublicoView.as_view(), name="tele-acceso-publico"),
    # EDU-0036
    path("encuestas/validar-token/<str:token>/", views.ValidarTokenEncuestaView.as_view(), name="tele-encuesta-validar"),
    path("encuestas/responder/<str:token>/", views.ResponderEncuestaView.as_view(), name="tele-encuesta-responder"),
    path("encuestas/metricas/", views.MetricasEncuestasView.as_view(), name="tele-encuesta-metricas"),
]
