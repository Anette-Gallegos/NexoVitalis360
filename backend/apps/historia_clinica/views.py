from uuid import UUID

from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.mixins import AuditViewMixin  # fija usuario + IP para la auditoría

from . import catalogo_cie10, services
from . import constants as C
from .exceptions import invalido, no_encontrado, prohibido
from .models import (
    DerivacionClinica,
    DiagnosticoCIE10,
    DocumentoComplementario,
    EvolucionSesion,
    HistoriaClinica,
    RecetaMedica,
)
from .permissions import (
    COMPLETO,
    DENEGADO,
    METADATA,
    RESUMEN,
    AccesoHistoriaClinica,
    actor_de,
    modo_evolucion,
    modo_paciente,
)
from .serializers import (
    DerivacionCrearSerializer,
    DerivacionEstadoSerializer,
    DerivacionSerializer,
    DiagnosticoCrearSerializer,
    DiagnosticoSerializer,
    DocumentoCrearSerializer,
    DocumentoSerializer,
    EvolucionCrearSerializer,
    EvolucionEditarSerializer,
    EvolucionSerializer,
    RecetaAnularSerializer,
    RecetaCrearSerializer,
    RecetaSerializer,
    ResumenBasalSerializer,
)


class Paginacion25(PageNumberPagination):
    page_size = 25
    max_page_size = 25  # CLAUDE.md: máx. 25 filas en el DOM


class _Base(AuditViewMixin, APIView):
    permission_classes = [IsAuthenticated, AccesoHistoriaClinica]

    def ctx(self, request):
        return {"request": request, "actor": actor_de(request)}


def _uuid_param(request, nombre):
    valor = request.query_params.get(nombre)
    if not valor:
        return None
    try:
        return UUID(valor)
    except ValueError as exc:
        raise invalido("PARAMETRO_INVALIDO", f"'{nombre}' debe ser un UUID válido.") from exc


def _qs_evoluciones():
    return EvolucionSesion.objects.select_related(
        "historia__paciente__persona", "especialidad", "especialista__persona", "cita__horario"
    ).prefetch_related("diagnosticos")


def _cargar_evolucion(actor, pk):
    evo = _qs_evoluciones().filter(pk=pk).first()
    if evo is None:
        raise no_encontrado("EVOLUCION_NO_ENCONTRADA", "La evolución no existe.")
    modo = modo_evolucion(actor, evo)
    if modo == DENEGADO:
        raise prohibido("SIN_ACCESO_CLINICO", "No tiene acceso a esta evolución.")
    return evo, modo


# ═════════════════════════ Expediente ═════════════════════════
class ExpedienteView(_Base):
    def get(self, request, paciente_id):
        return Response(services.construir_expediente(actor_de(request), paciente_id))


class ResumenBasalView(_Base):
    def patch(self, request, paciente_id):
        ser = ResumenBasalSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        historia = services.actualizar_resumen_basal(
            actor=actor_de(request), paciente_id=paciente_id, resumen=ser.validated_data["resumen_basal"]
        )
        return Response({"id_historia": historia.pk, "resumen_basal": historia.resumen_basal})


# ═════════════════════════ Evoluciones ═════════════════════════
class EvolucionesPacienteView(_Base):
    def get(self, request, paciente_id):
        actor = actor_de(request)
        if modo_paciente(actor, paciente_id) == DENEGADO:
            raise prohibido("SIN_RELACION_CLINICA", "No tiene acceso al historial de este paciente.")

        historia = HistoriaClinica.objects.filter(paciente_id=paciente_id).first()
        qs = _qs_evoluciones().filter(historia=historia) if historia else EvolucionSesion.objects.none()
        if actor.areas_admin is not None:
            qs = qs.filter(especialidad__area_clinica__in=actor.areas_admin)

        if (esp := _uuid_param(request, "especialidad")):
            qs = qs.filter(especialidad_id=esp)
        if (espta := _uuid_param(request, "especialista")):
            qs = qs.filter(especialista_id=espta)
        if (nro := request.query_params.get("nro_sesion")):
            if not nro.isdigit():
                raise invalido("PARAMETRO_INVALIDO", "'nro_sesion' debe ser numérico.")
            qs = qs.filter(nro_sesion_consecutivo=int(nro))
        estado = (request.query_params.get("estado") or "").lower()
        if estado in ("borrador", "cerrada"):
            qs = qs.filter(firmado_cerrado=(estado == "cerrada"))
        if (cie := request.query_params.get("cie10")):
            qs = qs.filter(
                diagnosticos__codigo_cie10__istartswith=cie.strip(), diagnosticos__eliminacion_logica=False
            ).distinct()

        paginador = Paginacion25()
        pagina = paginador.paginate_queryset(qs.order_by("-fecha_registro"), request, view=self)
        return paginador.get_paginated_response(EvolucionSerializer(pagina, many=True, context=self.ctx(request)).data)

    def post(self, request, paciente_id):
        ser = EvolucionCrearSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        actor = actor_de(request)
        evo = services.crear_evolucion(actor=actor, paciente_id=paciente_id, **ser.validated_data)
        evo = _qs_evoluciones().get(pk=evo.pk)
        return Response(EvolucionSerializer(evo, context=self.ctx(request)).data, status=status.HTTP_201_CREATED)


