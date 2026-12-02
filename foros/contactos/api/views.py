from __future__ import annotations

from rest_framework.viewsets import ModelViewSet

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto

from .serializers import ContactoSerializer


class ContactoViewSet(ModelViewSet):
    serializer_class = ContactoSerializer
    queryset = Contacto.objects.all()

    def get_queryset(self):
        contactos = super().get_queryset()
        busqueda = self.request.query_params.get("q", "").strip()
        tipo = self.request.query_params.get("tipo", "")
        if busqueda:
            contactos = contactos.filter(nombre__icontains=busqueda)
        if tipo in TipoContacto.values:
            contactos = contactos.filter(tipo=tipo)
        return contactos

    def perform_create(self, serializer) -> None:
        serializer.save(
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )

    def perform_update(self, serializer) -> None:
        serializer.save(actualizado_por=self.request.user)
