from uuid import UUID

from django.db.models import Prefetch
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core import audit

from . import constants as C
from . import permissions as perm
from . import services
from .models import Cita, Especialidad, Especialista, HistorialCita, Horario
from .pagination import PaginacionCitas, PaginacionHorarios
from .serializers import (
    BloquearHorarioSerializer,
    CitaDetalleSerializer,
    CitaListaSerializer,
    EspecialidadSerializer,
    EspecialistaActualizarSerializer,
    EspecialistaCrearSerializer,
    EspecialistaSerializer,
    GenerarLoteSerializer,
    HorarioSerializer,
    PrecondicionesSerializer,
    ReprogramarSerializer,
    ReservarCitaSerializer,
    TransicionarEstadoSerializer,
)


def _uuid_param(request, nombre: str):
    valor = request.query_params.get(nombre)
    if not valor:
        return None
    try:
        return UUID(valor)
    except ValueError as exc:
        raise ValidationError({nombre: "UUID inválido."}) from exc


class AuditoriaContextoMixin:
    """
    Garantiza usuario + IP en TB_AUDITORIA_LOGS aunque el middleware no los conozca:
    DRF autentica (JWT) después del middleware, así que el usuario se asigna en initial().
    El contexto es anidado: si ya existe uno, se restaura al terminar.
    """

    def dispatch(self, request, *args, **kwargs):
        token = audit.iniciar_contexto(ip=audit.obtener_ip_cliente(request))
        try:
            return super().dispatch(request, *args, **kwargs)
        finally:
            audit.finalizar_contexto(token)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        audit.asignar_usuario(request.user)


