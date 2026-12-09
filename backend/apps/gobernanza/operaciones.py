from datetime import timezone as zona_horaria

from django.db import transaction
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.citas import constants as C
from apps.citas.models import NotificacionCita
from apps.citas.services import _encolar_notificaciones
from apps.core.models import AuditoriaLog
from apps.telemedicina.services import encuesta_pendiente_de_envio

from apps.core.rbac import ALCANCES_GOBERNANZA, AREAS, RECEPCION

from .seguridad import VistaGobernanza, rol_de


class AuditoriaEntrada(serializers.Serializer):
    fecha_desde = serializers.DateField(source="fecha_utc__gte", required=False)
    fecha_hasta = serializers.DateField(source="fecha_utc__lte", required=False)
    entidad_auditada = serializers.CharField(max_length=100, required=False)
    operacion = serializers.ChoiceField(choices=AuditoriaLog.Operacion.choices, required=False)
    usuario_responsable = serializers.UUIDField(required=False)
    id_registro_afectado = serializers.UUIDField(required=False)


class AuditoriaResumen(serializers.ModelSerializer):
    usuario = serializers.StringRelatedField(source="usuario_responsable")

    class Meta:
        model = AuditoriaLog
        exclude = ("payload_before", "payload_after")


class AuditoriaDetalleSerializer(AuditoriaResumen):
    class Meta(AuditoriaResumen.Meta):
        exclude = ()

    def to_representation(self, instance):
        from apps.core.audit import CAMPOS_SENSIBLES, MASCARA

        datos = super().to_representation(instance)
        for campo in ("payload_before", "payload_after"):
            if isinstance(datos[campo], dict):
                datos[campo] = {
                    clave: (valor if clave not in CAMPOS_SENSIBLES or valor in ("***", "***[MODIFICADO]") else MASCARA)
                    for clave, valor in datos[campo].items()
                }
        return datos


class Auditoria(VistaGobernanza, generics.ListAPIView):
    codigo_permiso = "PKG-06.auditoria"
    roles = ALCANCES_GOBERNANZA[codigo_permiso]
    serializer_class = AuditoriaResumen

    def get_queryset(self):
        filtros = AuditoriaEntrada(data=self.request.query_params)
        filtros.is_valid(raise_exception=True)
        return limitar_auditoria(self.request.user).alias(
            fecha_utc=TruncDate("timestamp_utc", tzinfo=zona_horaria.utc)
        ).filter(**filtros.validated_data).order_by(
            "-timestamp_utc", "-pk"
        )


def limitar_auditoria(usuario):
    queryset = AuditoriaLog.objects.select_related("usuario_responsable")
    if rol_de(usuario) == RECEPCION:
        queryset = queryset.filter(entidad_auditada__in=(
            "TB_PACIENTES", "TB_APODERADOS", "TB_CITAS", "TB_NOTIFICACIONES_CITAS",
            "TB_COMPROBANTES_PAGO", "TB_PAGOS_VOUCHER",
        ))
    return queryset


class AuditoriaDetalle(VistaGobernanza, generics.RetrieveAPIView):
    roles = Auditoria.roles
    codigo_permiso = Auditoria.codigo_permiso
    serializer_class = AuditoriaDetalleSerializer

    def get_queryset(self):
        return limitar_auditoria(self.request.user)


class NotificacionEntrada(serializers.Serializer):
    estado_envio = serializers.ChoiceField(choices=C.EstadoEnvio.choices, required=False)
    tipo_evento = serializers.ChoiceField(choices=C.TipoEvento.choices, required=False)
    canal = serializers.ChoiceField(choices=C.Canal.choices, required=False)
    cita_id = serializers.UUIDField(required=False)


class NotificacionSerializer(serializers.ModelSerializer):
    codigo_cita = serializers.CharField(source="cita.codigo_cita")

    class Meta:
        model = NotificacionCita
        exclude = ("eliminacion_logica",)


def limitar_notificaciones(usuario):
    queryset = NotificacionCita.objects.select_related("cita")
    area = AREAS.get(rol_de(usuario))
    if area:
        queryset = queryset.filter(cita__especialista__especialidad__area_clinica=area)
    return queryset


class Notificaciones(VistaGobernanza, generics.ListAPIView):
    codigo_permiso = "PKG-06.notificaciones"
    roles = ALCANCES_GOBERNANZA[codigo_permiso]
    serializer_class = NotificacionSerializer

    def get_queryset(self):
        filtros = NotificacionEntrada(data=self.request.query_params)
        filtros.is_valid(raise_exception=True)
        return limitar_notificaciones(self.request.user).filter(**filtros.validated_data).order_by(
            "-fecha_programada", "-pk"
        )


class ReintentarNotificacion(VistaGobernanza, generics.GenericAPIView):
    roles = Notificaciones.roles
    codigo_permiso = Notificaciones.codigo_permiso
    serializer_class = NotificacionSerializer

    @transaction.atomic
    def post(self, request, pk):
        fila = get_object_or_404(limitar_notificaciones(request.user).select_for_update(of=("self",)), pk=pk)
        if fila.estado_envio != C.EstadoEnvio.FALLIDO:
            raise ValidationError("El reenvío solo está disponible para envíos fallidos.")
        if fila.tipo_evento == C.TipoEvento.RECORDATORIO_24H and fila.cita.estado_cita != C.EstadoCita.CONFIRMADA:
            raise ValidationError("El recordatorio requiere una cita confirmada.")
        if fila.tipo_evento == C.TipoEvento.ENCUESTA and encuesta_pendiente_de_envio(fila.cita) is None:
            raise ValidationError("El reenvío requiere una encuesta pendiente y vigente.")
        fila.estado_envio = C.EstadoEnvio.PENDIENTE
        fila.intentos = 0
        fila.fecha_envio = None
        fila.id_envio_proveedor = ""
        fila.ultima_consulta_entrega = None
        fila.fecha_programada = timezone.now()
        fila.save(update_fields=[
            "estado_envio", "intentos", "fecha_programada", "fecha_envio",
            "id_envio_proveedor", "ultima_consulta_entrega",
        ])
        transaction.on_commit(lambda: _encolar_notificaciones([str(fila.pk)]))
        return Response(self.get_serializer(fila).data, status=202)
