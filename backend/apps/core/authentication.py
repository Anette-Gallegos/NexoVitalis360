from django.core.cache import cache
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken

PREFIJO_BLACKLIST = "jwt:bl:"


class RedisJWTAuthentication(JWTAuthentication):
    """JWT stateless con lista negra de jti en Redis."""

    def get_validated_token(self, raw_token):
        token = super().get_validated_token(raw_token)
        if cache.get(f"{PREFIJO_BLACKLIST}{token['jti']}"):
            raise InvalidToken("El token fue revocado.")
        return token