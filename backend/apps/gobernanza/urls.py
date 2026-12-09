from django.urls import path

from .bi import BI
from .operaciones import Auditoria, AuditoriaDetalle, Notificaciones, ReintentarNotificacion
from .seguridad import Matriz, Roles, UsuarioDetalle, UsuarioEstado, Usuarios

urlpatterns = [
    path("usuarios/", Usuarios.as_view()),
    path("usuarios/<uuid:pk>/", UsuarioDetalle.as_view()),
    path("usuarios/<uuid:pk>/toggle-activo/", UsuarioEstado.as_view()),
    path("roles/", Roles.as_view()),
    path("roles/<uuid:pk>/permisos/", Matriz.as_view()),
    path("auditoria/", Auditoria.as_view()),
    path("auditoria/<int:pk>/", AuditoriaDetalle.as_view()),
    path("notificaciones/", Notificaciones.as_view()),
    path("notificaciones/<uuid:pk>/reintentar/", ReintentarNotificacion.as_view()),
    path("bi/resumen-kpis/", BI.as_view()),
    path("bi/series-mensuales/", BI.as_view(operacion="series")),
    path("bi/exportar-reporte/", BI.as_view(operacion="exportar")),
]
