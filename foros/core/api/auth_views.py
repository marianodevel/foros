"""Vistas de autenticación y documentación API protegidas por ``api_rest``."""

from __future__ import annotations

from drf_spectacular.views import SpectacularAPIView
from drf_spectacular.views import SpectacularSwaggerView
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from foros.core.funciones import funcion_activa
from foros.core.funciones import mensaje_funcion_desactivada
from foros.core.funciones_catalogo import Funcion
from foros.core.permisos import RequiereFuncionAPI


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


obtain_auth_token_protegido = ObtainAuthTokenProtegido.as_view()