# ───────────────────────── Especialidades ─────────────────────────
class EspecialidadViewSet(
    AuditoriaContextoMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    serializer_class = EspecialidadSerializer
    permission_classes = [perm.LecturaAutenticadaEscrituraAdmin]
    pagination_class = None
    queryset = Especialidad.objects.order_by("nombre")

    def perform_create(self, serializer):
        perm.autorizar_area(self.request.user, serializer.validated_data["area_clinica"])
        serializer.save()


# ───────────────────────── Especialistas ─────────────────────────
class EspecialistaViewSet(AuditoriaContextoMixin, viewsets.ModelViewSet):
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_classes = [perm.LecturaAutenticadaEscrituraAdmin]
    pagination_class = PaginacionCitas

    def get_queryset(self):
        qs = Especialista.objects.select_related("persona", "especialidad").order_by(
            "persona__apellidos", "persona__nombres"
        )
        qs = perm.filtrar_especialistas(qs, self.request.user)
        esp = _uuid_param(self.request, "especialidad_id")
        if esp:
            qs = qs.filter(especialidad_id=esp)
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return EspecialistaCrearSerializer
        if self.action == "partial_update":
            return EspecialistaActualizarSerializer
        return EspecialistaSerializer

    def create(self, request, *args, **kwargs):
        s = EspecialistaCrearSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            esp_destino = Especialidad.objects.get(pk=s.validated_data["id_especialidad"])
        except Especialidad.DoesNotExist as exc:
            raise NotFound("Especialidad inexistente.") from exc
        perm.autorizar_area(request.user, esp_destino.area_clinica)
        esp = services.crear_especialista(**s.validated_data)
        return Response(
            EspecialistaSerializer(esp, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        perm.autorizar_area(request.user, instance.especialidad.area_clinica)
        s = EspecialistaActualizarSerializer(instance, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        if "especialidad" in s.validated_data:
            perm.autorizar_area(request.user, s.validated_data["especialidad"].area_clinica)
        s.save()
        return Response(EspecialistaSerializer(instance, context=self.get_serializer_context()).data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        perm.autorizar_area(request.user, instance.especialidad.area_clinica)
        services.dar_baja_especialista(especialista=instance, usuario=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ───────────────────────── Horarios ─────────────────────────
class HorarioViewSet(
    AuditoriaContextoMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = HorarioSerializer
    pagination_class = PaginacionHorarios

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        if self.action == "lock_temporal":
            return [perm.PuedeAgendar()]
        return [perm.EsPersonalAdministrativo()]

    def get_queryset(self):
        qs = Horario.objects.select_related("especialista__persona", "especialista__especialidad").order_by(
            "fecha", "hora_inicio"
        )
        qs = perm.filtrar_horarios(qs, self.request.user)
        p = self.request.query_params
        if (v := _uuid_param(self.request, "especialista_id")):
            qs = qs.filter(especialista_id=v)
        if (v := _uuid_param(self.request, "especialidad_id")):
            qs = qs.filter(especialista__especialidad_id=v)
        if p.get("fecha_desde"):
            qs = qs.filter(fecha__gte=p["fecha_desde"])
        if p.get("fecha_hasta"):
            qs = qs.filter(fecha__lte=p["fecha_hasta"])
        if p.get("solo_libres") == "true":
            qs = qs.filter(estado_slot=C.EstadoSlot.LIBRE)
        return qs

    def destroy(self, request, *args, **kwargs):
        h = self.get_object()
        perm.autorizar_area(request.user, h.especialista.especialidad.area_clinica)
        services.eliminar_horario(id_horario=h.pk, usuario=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="generar-lote")
    def generar_lote(self, request):
        s = GenerarLoteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            esp = Especialista.objects.select_related("especialidad").get(pk=s.validated_data["id_especialista"])
        except Especialista.DoesNotExist as exc:
            raise NotFound("Especialista inexistente.") from exc
        perm.autorizar_area(request.user, esp.especialidad.area_clinica)
        creados = services.generar_horarios_lote(usuario=request.user, **s.validated_data)
        return Response(
            {"total_creados": len(creados), "horarios": HorarioSerializer(creados, many=True).data},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post", "delete"], url_path="lock-temporal")
    def lock_temporal(self, request, pk=None):
        h = self.get_object()
        if request.method == "POST":
            return Response(services.bloquear_slot_temporal(id_horario=h.pk, usuario=request.user))
        services.liberar_slot_temporal(id_horario=h.pk, usuario=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["patch"], url_path="bloquear")
    def bloquear(self, request, pk=None):
        h = self.get_object()
        perm.autorizar_area(request.user, h.especialista.especialidad.area_clinica)
        s = BloquearHorarioSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        h = services.bloquear_horario(
            id_horario=h.pk, bloquear=s.validated_data["bloquear"], usuario=request.user
        )
        return Response(HorarioSerializer(h).data)


# ───────────────────────── Citas (reservas) ─────────────────────────
class CitaViewSet(
    AuditoriaContextoMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [perm.PuedeAgendar]
    pagination_class = PaginacionCitas

    def get_serializer_class(self):
        if self.action == "list":
            return CitaListaSerializer
        return CitaDetalleSerializer

    def get_queryset(self):
        qs = Cita.objects.select_related(
            "paciente__persona",
            "especialista__persona",
            "especialista__especialidad",
            "horario",
        ).order_by("-horario__fecha", "-horario__hora_inicio")
        if self.action != "list":
            qs = qs.select_related("enlace").prefetch_related(
                Prefetch("historial", queryset=HistorialCita.objects.select_related("usuario_modifico").order_by("fecha_cambio"))
            )
        qs = perm.filtrar_citas(qs, self.request.user)
        p = self.request.query_params
        if p.get("fecha_desde"):
            qs = qs.filter(horario__fecha__gte=p["fecha_desde"])
        if p.get("fecha_hasta"):
            qs = qs.filter(horario__fecha__lte=p["fecha_hasta"])
        if (v := _uuid_param(self.request, "especialista_id")):
            qs = qs.filter(especialista_id=v)
        if (v := _uuid_param(self.request, "paciente_id")):
            qs = qs.filter(paciente_id=v)
        if (v := _uuid_param(self.request, "especialidad_id")):
            qs = qs.filter(especialista__especialidad_id=v)
        if p.get("estado"):
            if p["estado"] not in C.EstadoCita.values:
                raise ValidationError({"estado": "Estado inválido."})
            qs = qs.filter(estado_cita=p["estado"])
        if p.get("modalidad"):
            if p["modalidad"] not in C.Modalidad.values:
                raise ValidationError({"modalidad": "Modalidad inválida."})
            qs = qs.filter(modalidad=p["modalidad"])
        if p.get("alerta_roja") == "true":
            qs = qs.filter(alerta_roja_activa=True)
        return qs

    def _responder_detalle(self, id_cita, codigo=status.HTTP_200_OK):
        cita = self.get_queryset().get(pk=id_cita)
        return Response(CitaDetalleSerializer(cita).data, status=codigo)

    def create(self, request, *args, **kwargs):
        s = ReservarCitaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        datos = s.validated_data
        try:
            horario = Horario.objects.select_related("especialista__especialidad").get(pk=datos["id_horario"])
        except Horario.DoesNotExist as exc:
            raise NotFound("Horario inexistente.") from exc
        perm.autorizar_reserva(request.user, datos["id_paciente"], horario)
        cita = services.reservar_cita(usuario=request.user, **datos)
        return self._responder_detalle(cita.pk, status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="validar-precondiciones")
    def validar_precondiciones(self, request):
        s = PrecondicionesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        datos = s.validated_data
        try:
            horario = Horario.objects.select_related("especialista__especialidad").get(pk=datos["id_horario"])
        except Horario.DoesNotExist as exc:
            raise NotFound("Horario inexistente.") from exc
        perm.autorizar_reserva(request.user, datos["id_paciente"], horario)
        r = services.consultar_precondiciones(**datos)
        return Response(
            {
                "ok": r.ok,
                "alerta_roja": r.alerta_roja,
                "verificaciones": [
                    {"codigo": v.codigo, "ok": v.ok, "mensaje": v.mensaje} for v in r.verificaciones
                ],
            }
        )

    @action(detail=True, methods=["post"], url_path="transicionar-estado")
    def transicionar_estado(self, request, pk=None):
        cita = self.get_object()
        s = TransicionarEstadoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        perm.autorizar_transicion(request.user, cita, s.validated_data["estado_nuevo"])
        services.transicionar_estado(
            id_cita=cita.pk,
            nuevo_estado=s.validated_data["estado_nuevo"],
            usuario=request.user,
            motivo=s.validated_data["motivo_cambio"],
        )
        return self._responder_detalle(cita.pk)

    @action(detail=True, methods=["post"], url_path="reprogramar")
    def reprogramar(self, request, pk=None):
        cita = self.get_object()
        perm.autorizar_reprogramacion(request.user, cita)
        s = ReprogramarSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        nueva = services.reprogramar_cita(
            id_cita=cita.pk,
            id_nuevo_horario=s.validated_data["id_nuevo_horario"],
            usuario=request.user,
            motivo_cambio=s.validated_data["motivo_cambio"],
        )
        return self._responder_detalle(nueva.pk, status.HTTP_201_CREATED)
