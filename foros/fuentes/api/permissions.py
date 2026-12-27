from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS
from rest_framework.permissions import BasePermission

from foros.fuentes.permisos import es_miembro_autenticado
from foros.fuentes.permisos import puede_acceder_objeto


class SoloMiembrosAutenticados(BasePermission):
    """Permite acceso solo a usuarios autenticados internos (sin clientes)."""

    message = "Solo los miembros internos del estudio pueden acceder a fuentes."

    def has_permission(self, request, view) -> bool:
        return es_miembro_autenticado(request.user)


class PuedeAccederCita(BasePermission):
    """Control de acceso por objeto sobre la cita y su expediente destino."""

    message = "No tenés permiso para acceder a esta cita."

    def has_object_permission(self, request, view, obj) -> bool:
        accion = "ver" if request.method in SAFE_METHODS else "eliminar"
        return puede_acceder_objeto(request.user, obj.destino, accion=accion)
