from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.crypto import get_random_string
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.filters import SearchFilter
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.mixins import AuditViewMixin
from apps.core.models import Persona, Permiso, Rol, RolPermiso, Usuario
from apps.core.rbac import GERENCIA, permisos_iniciales
from apps.core.services import permisos_de_rol

def rol_de(usuario):
    return usuario.rol.nombre_rol


class AccesoGobernanza(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and request.user.activo
            and rol_de(request.user) in view.roles
            and (
                not request.user.rol.matriz_configurada
                or view.codigo_permiso in permisos_de_rol(request.user.rol_id)
            )
        )


class VistaGobernanza(AuditViewMixin):
    permission_classes = [AccesoGobernanza]
    roles = (GERENCIA,)
    codigo_permiso = "PKG-06.seguridad"


class UsuarioSerializer(serializers.ModelSerializer):
    id_rol = serializers.PrimaryKeyRelatedField(source="rol", queryset=Rol.objects.all())
    id_persona = serializers.PrimaryKeyRelatedField(
        source="persona", queryset=Persona.objects.all(), required=False, allow_null=True
    )
    nombre = serializers.StringRelatedField(source="persona", read_only=True)
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False, max_length=128)
    activo = serializers.BooleanField(read_only=True)

    def validate_email(self, valor):
        correo = valor.lower()
        existentes = Usuario.all_objects.filter(email__iexact=correo)
        if self.instance is not None:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise serializers.ValidationError("El correo ya está asociado a una cuenta.")
        return correo

    class Meta:
        model = Usuario
        fields = ("id_usuario", "username", "email", "id_rol", "id_persona", "nombre", "activo", "password")

    def validate(self, attrs):
        password = attrs.get("password")
        if self.instance is None and password is None:
            raise serializers.ValidationError({"password": "La contraseña es obligatoria."})
        if self.instance and self.instance.pk == self.context["request"].user.pk:
            if "rol" in attrs and attrs["rol"].pk != self.instance.rol_id:
                raise serializers.ValidationError({"id_rol": "La cuenta actual requiere conservar su rol."})
        if password is not None:
            try:
                validate_password(password, Usuario(
                    username=attrs.get("username", getattr(self.instance, "username", "")),
                    email=attrs.get("email", getattr(self.instance, "email", "")),
                ))
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        return Usuario.objects.create_user(**validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        if password is not None:
            instance.set_password(password)
            instance.jwt_version = get_random_string(32)
        return super().update(instance, validated_data)


class Usuarios(VistaGobernanza, generics.ListCreateAPIView):
    serializer_class = UsuarioSerializer
    filter_backends = [SearchFilter]
    search_fields = ("username", "email", "persona__nro_documento", "persona__nombres", "persona__apellidos")

    def get_queryset(self):
        filtros = FiltrosUsuarios(data=self.request.query_params)
        filtros.is_valid(raise_exception=True)
        return Usuario.objects.select_related("persona", "rol").filter(**filtros.validated_data).order_by("username")


class FiltrosUsuarios(serializers.Serializer):
    id_rol = serializers.UUIDField(source="rol_id", required=False)
    activo = serializers.BooleanField(required=False)


class UsuarioDetalle(VistaGobernanza, generics.GenericAPIView):
    serializer_class = UsuarioSerializer

    @transaction.atomic
    def patch(self, request, pk):
        usuario = get_object_or_404(Usuario.objects.select_for_update(), pk=pk)
        serializer = self.get_serializer(usuario, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class UsuarioEstado(VistaGobernanza, APIView):
    @transaction.atomic
    def post(self, request, pk):
        usuario = get_object_or_404(Usuario.objects.select_for_update(), pk=pk)
        if usuario.pk == request.user.pk:
            raise PermissionDenied("La cuenta actual requiere permanecer activa.")
        cambio = EstadoUsuario(data=request.data)
        cambio.is_valid(raise_exception=True)
        activo = cambio.validated_data.get("activo", not usuario.activo)
        if usuario.activo != activo:
            usuario.activo = activo
            if not activo:
                usuario.jwt_version = get_random_string(32)
            usuario.save(update_fields=["activo", "jwt_version"])
        return Response(UsuarioSerializer(usuario).data)


class EstadoUsuario(serializers.Serializer):
    activo = serializers.BooleanField(required=False)


class Roles(VistaGobernanza, APIView):
    def get(self, request):
        return Response(list(Rol.objects.order_by("-nivel_acceso", "nombre_rol").values(
            "id_rol", "nombre_rol", "nivel_acceso", "descripcion"
        )))


class MatrizEntrada(serializers.Serializer):
    permisos = serializers.ListField(child=serializers.UUIDField())


class Matriz(VistaGobernanza, APIView):
    def get(self, request, pk):
        rol = get_object_or_404(Rol.objects.all(), pk=pk)
        asignados = set(rol.rol_permisos.filter(eliminacion_logica=False).values_list("permiso_id", flat=True))
        catalogo = Permiso.objects.order_by("modulo", "codigo_permiso").values(
            "id_permiso", "codigo_permiso", "modulo", "descripcion"
        )
        iniciales = set() if rol.matriz_configurada else permisos_iniciales(rol.nombre_rol)
        return Response([
            dict(fila, asignado=fila["id_permiso"] in asignados or fila["codigo_permiso"] in iniciales)
            for fila in catalogo
        ])

    @transaction.atomic
    def put(self, request, pk):
        rol = get_object_or_404(Rol.objects.select_for_update(), pk=pk)
        entrada = MatrizEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        ids = set(entrada.validated_data["permisos"])
        if set(Permiso.objects.filter(pk__in=ids).values_list("pk", flat=True)) != ids:
            raise serializers.ValidationError({"permisos": "La selección contiene permisos inexistentes."})
        if rol.nombre_rol == GERENCIA and not Permiso.objects.filter(
            pk__in=ids, codigo_permiso="PKG-06.seguridad"
        ).exists():
            raise serializers.ValidationError({"permisos": "Gerencia requiere acceso a la matriz de permisos."})
        if not rol.matriz_configurada:
            rol.matriz_configurada = True
            rol.save(update_fields=["matriz_configurada"])
        anteriores = {fila.permiso_id: fila for fila in RolPermiso.objects.filter(rol=rol)}
        for permiso_id in anteriores.keys() - ids:
            anteriores[permiso_id].delete()
        for permiso_id in ids - anteriores.keys():
            RolPermiso.objects.create(rol=rol, permiso_id=permiso_id)
        return self.get(request, pk)
