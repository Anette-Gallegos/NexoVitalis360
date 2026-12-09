from rest_framework import serializers

from . import services
from .models import Usuario
from .rbac import permisos_iniciales


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True)


class UsuarioSesionSerializer(serializers.ModelSerializer):
    rol = serializers.CharField(source="rol.nombre_rol", read_only=True)
    nivel_acceso = serializers.IntegerField(source="rol.nivel_acceso", read_only=True)
    nombre_completo = serializers.SerializerMethodField()
    permisos = serializers.SerializerMethodField()
    matriz_configurada = serializers.BooleanField(source="rol.matriz_configurada", read_only=True)

    class Meta:
        model = Usuario
        fields = ("id_usuario", "username", "email", "nombre_completo", "rol", "nivel_acceso", "permisos", "matriz_configurada")
        read_only_fields = fields

    def get_nombre_completo(self, obj) -> str:
        if obj.persona_id:
            return f"{obj.persona.nombres} {obj.persona.apellidos}".strip()
        return obj.username

    def get_permisos(self, obj) -> list[str]:
        asignados = set(services.permisos_de_rol(obj.rol_id))
        if not obj.rol.matriz_configurada:
            asignados.update(permisos_iniciales(obj.rol.nombre_rol))
        return sorted(asignados)