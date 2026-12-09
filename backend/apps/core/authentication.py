from django.core.cache import cache
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken

from .rbac import MODULOS_API

PREFIJO_BLACKLIST = "jwt:bl:"


class RedisJWTAuthentication(JWTAuthentication):
    """JWT stateless con lista negra de jti en Redis."""

    def get_validated_token(self, raw_token):
        token = super().get_validated_token(raw_token)
        if cache.get(f"{PREFIJO_BLACKLIST}{token['jti']}"):
            raise InvalidToken("El token fue revocado.")
        return token

    def get_user(self, validated_token):
        usuario = super().get_user(validated_token)
        if validated_token.get("version", "") != usuario.jwt_version:
            raise InvalidToken("La sesión fue revocada.")
        return usuario

    def authenticate(self, request):
        resultado = super().authenticate(request)
        if resultado is None:
            return None
        usuario, _ = resultado
        modulo = MODULOS_API.get(request.path_info.removeprefix("/api/v1/").split("/")[0])
        if modulo and usuario.rol.matriz_configurada:
            from .services import permisos_de_rol

            if f"{modulo}.acceso" not in permisos_de_rol(usuario.rol_id):
                raise PermissionDenied("El rol carece de acceso a este módulo.")
        return resultado
