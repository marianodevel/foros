"""Context processors de la app core."""

from __future__ import annotations

from .funciones import estudio_desde_request
from .funciones import funciones_activas
from .sistemas import items_menu_sistemas


def sistemas_externos(request):
    """Expone los módulos activos y los enlaces de sistemas externos."""
    estudio = estudio_desde_request(request)
    return {
        "funciones_activas": funciones_activas(estudio),
        "sistemas_externos_menu": items_menu_sistemas(estudio=estudio),
    }
