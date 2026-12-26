from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter
from drf_spectacular.utils import extend_schema
from drf_spectacular.utils import extend_schema_view
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from foros.contactos.constants import TipoContacto
from foros.core.permisos import PermisoModuloEstudio
from foros.core.permisos import contactos_visibles

from .serializers import ContactoSerializer


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Busca por nombre."),
            OpenApiParameter("tipo", str, description="Filtra por tipo de contacto."),
        ],
    ),
)
class ContactoViewSet(ModelViewSet):
    serializer_class = ContactoSerializer
    permission_classes = [IsAuthenticated, PermisoModuloEstudio]
    modulo_permiso = "contactos"

    def get_queryset(self):
        contactos = contactos_visibles(self.request.user)
        busqueda = self.request.query_params.get("q", "").strip()
        tipo = self.request.query_params.get("tipo", "")
        if busqueda:
            contactos = contactos.filter(nombre__icontains=busqueda)
        if tipo in TipoContacto.values:
            contactos = contactos.filter(tipo=tipo)
        return contactos

    def perform_create(self, serializer) -> None:
        serializer.save(
            estudio=self.request.user.estudio,
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        serializer.save(actualizado_por=self.request.user)
