from django.urls import path

from . import views as v

urlpatterns = [
    path("pacientes/<uuid:paciente_id>/expediente/", v.ExpedienteView.as_view(), name="hc-expediente"),
    path("pacientes/<uuid:paciente_id>/resumen-basal/", v.ResumenBasalView.as_view(), name="hc-resumen-basal"),
    path("pacientes/<uuid:paciente_id>/evoluciones/", v.EvolucionesPacienteView.as_view(), name="hc-evoluciones"),
    path("evoluciones/<uuid:pk>/", v.EvolucionDetalleView.as_view(), name="hc-evolucion"),
    path("evoluciones/<uuid:pk>/firmar-cerrar/", v.FirmarCerrarView.as_view(), name="hc-firmar-cerrar"),
    path("catalogo-cie10/", v.CatalogoCie10View.as_view(), name="hc-catalogo-cie10"),
    path("evoluciones/<uuid:pk>/diagnosticos/", v.DiagnosticosView.as_view(), name="hc-diagnosticos"),
    path(
        "evoluciones/<uuid:pk>/diagnosticos/<uuid:diagnostico_id>/",
        v.DiagnosticoDetalleView.as_view(),
        name="hc-diagnostico",
    ),
    path("evoluciones/<uuid:pk>/recetas/", v.RecetasEvolucionView.as_view(), name="hc-recetas"),
    path("recetas/<uuid:pk>/descargar-pdf/", v.RecetaDescargarView.as_view(), name="hc-receta-pdf"),
    path("recetas/<uuid:pk>/anular/", v.RecetaAnularView.as_view(), name="hc-receta-anular"),
    path("pacientes/<uuid:paciente_id>/documentos/", v.DocumentosPacienteView.as_view(), name="hc-documentos"),
    path("documentos/<uuid:pk>/descargar/", v.DocumentoDescargarView.as_view(), name="hc-documento-descarga"),
    path("documentos/<uuid:pk>/", v.DocumentoDetalleView.as_view(), name="hc-documento"),
    path("pacientes/<uuid:paciente_id>/derivaciones/", v.DerivacionesPacienteView.as_view(), name="hc-derivaciones"),
    path("derivaciones/", v.DerivacionesBandejaView.as_view(), name="hc-bandeja-derivaciones"),
    path("derivaciones/<uuid:pk>/estado/", v.DerivacionEstadoView.as_view(), name="hc-derivacion-estado"),
]
