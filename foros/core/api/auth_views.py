"""Vistas de autenticación, salud, sesión y documentación API."""

from __future__ import annotations

from drf_spectacular.views import SpectacularAPIView
from drf_spectacular.views import SpectacularSwaggerView
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from foros.core.funciones import funcion_activa
from foros.core.funciones import funciones_activas
from foros.core.funciones import mensaje_funcion_desactivada
from foros.core.funciones_catalogo import Funcion
from foros.core.permisos import RequiereFuncionAPI


class SaludAPIView(APIView):
    """Endpoint público para comprobar conectividad con el servidor forOS."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        return Response(
            {
                "status": "ok",
                "app": "foros",
                "api_activa": funcion_activa(Funcion.API_REST.value),
            },
        )


class SesionAPIView(APIView):
    """Contexto de sesión móvil: usuario, estudio, permisos y módulos activos."""

    permission_classes = [IsAuthenticated, RequiereFuncionAPI]

    def get(self, request, *args, **kwargs):
        user = request.user
        estudio = user.estudio
        return Response(
            {
                "usuario": {
                    "username": user.username,
                    "name": user.name,
                    "email": user.email,
                    "es_cliente": bool(user.es_cliente),
                    "es_administrador_estudio": bool(user.es_administrador_estudio()),
                    "es_superusuario": bool(user.is_superuser),
                },
                "estudio": {
                    "id": estudio.pk,
                    "nombre": estudio.nombre,
                    "slug": estudio.slug,
                },
                "permisos": sorted(user.permisos_efectivos()),
                "funciones_activas": sorted(funciones_activas(estudio)),
            },
        )


class ObtainAuthTokenProtegido(ObtainAuthToken):
    """Emite tokens DRF solo cuando el módulo ``api_rest`` está activo."""

    def post(self, request, *args, **kwargs):
        if not funcion_activa(Funcion.API_REST.value):
            raise PermissionDenied(mensaje_funcion_desactivada(Funcion.API_REST.value))
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        if not funcion_activa(Funcion.API_REST.value, estudio=user.estudio_id):
            raise PermissionDenied(mensaje_funcion_desactivada(Funcion.API_REST.value))
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key})


class SpectacularAPIViewProtegida(SpectacularAPIView):
    """Esquema OpenAPI sujeto al estado de ``api_rest``."""

    permission_classes = [*SpectacularAPIView.permission_classes, RequiereFuncionAPI]


class SpectacularSwaggerViewProtegida(SpectacularSwaggerView):
    """UI Swagger sujeta al estado de ``api_rest``."""

    permission_classes = [
        *SpectacularSwaggerView.permission_classes,
        RequiereFuncionAPI,
    ]


salud_api_view = SaludAPIView.as_view()
sesion_api_view = SesionAPIView.as_view()
obtain_auth_token_protegido = ObtainAuthTokenProtegido.as_view()