class EvolucionDetalleView(_Base):
    def get(self, request, pk):
        evo, _ = _cargar_evolucion(actor_de(request), pk)
        return Response(EvolucionSerializer(evo, context=self.ctx(request)).data)

    def patch(self, request, pk):
        ser = EvolucionEditarSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        services.actualizar_evolucion(actor=actor_de(request), evolucion_id=pk, cambios=ser.validated_data)
        evo, _ = _cargar_evolucion(actor_de(request), pk)
        return Response(EvolucionSerializer(evo, context=self.ctx(request)).data)


class FirmarCerrarView(_Base):
    def post(self, request, pk):
        services.firmar_cerrar(actor=actor_de(request), evolucion_id=pk)
        evo, _ = _cargar_evolucion(actor_de(request), pk)
        return Response(
            {
                "evolucion": EvolucionSerializer(evo, context=self.ctx(request)).data,
                # PKG-02 puede ahora transicionar la cita a ATENDIDA (señal evolucion_cerrada).
                "cita_habilitada_para_atendida": True,
            }
        )


# ═════════════════════════ Diagnósticos ═════════════════════════
class CatalogoCie10View(_Base):
    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        return Response({"resultados": catalogo_cie10.buscar(q) if len(q) >= 2 else []})


class DiagnosticosView(_Base):
    def get(self, request, pk):
        evo, modo = _cargar_evolucion(actor_de(request), pk)
        if modo not in (COMPLETO, RESUMEN):
            raise prohibido("SIN_ACCESO_CLINICO", "Su rol no puede leer diagnósticos.")
        return Response(DiagnosticoSerializer(evo.diagnosticos.all(), many=True).data)

    def post(self, request, pk):
        ser = DiagnosticoCrearSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        diag = services.asignar_diagnostico(actor=actor_de(request), evolucion_id=pk, **ser.validated_data)
        return Response(DiagnosticoSerializer(diag).data, status=status.HTTP_201_CREATED)


