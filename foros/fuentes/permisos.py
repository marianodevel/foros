"""Reglas de acceso desacopladas de la app ``fuentes``.

Este módulo no importa modelos del dominio externo (por ejemplo ``core.Causa``).
Resuelve las funciones de verificación de permisos configuradas en settings
(``FUENTES_VERIFICADOR_PERMISOS`` y ``FUENTES_CONSULTOR_OBJETOS_CITABLES``).
"""

from __future__ import annotations

from functools import wraps
from typing import TYPE_CHECKING

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.utils.module_loading import import_string

if TYPE_CHECKING:
    from django.db import models


def es_miembro_autenticado(usuario) -> bool:
    """True solo para usuarios activos que no son clientes ni expiraron."""
    if not usuario or not usuario.is_authenticated or not usuario.is_active:
        return False
    if getattr(usuario, "es_cliente", False):
        return False
    return not getattr(usuario, "esta_expirado", False)


def modelos_citables() -> list[str]:
    """Devuelve la lista blanca de modelos citables en formato ``app.modelo``."""
    return [
        str(modelo).strip().lower()
        for modelo in getattr(settings, "FUENTES_MODELOS_CITABLES", [])
    ]


def puede_acceder_objeto(usuario, objeto: object, accion: str = "ver") -> bool:
    """Consulta el verificador de permisos configurado en settings.

    Deniega por defecto si el usuario no es miembro interno o si no hay
    verificador configurado.
    """
    if not es_miembro_autenticado(usuario) or objeto is None:
        return False
    ruta = getattr(settings, "FUENTES_VERIFICADOR_PERMISOS", "")
    if not ruta:
        return False
    verificador = import_string(ruta)
    return bool(verificador(usuario, objeto, accion))


def objetos_accesibles(
    usuario,
    model_class: type[models.Model],
    accion: str = "ver",
) -> models.QuerySet:
    """Devuelve los objetos del modelo sobre los que el usuario tiene permiso."""
    if not es_miembro_autenticado(usuario):
        return model_class.objects.none()
    ruta = getattr(settings, "FUENTES_CONSULTOR_OBJETOS_CITABLES", "")
    if not ruta:
        return model_class.objects.none()
    consultor = import_string(ruta)
    return consultor(usuario, model_class, accion)


def solo_miembros(view_func):
    """Decorador para vistas web: exige sesión iniciada de un miembro interno."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not es_miembro_autenticado(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped
