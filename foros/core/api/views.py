from __future__ import annotations

from django.db import transaction
from django.db.models import F
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter
from drf_spectacular.utils import extend_schema
from drf_spectacular.utils import extend_schema_view
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS
from rest_framework.permissions import BasePermission
from rest_framework.permissions import IsAdminUser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from foros.contactos.constants import TipoContacto
from foros.core.constants import ColorTablero
from foros.core.espejo import CODIGO_SIPED
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CeldaTablero
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.core.permisos import NoEsCliente
from foros.core.permisos import PermisoModuloEstudio
from foros.core.permisos import causas_visibles
from foros.core.permisos import puede_administrar_roles
from foros.core.permisos import puede_autorizar_clientes
from foros.core.services_tablero import crear_evento_para_celda
from foros.core.services_tablero import eliminar_celda_y_evento
from foros.core.services_tablero import sincronizar_evento_desde_celda
from foros.siped.models import Expediente
from foros.siped.models import Movimiento
from foros.users.permisos_catalogo import PermisoEstudio

from .serializers import CausaClienteSerializer
from .serializers import CausaContactoSerializer
from .serializers import CausaSerializer
from .serializers import CeldaTableroSerializer
from .serializers import CuentaExternaSerializer
from .serializers import MovimientoSIPEDSerializer
from .serializers import RolContactoSerializer
from .serializers import SistemaExternoSerializer


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Busca por número o carátula."),
            OpenApiParameter("estado", str, description="Filtra por estado exacto."),
            OpenApiParameter("mias", str, description="Si es '1', solo mis causas."),
        ],
    ),
)
class CausaViewSet(ModelViewSet):
    serializer_class = CausaSerializer
    permission_classes = [IsAuthenticated, PermisoModuloEstudio]
    modulo_permiso = "causas"
    queryset = Causa.objects.select_related(
        "sistema",
        "juzgado",
        "secretaria",
        "organismo",
    )

    def get_serializer_class(self):
        if self.request.user.is_authenticated and self.request.user.es_cliente:
            return CausaClienteSerializer
        return CausaSerializer

    def _validar_contactos_del_estudio(self, attrs: dict) -> None:
        estudio_id = self.request.user.estudio_id
        for campo in ("juzgado", "organismo"):
            contacto = attrs.get(campo)
            if contacto is not None and contacto.estudio_id != estudio_id:
                raise ValidationError(
                    {campo: "El contacto no pertenece a tu estudio."},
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
        self._validar_contactos_del_estudio(serializer.validated_data)
        serializer.save(
            estudio=self.request.user.estudio,
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        self._validar_contactos_del_estudio(serializer.validated_data)
        serializer.save(actualizado_por=self.request.user)

    @extend_schema(responses=MovimientoSIPEDSerializer(many=True))
    @action(detail=True, methods=["get"])
    def movimientos(self, request, pk=None):
        """Lista los movimientos de SIPED asociados a la causa."""
        causa = self.get_object()
        if (
            not causa.sistema
            or causa.sistema.codigo != CODIGO_SIPED
            or not causa.referencia_externa.isdigit()
        ):
            return Response([])
        expediente = Expediente.objects.filter(
            pk=int(causa.referencia_externa),
        ).first()
        if expediente is None:
            return Response([])
        qs = Movimiento.objects.filter(expediente=expediente).ordenados_por_evento()
        pagina = self.paginate_queryset(qs)
        if pagina is not None:
            return self.get_paginated_response(
                MovimientoSIPEDSerializer(pagina, many=True).data,
            )
        return Response(MovimientoSIPEDSerializer(qs, many=True).data)


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("causa", int, description="Filtra por ID de causa."),
            OpenApiParameter("color", str, description="Filtra por color del tablero."),
        ],
    ),
)
class CeldaTableroViewSet(ModelViewSet):
    serializer_class = CeldaTableroSerializer
    permission_classes = [IsAuthenticated, PermisoModuloEstudio]
    modulo_permiso = "tablero"

    def _validar_causa_del_estudio(self, attrs: dict) -> None:
        causa = attrs.get("causa")
        if causa is not None and causa.estudio_id != self.request.user.estudio_id:
            raise ValidationError({"causa": "La causa no pertenece a tu estudio."})

    def get_queryset(self):
        celdas = CeldaTablero.objects.filter(
            causa__in=causas_visibles(self.request.user),
        ).select_related("causa", "evento_origen")
        causa_id = self.request.query_params.get("causa", "").strip()
        if causa_id.isdigit():
            celdas = celdas.filter(causa_id=int(causa_id))
        color = self.request.query_params.get("color", "").strip()
        if color in ColorTablero.values:
            celdas = celdas.filter(color=color)
        return celdas.order_by("orden", F("fecha").asc(nulls_last=True), "creado")

    def perform_create(self, serializer) -> None:
        self._validar_causa_del_estudio(serializer.validated_data)
        with transaction.atomic():
            celda = serializer.save(
                creado_por=self.request.user,
                actualizado_por=self.request.user,
            )
            celda.evento_origen = crear_evento_para_celda(celda, self.request.user)
            celda.save(update_fields=["evento_origen"])

    def perform_update(self, serializer) -> None:
        self._validar_causa_del_estudio(serializer.validated_data)
        with transaction.atomic():
            celda = serializer.save(actualizado_por=self.request.user)
            sincronizar_evento_desde_celda(celda, self.request.user)

    def perform_destroy(self, instance: CeldaTablero) -> None:
        eliminar_celda_y_evento(instance)


