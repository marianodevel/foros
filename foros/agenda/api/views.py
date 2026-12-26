from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter
from drf_spectacular.utils import extend_schema
from drf_spectacular.utils import extend_schema_view
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from foros.agenda.constants import EstadoActividad
from foros.agenda.constants import TipoEvento
from foros.agenda.fechas import parsear_fecha
from foros.core.permisos import PermisoModuloEstudio
from foros.core.permisos import citas_visibles
from foros.core.permisos import eventos_visibles
from foros.core.services_tablero import sincronizar_celdas_desde_evento

from .serializers import CitaSerializer
from .serializers import EventoSerializer


def _filtrar_comun(queryset, params):
    estado = params.get("estado", "").strip()
    if estado in EstadoActividad.values:
        queryset = queryset.filter(estado=estado)

    busqueda = params.get("q", "").strip()
    if busqueda:
        queryset = queryset.filter(titulo__icontains=busqueda)

    desde = parsear_fecha(params.get("desde", ""))
    if desde:
        queryset = queryset.filter(inicio__date__gte=desde)
    hasta = parsear_fecha(params.get("hasta", ""))
    if hasta:
        queryset = queryset.filter(inicio__date__lte=hasta)
    return queryset


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Busca por título."),
            OpenApiParameter("estado", str, description="Filtra por estado."),
            OpenApiParameter("desde", str, description="Fecha inicial (YYYY-MM-DD)."),
            OpenApiParameter("hasta", str, description="Fecha final (YYYY-MM-DD)."),
            OpenApiParameter("causa", int, description="Filtra por ID de causa."),
            OpenApiParameter("tipo", str, description="Filtra por tipo de evento."),
        ],
    ),
)
class EventoViewSet(ModelViewSet):
    serializer_class = EventoSerializer
    permission_classes = [IsAuthenticated, PermisoModuloEstudio]
    modulo_permiso = "agenda"

    def _validar_causa_del_estudio(self, attrs: dict) -> None:
        causa = attrs.get("causa")
        if causa is not None and causa.estudio_id != self.request.user.estudio_id:
            raise ValidationError({"causa": "La causa no pertenece a tu estudio."})

    def get_queryset(self):
        eventos = eventos_visibles(self.request.user).select_related("causa")
        eventos = _filtrar_comun(eventos, self.request.query_params)

        causa = self.request.query_params.get("causa", "").strip()
        if causa.isdigit():
            eventos = eventos.filter(causa_id=int(causa))

        tipo = self.request.query_params.get("tipo", "").strip()
        if tipo in TipoEvento.values:
            eventos = eventos.filter(tipo=tipo)
        return eventos

    def perform_create(self, serializer) -> None:
        self._validar_causa_del_estudio(serializer.validated_data)
        serializer.save(
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        self._validar_causa_del_estudio(serializer.validated_data)
        evento = serializer.save(actualizado_por=self.request.user)
        sincronizar_celdas_desde_evento(evento, self.request.user)


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Busca por título."),
            OpenApiParameter("estado", str, description="Filtra por estado."),
            OpenApiParameter("desde", str, description="Fecha inicial (YYYY-MM-DD)."),
            OpenApiParameter("hasta", str, description="Fecha final (YYYY-MM-DD)."),
            OpenApiParameter("contacto", int, description="Filtra por ID de contacto."),
        ],
    ),
)
class CitaViewSet(ModelViewSet):
    serializer_class = CitaSerializer
    permission_classes = [IsAuthenticated, PermisoModuloEstudio]
    modulo_permiso = "agenda"

    def _validar_contacto_del_estudio(self, attrs: dict) -> None:
        contacto = attrs.get("contacto")
        if (
            contacto is not None
            and contacto.estudio_id != self.request.user.estudio_id
        ):
            raise ValidationError(
                {"contacto": "El contacto no pertenece a tu estudio."},
            )

    def get_queryset(self):
        citas = citas_visibles(self.request.user).select_related("contacto")
        citas = _filtrar_comun(citas, self.request.query_params)

        contacto = self.request.query_params.get("contacto", "").strip()
        if contacto.isdigit():
            citas = citas.filter(contacto_id=int(contacto))
        return citas

    def perform_create(self, serializer) -> None:
        self._validar_contacto_del_estudio(serializer.validated_data)
        serializer.save(
            estudio=self.request.user.estudio,
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        self._validar_contacto_del_estudio(serializer.validated_data)
        serializer.save(actualizado_por=self.request.user)
