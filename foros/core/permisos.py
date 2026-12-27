"""Punto único de las reglas de acceso y aislamiento por estudio."""

from __future__ import annotations

from functools import wraps
from typing import TYPE_CHECKING

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.users.permisos_catalogo import PermisoEstudio

from .models import Causa

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser

    from foros.users.models import User


def tiene_permiso(usuario: User | AnonymousUser, codigo: str) -> bool:
    if not usuario.is_authenticated or not usuario.is_active:
        return False
    return usuario.tiene_permiso(codigo)


def exigir_permiso(usuario: User | AnonymousUser, codigo: str) -> None:
    if not tiene_permiso(usuario, codigo):
        raise PermissionDenied


def requiere_permiso(codigo: str):
    """Decorador que exige sesión iniciada y el permiso indicado del estudio."""

    def decorador(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            exigir_permiso(request.user, codigo)
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorador


def requiere_superusuario(view_func):
    """Decorador que exige sesión iniciada de un superusuario activo."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not (request.user.is_active and request.user.is_superuser):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped


def causas_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.CAUSAS_VER.value):
        return Causa.objects.none()
    if usuario.es_cliente:
        if not usuario.contacto_id:
            return Causa.objects.none()
        return Causa.objects.filter(
            estudio_id=usuario.estudio_id,
            contactos__contacto_id=usuario.contacto_id,
            contactos__contacto__tipo=TipoContacto.CLIENTE,
            contactos__autorizado_portal=True,
        ).distinct()
    return Causa.objects.filter(estudio_id=usuario.estudio_id)


def mis_causas(usuario: User | AnonymousUser):
    return causas_visibles(usuario).filter(usuarios__usuario=usuario)


def contactos_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.CONTACTOS_VER.value):
        return Contacto.objects.none()
    return Contacto.objects.filter(estudio_id=usuario.estudio_id)


def eventos_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.AGENDA_VER.value):
        return Evento.objects.none()
    return Evento.objects.filter(causa__estudio_id=usuario.estudio_id)


def citas_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.AGENDA_VER.value):
        return Cita.objects.none()
    return Cita.objects.filter(estudio_id=usuario.estudio_id)


def puede_administrar_usuarios(usuario: User | AnonymousUser) -> bool:
    return tiene_permiso(usuario, PermisoEstudio.ADMINISTRAR_USUARIOS.value)


def puede_administrar_roles(usuario: User | AnonymousUser) -> bool:
    return tiene_permiso(usuario, PermisoEstudio.ADMINISTRAR_ROLES.value)


def puede_administrar_estudio(usuario: User | AnonymousUser) -> bool:
    return puede_administrar_usuarios(usuario) or puede_administrar_roles(usuario)


def puede_autorizar_clientes(usuario: User | AnonymousUser) -> bool:
    return tiene_permiso(usuario, PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value)


def puede_acceder_objeto_citable(
    usuario: User | AnonymousUser,
    objeto: object,
    accion: str = "ver",
) -> bool:
    """Verifica si un usuario puede ver o modificar citas sobre un objeto."""
    if (
        not usuario.is_authenticated
        or not usuario.is_active
        or usuario.es_cliente
        or usuario.esta_expirado
    ):
        return False
    if isinstance(objeto, Causa):
        if accion in ("crear", "editar", "eliminar") and not tiene_permiso(
            usuario,
            PermisoEstudio.CAUSAS_EDITAR.value,
        ):
            return False
        return mis_causas(usuario).filter(pk=objeto.pk).exists()
    return False


def objetos_citables_accesibles(
    usuario: User | AnonymousUser,
    model_class,
    accion: str = "ver",
):
    """Devuelve el queryset de objetos citables accesibles para el usuario."""
    if (
        not usuario.is_authenticated
        or not usuario.is_active
        or usuario.es_cliente
        or usuario.esta_expirado
    ):
        return model_class.objects.none()
    if model_class is Causa:
        if accion in ("crear", "editar", "eliminar") and not tiene_permiso(
            usuario,
            PermisoEstudio.CAUSAS_EDITAR.value,
        ):
            return Causa.objects.none()
        return mis_causas(usuario)
    return model_class.objects.none()


_ACCION_POR_METODO_HTTP: dict[str, str] = {
    "GET": "ver",
    "HEAD": "ver",
    "OPTIONS": "ver",
    "POST": "crear",
    "PUT": "editar",
    "PATCH": "editar",
    "DELETE": "eliminar",
}


class NoEsCliente(BasePermission):
    """Bloquea el acceso a usuarios de tipo cliente."""

    message = "Los usuarios cliente no tienen acceso a este recurso."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and not user.es_cliente,
        )


class PermisoModuloEstudio(BasePermission):
    """Permiso DRF basado en ``view.modulo_permiso`` y el método HTTP."""

    message = "No tenés permiso para realizar esta acción en el estudio."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False

        mapa_metodo = getattr(view, "permisos_por_metodo", None)
        if mapa_metodo and request.method in mapa_metodo:
            return tiene_permiso(user, mapa_metodo[request.method])

        modulo = getattr(view, "modulo_permiso", None)
        if not modulo:
            return True

        accion = _ACCION_POR_METODO_HTTP.get(request.method, "ver")
        if modulo == "tablero" and accion != "ver":
            codigo = PermisoEstudio.TABLERO_EDITAR.value
        else:
            codigo = f"{modulo}.{accion}"
        return tiene_permiso(user, codigo)
