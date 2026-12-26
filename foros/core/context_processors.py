"""Context processors de la app core."""

from __future__ import annotations

from .sistemas import items_menu_sistemas


def sistemas_externos(request):
    """Expone los enlaces de navegación de los sistemas externos registrados."""
    return {
        "sistemas_externos_menu": items_menu_sistemas(),
    }
