from __future__ import annotations

from django.db.models import Q
from rest_framework.permissions import IsAdminUser
from rest_framework.viewsets import ModelViewSet

from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.core.permisos import causas_visibles

from .serializers import CausaContactoSerializer
from .serializers import CausaSerializer
from .serializers import CuentaExternaSerializer
from .serializers import RolContactoSerializer
from .serializers import SistemaExternoSerializer


class CausaViewSet(ModelViewSet):
    serializer_class = CausaSerializer
    queryset = Causa.objects.select_related(
        "sistema",
        "juzgado",
        "secretaria",
        "organismo",
    )

    def get_queryset(self):
        causas = causas_visibles(self.request.user).select_related(
            "sistema",
            "juzgado",
            "secretaria",
            "organismo",
        )
        busqueda = self.request.query_params.get("q", "").strip()
        estado = self.request.query_params.get("estado", "").strip()
        if busqueda:
            causas = causas.filter(
                Q(numero__icontains=busqueda) | Q(caratula__icontains=busqueda),
            )
        if estado:
            causas = causas.filter(estado=estado)
        if self.request.query_params.get("mias") == "1":
            causas = causas.filter(usuarios__usuario=self.request.user)
        return causas.distinct()

    def perform_create(self, serializer) -> None:
        serializer.save(
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        serializer.save(actualizado_por=self.request.user)


class CausaContactoViewSet(ModelViewSet):
    serializer_class = CausaContactoSerializer
    queryset = CausaContacto.objects.select_related("causa", "contacto", "rol")

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(causa__in=causas_visibles(self.request.user))
        )


class RolContactoViewSet(ModelViewSet):
    serializer_class = RolContactoSerializer
    queryset = RolContacto.objects.all()


class SistemaExternoViewSet(ModelViewSet):
    serializer_class = SistemaExternoSerializer
    queryset = SistemaExterno.objects.all()
    permission_classes = [IsAdminUser]


class CuentaExternaViewSet(ModelViewSet):
    serializer_class = CuentaExternaSerializer
    queryset = CuentaExterna.objects.select_related("usuario", "sistema")
    permission_classes = [IsAdminUser]
