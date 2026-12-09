import re

from rest_framework import serializers

from . import constants as K

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class RegenerarEnlaceSerializer(serializers.Serializer):
    motivo = serializers.CharField(min_length=10, max_length=500, trim_whitespace=True)


class ResponderEncuestaSerializer(serializers.Serializer):
    puntuacion_atencion = serializers.IntegerField(min_value=1, max_value=5)
    puntuacion_plataforma = serializers.IntegerField(min_value=1, max_value=5)
    comentario = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=K.MAX_COMENTARIO, trim_whitespace=True
    )

    def validate_comentario(self, valor):
        return _CONTROL.sub("", valor or "").strip()


class MetricasQuerySerializer(serializers.Serializer):
    especialidad = serializers.UUIDField(required=False)
    especialista = serializers.UUIDField(required=False)
    desde = serializers.DateField(required=False)
    hasta = serializers.DateField(required=False)
    solo_alertas = serializers.BooleanField(required=False, default=False)
    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=25, default=25)

    def validate(self, attrs):
        if attrs.get("desde") and attrs.get("hasta") and attrs["desde"] > attrs["hasta"]:
            raise serializers.ValidationError({"desde": "No puede ser posterior a 'hasta'."})
        return attrs
