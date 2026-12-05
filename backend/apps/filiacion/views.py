import json

from django.db.models import BooleanField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.response import Response

from apps.core.mixins import AuditViewMixin

from . import constants as C
from . import services
from .models import Apoderado, CampanaSalud, Consentimiento, Paciente, Pretriaje
from .permissions import RolPorAccionPermission, rol_de
from .serializers import (
    ApoderadoSerializer,
    ApoderadoWriteSerializer,
    CampanaSerializer,
    ConsentimientoSerializer,
    ConsentimientoSubirSerializer,
    PacienteSerializer,
    PacienteWriteSerializer,
    PretriajeAuditadoSerializer,
    PretriajeSerializer,
    PretriajeWriteSerializer,
)

UUID_REGEX = "[0-9a-fA-F-]{36}"


class FiliacionPagination(PageNumberPagination):
    page_size = 25
    max_page_size = 25
    page_size_query_param = None


class PDFRenderer(BaseRenderer):
    media_type = "application/pdf"
    format = "pdf"
    charset = None
    render_style = "binary"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)
        return json.dumps(data, default=str).encode("utf-8")  # errores como JSON


def _es_apoderado(usuario) -> bool:
    return rol_de(usuario) in C.ROLES_APODERADO


# ───────────────────────── Pacientes ─────────────────────────
class PacienteViewSet(AuditViewMixin, viewsets.ModelViewSet):
    """GUI-0007 / MOD_CREAR_PACIENTE_001 + sub-recursos de B1 y B2."""

    permission_classes = [IsAuthenticated, RolPorAccionPermission]
    pagination_class = FiliacionPagination
    lookup_value_regex = UUID_REGEX
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    roles_por_accion = {
        "list": C.ROLES_LECTURA,
        "retrieve": C.ROLES_LECTURA,
        "create": C.ROLES_GESTION,
        "partial_update": C.ROLES_GESTION,
        "destroy": C.ROLES_GESTION,
        "semaforo_habilitacion": C.ROLES_LECTURA,
        "apoderados": {"GET": C.ROLES_LECTURA, "POST": C.ROLES_GESTION},
        "pretriaje": {"GET": C.ROLES_LECTURA, "POST": C.ROLES_CLINICOS},
        "consentimiento_versiones": C.ROLES_LECTURA,
        "consentimiento_plantilla_pdf": C.ROLES_LECTURA,
        "consentimiento_subir_firmado": C.ROLES_LECTURA,
    }

    def get_queryset(self):
        ultimo = (
            Pretriaje.objects.filter(paciente=OuterRef("pk"))
            .order_by("-fecha_registro")
            .values("alerta_roja")[:1]
        )
        qs = (
            Paciente.objects.select_related("persona", "apoderado__persona")
            .annotate(
                alerta_roja_vigente=Coalesce(
                    Subquery(ultimo, output_field=BooleanField()),
                    Value(False),
                    output_field=BooleanField(),
                )
            )
            .order_by("persona__apellidos", "persona__nombres")
        )
        usuario = self.request.user
        if _es_apoderado(usuario):  # el apoderado solo ve a sus hijos
            qs = qs.filter(apoderado__persona_id=usuario.persona_id)

        params = self.request.query_params
        for token in (params.get("search") or "").split():
            qs = qs.filter(
                Q(persona__nombres__icontains=token)
                | Q(persona__apellidos__icontains=token)
                | Q(persona__nro_documento__icontains=token)
                | Q(codigo_paciente__icontains=token)
            )
        if params.get("estado"):
            qs = qs.filter(estado_operativo=params["estado"])
        etiqueta = (params.get("etiqueta") or "").upper()
        if etiqueta == "TEA":
            qs = qs.filter(es_tea=True)
        elif etiqueta == "TDAH":
            qs = qs.filter(es_tdah=True)
        elif etiqueta in ("COMPLEJO", "CASO PSICOLÓGICO COMPLEJO", "CASO PSICOLOGICO COMPLEJO"):
            qs = qs.filter(caso_psicologico_complejo=True)
        return qs

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return PacienteWriteSerializer
        return PacienteSerializer

    # ── CRUD ──
    def create(self, request, *args, **kwargs):
        ser = PacienteWriteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        paciente = services.crear_paciente(ser.validated_data, request.user)
        return Response(PacienteSerializer(paciente).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        paciente = self.get_object()
        ser = PacienteWriteSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        paciente = services.actualizar_paciente(paciente, ser.validated_data, request.user)
        return Response(PacienteSerializer(paciente).data)

    def destroy(self, request, *args, **kwargs):
        services.baja_logica_paciente(self.get_object(), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ── Semáforo ──
    @action(detail=True, methods=["get"], url_path="semaforo-habilitacion")
    def semaforo_habilitacion(self, request, pk=None):
        return Response(services.calcular_semaforo_habilitacion(self.get_object()))

    # ── Apoderados ──
    @action(detail=True, methods=["get", "post"], url_path="apoderados")
    def apoderados(self, request, pk=None):
        paciente = self.get_object()
        if request.method == "POST":
            ser = ApoderadoWriteSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            apoderado = services.registrar_apoderado(paciente, ser.validated_data, request.user)
            return Response(ApoderadoSerializer(apoderado).data, status=status.HTTP_201_CREATED)
        apoderado = paciente.apoderado
        datos = [ApoderadoSerializer(apoderado).data] if apoderado and not apoderado.eliminacion_logica else []
        return Response(datos)

    # ── Pre-triaje ──
    @action(detail=True, methods=["get", "post"], url_path="pretriaje")
    def pretriaje(self, request, pk=None):
        paciente = self.get_object()
        if request.method == "POST":
            ser = PretriajeWriteSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            pretriaje = services.registrar_pretriaje(paciente, ser.validated_data, request.user)
            return Response(PretriajeSerializer(pretriaje).data, status=status.HTTP_201_CREATED)
        qs = Pretriaje.objects.filter(paciente=paciente).select_related("registrado_por").order_by("-fecha_registro")
        pagina = self.paginate_queryset(qs)
        return self.get_paginated_response(PretriajeSerializer(pagina, many=True).data)

    # ── Consentimiento ──
    @action(detail=True, methods=["get"], url_path="consentimiento")
    def consentimiento_versiones(self, request, pk=None):
        paciente = self.get_object()
        qs = Consentimiento.objects.filter(paciente=paciente).select_related("registrado_por").order_by(
            "tipo_consentimiento", "-numero_version"
        )
        return Response(ConsentimientoSerializer(qs, many=True).data)

    @action(
        detail=True,
        methods=["get"],
        url_path="consentimiento/plantilla-pdf",
        renderer_classes=[JSONRenderer, PDFRenderer],
    )
    def consentimiento_plantilla_pdf(self, request, pk=None):
        paciente = self.get_object()
        tipo = request.query_params.get("tipo", Consentimiento.Tipo.GENERAL)
        contenido = services.generar_plantilla_consentimiento(paciente, tipo, request.user)
        respuesta = HttpResponse(contenido, content_type="application/pdf")
        respuesta["Content-Disposition"] = (
            f'inline; filename="consentimiento_{paciente.codigo_paciente}_{timezone.now():%Y%m%d}.pdf"'
        )
        return respuesta

    @action(
        detail=True,
        methods=["post"],
        url_path="consentimiento/subir-firmado",
        parser_classes=[MultiPartParser, FormParser],
    )
    def consentimiento_subir_firmado(self, request, pk=None):
        paciente = self.get_object()
        ser = ConsentimientoSubirSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        consentimiento = services.registrar_consentimiento_firmado(
            paciente,
            ser.validated_data["archivo"],
            ser.validated_data["tipo_consentimiento"],
            request.user,
        )
        return Response(ConsentimientoSerializer(consentimiento).data, status=status.HTTP_201_CREATED)


# ───────────────────────── Apoderados (detalle) ─────────────────────────
class ApoderadoViewSet(
    AuditViewMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated, RolPorAccionPermission]
    serializer_class = ApoderadoSerializer
    lookup_value_regex = UUID_REGEX
    roles_por_accion = {
        "retrieve": C.ROLES_LECTURA,
        "partial_update": C.ROLES_GESTION,
        "destroy": C.ROLES_GESTION,
    }

    def get_queryset(self):
        qs = Apoderado.objects.select_related("persona")
        usuario = self.request.user
        if _es_apoderado(usuario):
            qs = qs.filter(persona_id=usuario.persona_id)
        return qs

    def partial_update(self, request, *args, **kwargs):
        apoderado = self.get_object()
        ser = ApoderadoWriteSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        apoderado = services.actualizar_apoderado(apoderado, ser.validated_data, request.user)
        return Response(ApoderadoSerializer(apoderado).data)

    def destroy(self, request, *args, **kwargs):
        services.baja_logica_apoderado(self.get_object(), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ───────────────────────── Pre-triaje (detalle) ─────────────────────────
class PretriajeViewSet(AuditViewMixin, viewsets.GenericViewSet):
    """MDL_TRIAJE_001 (PATCH) y MDL_TRIAJE_002 (GET auditado)."""

    permission_classes = [IsAuthenticated, RolPorAccionPermission]
    serializer_class = PretriajeSerializer
    lookup_value_regex = UUID_REGEX
    roles_por_accion = {
        "retrieve": C.ROLES_LECTURA,
        "partial_update": C.ROLES_CLINICOS,
    }

    def get_queryset(self):
        qs = Pretriaje.objects.select_related("paciente", "registrado_por")
        usuario = self.request.user
        if _es_apoderado(usuario):
            qs = qs.filter(paciente__apoderado__persona_id=usuario.persona_id)
        return qs

    def retrieve(self, request, *args, **kwargs):
        return Response(PretriajeAuditadoSerializer(self.get_object()).data)

    def partial_update(self, request, *args, **kwargs):
        pretriaje = self.get_object()
        ser = PretriajeWriteSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        pretriaje = services.actualizar_pretriaje(pretriaje, ser.validated_data, request.user)
        return Response(PretriajeSerializer(pretriaje).data)


# ───────────────────────── Consentimientos (anulación) ─────────────────────────
class ConsentimientoViewSet(AuditViewMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """ILA-0085: anulación lógica de una versión de consentimiento."""

    permission_classes = [IsAuthenticated, RolPorAccionPermission]
    serializer_class = ConsentimientoSerializer
    queryset = Consentimiento.objects.all()
    lookup_value_regex = UUID_REGEX
    roles_por_accion = {"destroy": C.ROLES_ADMINISTRACION}

    def destroy(self, request, *args, **kwargs):
        services.anular_consentimiento(self.get_object(), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ───────────────────────── Campañas de salud ─────────────────────────
class CampanaViewSet(AuditViewMixin, viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, RolPorAccionPermission]
    serializer_class = CampanaSerializer
    pagination_class = FiliacionPagination
    lookup_value_regex = UUID_REGEX
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    roles_por_accion = {
        "list": C.ROLES_CLINICOS,
        "retrieve": C.ROLES_CLINICOS,
        "create": C.ROLES_ADMINISTRACION,
        "partial_update": C.ROLES_ADMINISTRACION,
        "destroy": C.ROLES_ADMINISTRACION,
    }

    def get_queryset(self):
        qs = CampanaSalud.objects.order_by("-fecha_inicio")
        params = self.request.query_params
        if params.get("activo") in ("true", "false"):
            qs = qs.filter(activo=params["activo"] == "true")
        if params.get("vigente") == "true":
            hoy = timezone.localdate()
            qs = qs.filter(activo=True, fecha_inicio__lte=hoy, fecha_fin__gte=hoy)
        return qs

    def perform_create(self, serializer):
        serializer.save(registrado_por=self.request.user)

    def perform_destroy(self, instance):
        instance.delete()  # baja lógica auditada
