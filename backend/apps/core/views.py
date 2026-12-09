from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from . import audit, services
from .mixins import AuditViewMixin
from .models import Usuario
from .serializers import LoginSerializer, UsuarioSesionSerializer


class LoginView(AuditViewMixin, APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            usuario = services.autenticar(**serializer.validated_data)
        except services.CuentaBloqueada as exc:
            return Response(
                {
                    "detail": "Cuenta bloqueada temporalmente por intentos fallidos.",
                    "code": "cuenta_bloqueada",
                    "retry_after": exc.retry_after,
                },
                status=423,
            )
        except services.CuentaSuspendida:
            return Response(
                {"detail": "Cuenta suspendida. Contacte al administrador.", "code": "cuenta_suspendida"},
                status=status.HTTP_403_FORBIDDEN,
            )
        except services.CredencialesInvalidas:
            return Response(
                {"detail": "Usuario o contraseña incorrectos.", "code": "credenciales_invalidas"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        audit.asignar_usuario(usuario)
        return Response(
            {**services.emitir_tokens(usuario), "usuario": UsuarioSesionSerializer(usuario).data}
        )


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        crudo = request.data.get("refresh")
        if not crudo:
            return Response({"detail": "Falta el refresh token."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            refresh = RefreshToken(crudo)
        except TokenError:
            return Response({"detail": "Refresh token inválido o expirado."}, status=status.HTTP_401_UNAUTHORIZED)

        if services.token_revocado(refresh["jti"]):
            return Response({"detail": "Refresh token revocado."}, status=status.HTTP_401_UNAUTHORIZED)

        usuario = (
            Usuario.objects.select_related("rol")
            .filter(pk=refresh["user_id"], activo=True)
            .first()
        )
        if usuario is None or refresh.get("version", "") != usuario.jwt_version:
            return Response({"detail": "Usuario inactivo."}, status=status.HTTP_401_UNAUTHORIZED)

        return Response({"access": services.renovar_access(refresh, usuario)})


class LogoutView(AuditViewMixin, APIView):
    def post(self, request):
        services.revocar_token(request.auth)
        crudo = request.data.get("refresh")
        if crudo:
            try:
                services.revocar_token(RefreshToken(crudo))
            except TokenError:
                pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(AuditViewMixin, APIView):
    def get(self, request):
        return Response(UsuarioSesionSerializer(request.user).data)