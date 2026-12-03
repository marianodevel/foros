from __future__ import annotations

from rest_framework.viewsets import ModelViewSet

from foros.agenda.constants import EstadoActividad
from foros.agenda.constants import TipoEvento
from foros.agenda.fechas import parsear_fecha
from foros.core.permisos import citas_visibles
from foros.core.permisos import eventos_visibles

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


class EventoViewSet(ModelViewSet):
    serializer_class = EventoSerializer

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
        serializer.save(
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        serializer.save(actualizado_por=self.request.user)


class CitaViewSet(ModelViewSet):
    serializer_class = CitaSerializer

    def get_queryset(self):
        citas = citas_visibles(self.request.user).select_related("contacto")
        citas = _filtrar_comun(citas, self.request.query_params)

        contacto = self.request.query_params.get("contacto", "").strip()
        if contacto.isdigit():
            citas = citas.filter(contacto_id=int(contacto))
        return citas

    def perform_create(self, serializer) -> None:
        serializer.save(
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        serializer.save(actualizado_por=self.request.user)
