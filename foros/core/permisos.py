"""Punto único de las reglas de acceso.

Hoy el estudio comparte todo y sólo los superusuarios administran usuarios.
Cuando existan roles, se cambia acá y ninguna vista necesita tocarse.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from foros.contactos.models import Contacto

from .models import Causa

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser

    from foros.users.models import User


def causas_visibles(usuario: User | AnonymousUser):
    if not usuario.is_authenticated:
        return Causa.objects.none()
    return Causa.objects.all()


def mis_causas(usuario: User | AnonymousUser):
    if not usuario.is_authenticated:
        return Causa.objects.none()
    return Causa.objects.filter(usuarios__usuario=usuario)


def contactos_visibles(usuario: User | AnonymousUser):
    if not usuario.is_authenticated:
        return Contacto.objects.none()
    return Contacto.objects.all()


def puede_administrar_usuarios(usuario: User | AnonymousUser) -> bool:
    return usuario.is_authenticated and usuario.is_superuser