class DiagnosticoDetalleView(_Base):
    def delete(self, request, pk, diagnostico_id):
        services.quitar_diagnostico(actor=actor_de(request), evolucion_id=pk, diagnostico_id=diagnostico_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ═════════════════════════ Recetas ═════════════════════════
class RecetasEvolucionView(_Base):
    def get(self, request, pk):
        evo, _ = _cargar_evolucion(actor_de(request), pk)
        recetas = RecetaMedica.all_objects.filter(evolucion=evo).select_related(
            "evolucion__historia__paciente", "evolucion__especialidad"
        ).order_by("-fecha_emision")
        return Response(RecetaSerializer(recetas, many=True, context=self.ctx(request)).data)

    def post(self, request, pk):
        ser = RecetaCrearSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        receta = services.emitir_receta(
            actor=actor_de(request), evolucion_id=pk,
            medicamentos=ser.validated_data["medicamentos_posologia"],
            indicaciones=ser.validated_data["indicaciones_generales"],
        )
        receta = RecetaMedica.all_objects.select_related(
            "evolucion__historia__paciente", "evolucion__especialidad"
        ).get(pk=receta.pk)
        return Response(RecetaSerializer(receta, context=self.ctx(request)).data, status=status.HTTP_201_CREATED)


class RecetaDescargarView(_Base):
    def get(self, request, pk):
        contenido, nombre = services.descargar_receta(actor=actor_de(request), receta_id=pk)
        resp = HttpResponse(contenido, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{nombre}"'
        resp["Cache-Control"] = "no-store"
        return resp


class RecetaAnularView(_Base):
    def post(self, request, pk):
        ser = RecetaAnularSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        receta = services.anular_receta(actor=actor_de(request), receta_id=pk, motivo=ser.validated_data["motivo"])
        return Response({"id_receta": receta.pk, "anulada": True})


# ═════════════════════════ Documentos ═════════════════════════
class DocumentosPacienteView(_Base):
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, paciente_id):
        if modo_paciente(actor_de(request), paciente_id) != COMPLETO:
            raise prohibido("SIN_ACCESO_CLINICO", "No tiene acceso a los documentos clínicos de este paciente.")
        qs = DocumentoComplementario.objects.filter(historia__paciente_id=paciente_id).order_by("-fecha_subida")
        paginador = Paginacion25()
        pagina = paginador.paginate_queryset(qs, request, view=self)
        return paginador.get_paginated_response(DocumentoSerializer(pagina, many=True).data)

    def post(self, request, paciente_id):
        ser = DocumentoCrearSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        doc = services.subir_documento(
            actor=actor_de(request), paciente_id=paciente_id, tipo_documento=d["tipo_documento"],
            titulo=d["titulo"], archivo=d["archivo"], id_evolucion=d["id_evolucion"],
        )
        return Response(DocumentoSerializer(doc).data, status=status.HTTP_201_CREATED)


class DocumentoDescargarView(_Base):
    def get(self, request, pk):
        contenido, mime, nombre = services.descargar_documento(actor=actor_de(request), documento_id=pk)
        resp = HttpResponse(contenido, content_type=mime)
        resp["Content-Disposition"] = f'attachment; filename="{nombre}"'
        resp["Cache-Control"] = "no-store"
        return resp


class DocumentoDetalleView(_Base):
    def delete(self, request, pk):
        services.baja_documento(actor=actor_de(request), documento_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ═════════════════════════ Derivaciones ═════════════════════════
def _qs_derivaciones():
    return DerivacionClinica.objects.select_related(
        "paciente__persona", "especialista_origen__persona", "especialidad_destino"
    )


class DerivacionesPacienteView(_Base):
    def get(self, request, paciente_id):
        actor = actor_de(request)
        if modo_paciente(actor, paciente_id) == DENEGADO:
            raise prohibido("SIN_RELACION_CLINICA", "No tiene acceso a este paciente.")
        qs = _qs_derivaciones().filter(paciente_id=paciente_id).order_by("-fecha_derivacion")
        return Response(DerivacionSerializer(qs, many=True, context=self.ctx(request)).data)

    def post(self, request, paciente_id):
        ser = DerivacionCrearSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        der = services.generar_derivacion(
            actor=actor_de(request), evolucion_id=d["id_evolucion"],
            id_especialidad_destino=d["id_especialidad_destino"], urgencia=d["urgencia"],
            motivo=d["motivo_derivacion"],
        )
        der = _qs_derivaciones().get(pk=der.pk)
        return Response(DerivacionSerializer(der, context=self.ctx(request)).data, status=status.HTTP_201_CREATED)


class DerivacionesBandejaView(_Base):
    """ILA-0076: bandeja de interconsultas según el rol."""

    def get(self, request):
        actor = actor_de(request)
        qs = _qs_derivaciones()
        if actor.es_especialista:
            qs = qs.filter(Q(especialista_origen=actor.especialista) | Q(especialidad_destino=actor.especialista.especialidad))
        elif actor.areas_admin is not None:
            qs = qs.filter(
                Q(especialidad_destino__area_clinica__in=actor.areas_admin)
                | Q(especialista_origen__especialidad__area_clinica__in=actor.areas_admin)
            )
        elif not (actor.es_gerente or actor.es_secretaria):
            raise prohibido("SIN_ACCESO_CLINICO", "Su rol no puede ver la bandeja de derivaciones.")

        if (estado := request.query_params.get("estado")) in C.EstadoDerivacion.values:
            qs = qs.filter(estado_validacion=estado)
        if (urg := request.query_params.get("urgencia")) in C.Urgencia.values:
            qs = qs.filter(urgencia=urg)

        paginador = Paginacion25()
        pagina = paginador.paginate_queryset(qs.order_by("-fecha_derivacion"), request, view=self)
        return paginador.get_paginated_response(DerivacionSerializer(pagina, many=True, context=self.ctx(request)).data)


class DerivacionEstadoView(_Base):
    def patch(self, request, pk):
        ser = DerivacionEstadoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        der = services.cambiar_estado_derivacion(
            actor=actor_de(request), derivacion_id=pk, nuevo_estado=d["estado_validacion"],
            motivo=d["motivo"], id_cita=d["id_cita"],
        )
        der = _qs_derivaciones().get(pk=der.pk)
        return Response(DerivacionSerializer(der, context=self.ctx(request)).data)