class CausaContactoViewSet(ModelViewSet):
    serializer_class = CausaContactoSerializer
    permission_classes = [IsAuthenticated, NoEsCliente, PermisoModuloEstudio]
    modulo_permiso = "causas"
    permisos_por_metodo = {
        "GET": PermisoEstudio.CAUSAS_VER.value,
        "HEAD": PermisoEstudio.CAUSAS_VER.value,
        "OPTIONS": PermisoEstudio.CAUSAS_VER.value,
        "POST": PermisoEstudio.CAUSAS_EDITAR.value,
        "PUT": PermisoEstudio.CAUSAS_EDITAR.value,
        "PATCH": PermisoEstudio.CAUSAS_EDITAR.value,
        "DELETE": PermisoEstudio.CAUSAS_EDITAR.value,
    }
    queryset = CausaContacto.objects.select_related("causa", "contacto", "rol")

    def _validar_relaciones_del_estudio(self, attrs: dict) -> None:
        estudio_id = self.request.user.estudio_id
        causa = attrs.get("causa")
        if causa is not None and causa.estudio_id != estudio_id:
            raise ValidationError({"causa": "La causa no pertenece a tu estudio."})
        contacto = attrs.get("contacto")
        if contacto is not None and contacto.estudio_id != estudio_id:
            raise ValidationError(
                {"contacto": "El contacto no pertenece a tu estudio."},
            )

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(causa__in=causas_visibles(self.request.user))
        )

    def perform_create(self, serializer) -> None:
        self._validar_relaciones_del_estudio(serializer.validated_data)
        serializer.save()

    def perform_update(self, serializer) -> None:
        self._validar_relaciones_del_estudio(serializer.validated_data)
        serializer.save()

    @action(detail=True, methods=["post"])
    def autorizar(self, request, pk=None):
        """Autoriza o revoca el acceso de un cliente a la causa del vínculo."""
        if not puede_autorizar_clientes(request.user):
            raise PermissionDenied
        vinculo = self.get_object()
        if vinculo.contacto.tipo != TipoContacto.CLIENTE:
            raise ValidationError(
                {
                    "contacto": (
                        "Solo se puede autorizar acceso a contactos de tipo cliente."
                    ),
                },
            )
        autorizado = bool(request.data.get("autorizado", True))
        vinculo.autorizado_portal = autorizado
        vinculo.autorizado_por = request.user if autorizado else None
        vinculo.autorizado_en = timezone.now() if autorizado else None
        vinculo.save(
            update_fields=["autorizado_portal", "autorizado_por", "autorizado_en"],
        )
        return Response(self.get_serializer(vinculo).data)


class PuedeEditarRolContacto(BasePermission):
    """Permite lectura a miembros del estudio y escritura a administradores."""

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return puede_administrar_roles(request.user)


class RolContactoViewSet(ModelViewSet):
    serializer_class = RolContactoSerializer
    queryset = RolContacto.objects.all()
    permission_classes = [IsAuthenticated, NoEsCliente, PuedeEditarRolContacto]


class SistemaExternoViewSet(ModelViewSet):
    serializer_class = SistemaExternoSerializer
    queryset = SistemaExterno.objects.all()
    permission_classes = [IsAdminUser]


class CuentaExternaViewSet(ModelViewSet):
    serializer_class = CuentaExternaSerializer
    queryset = CuentaExterna.objects.select_related("usuario", "sistema")
    permission_classes = [IsAdminUser]
