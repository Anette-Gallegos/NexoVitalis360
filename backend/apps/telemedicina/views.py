from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.citas.models import Cita
from apps.core.mixins import AuditViewMixin

from . import constants as K
from . import permissions as perms
from . import services
from .exceptions import AccesoDenegado, CitaNoEncontrada
from .serializers import (
    MetricasQuerySerializer,
    RegenerarEnlaceSerializer,
    ResponderEncuestaSerializer,
)
from .throttles import AccesoPublicoThrottle, ResponderEncuestaThrottle, ValidarEncuestaThrottle


def _cargar_cita_autorizada(request, cita_id, accion) -> Cita:
    cita = services.Cita.objects.select_related(*services._RELACIONES_CITA).filter(pk=cita_id).first()
    if cita is None or not perms.autorizar(request.user, cita, K.ACCION_VER):
        raise CitaNoEncontrada()
    if not perms.autorizar(request.user, cita, accion):
        raise AccesoDenegado()
    return cita


class _CitaAPIView(AuditViewMixin, APIView):
    permission_classes = [IsAuthenticated]


# ───────────────────────── EDU-0019 ─────────────────────────
class AprovisionarSalaView(_CitaAPIView):
    def post(self, request, cita_id):
        cita = _cargar_cita_autorizada(request, cita_id, K.ACCION_GESTIONAR)
        enlace = services.aprovisionar_sala(cita, reiniciar_intentos=True)
        codigo = {
            K.APROV_LISTO: status.HTTP_200_OK,
            K.APROV_PENDIENTE: status.HTTP_202_ACCEPTED,  # reintento exponencial encolado
        }.get(enlace.estado_aprovisionamiento if enlace else None, status.HTTP_502_BAD_GATEWAY)
        return Response(services.detalle_sala(cita, request.user, enlace), status=codigo)


class DetalleSalaView(_CitaAPIView):
    def get(self, request, cita_id):
        cita = _cargar_cita_autorizada(request, cita_id, K.ACCION_VER)
        return Response(services.detalle_sala(cita, request.user))


class IniciarSesionView(_CitaAPIView):
    def post(self, request, cita_id):
        cita = _cargar_cita_autorizada(request, cita_id, K.ACCION_SESION)
        return Response(services.iniciar_sesion(cita, request.user))


class FinalizarSesionView(_CitaAPIView):
    def post(self, request, cita_id):
        cita = _cargar_cita_autorizada(request, cita_id, K.ACCION_SESION)
        return Response(services.finalizar_sesion(cita, request.user))


class RegenerarEnlaceView(_CitaAPIView):
    """ILA-0053 (contingencia): Especialista de la cita o administradores."""

    def post(self, request, cita_id):
        cita = _cargar_cita_autorizada(request, cita_id, K.ACCION_CONTINGENCIA)
        ser = RegenerarEnlaceSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        enlace = services.regenerar_enlace(cita, request.user, ser.validated_data["motivo"])
        return Response(services.detalle_sala(cita, request.user, enlace))


class AccesoPublicoView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AccesoPublicoThrottle]

    def get(self, request, token):
        return Response(services.resolver_acceso_publico(token))


# ───────────────────────── EDU-0036 ─────────────────────────
class ValidarTokenEncuestaView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ValidarEncuestaThrottle]

    def get(self, request, token):
        return Response(services.validar_token_encuesta(token))


class ResponderEncuestaView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ResponderEncuestaThrottle]

    def post(self, request, token):
        ser = ResponderEncuestaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.responder_encuesta(token, **ser.validated_data)
        return Response(
            {"codigo": "ENCUESTA_REGISTRADA", "detalle": "Gracias por ayudarnos a mejorar."},
            status=status.HTTP_201_CREATED,
        )


class MetricasEncuestasView(AuditViewMixin, APIView):
    permission_classes = [IsAuthenticated, perms.EsAdministradorClinico]

    def get(self, request):
        ser = MetricasQuerySerializer(data=request.query_params)
        ser.is_valid(raise_exception=True)
        return Response(services.metricas_calidad(request.user, **ser.validated_data))
