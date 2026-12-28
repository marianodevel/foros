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

from .funciones import funcion_activa
from .funciones import mensaje_funcion_desactivada
from .funciones_catalogo import Funcion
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


def requiere_administrador_estudio(view_func):
    """Decorador que exige sesión iniciada de un administrador del estudio."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not (request.user.is_active and request.user.es_administrador_estudio()):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped


def causas_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.CAUSAS_VER.value):
        return Causa.objects.none()
    if not funcion_activa(Funcion.CAUSAS.value, estudio=usuario.estudio_id):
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
    if not funcion_activa(Funcion.CONTACTOS.value, estudio=usuario.estudio_id):
        return Contacto.objects.none()
    return Contacto.objects.filter(estudio_id=usuario.estudio_id)


def eventos_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.AGENDA_VER.value):
        return Evento.objects.none()
    if not funcion_activa(Funcion.AGENDA.value, estudio=usuario.estudio_id):
        return Evento.objects.none()
    return Evento.objects.filter(causa__estudio_id=usuario.estudio_id)


def citas_visibles(usuario: User | AnonymousUser):
    if not tiene_permiso(usuario, PermisoEstudio.AGENDA_VER.value):
        return Cita.objects.none()
    if not funcion_activa(Funcion.AGENDA.value, estudio=usuario.estudio_id):
        return Cita.objects.none()
    return Cita.objects.filter(estudio_id=usuario.estudio_id)


def puede_administrar_usuarios(usuario: User | AnonymousUser) -> bool:
    return tiene_permiso(usuario, PermisoEstudio.ADMINISTRAR_USUARIOS.value)


def puede_administrar_roles(usuario: User | AnonymousUser) -> bool:
    return tiene_permiso(usuario, PermisoEstudio.ADMINISTRAR_ROLES.value)


def puede_administrar_estudio(usuario: User | AnonymousUser) -> bool:
    return puede_administrar_usuarios(usuario) or puede_administrar_roles(usuario)


def puede_autorizar_clientes(usuario: User | AnonymousUser) -> bool:
    return tiene_permiso(
        usuario,
        PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value,
    ) and funcion_activa(
        Funcion.PORTAL_CLIENTES.value,
        estudio=usuario.estudio_id,
    )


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


MAPA_MODULO_A_FUNCION: dict[str, str] = {
    "causas": Funcion.CAUSAS.value,
    "tablero": Funcion.TABLERO.value,
    "agenda": Funcion.AGENDA.value,
    "contactos": Funcion.CONTACTOS.value,
}


def _funcion_bloqueada_para_vista(estudio_id: int | None, view) -> str | None:
    codigos = [Funcion.API_REST.value]
    funcion_req = getattr(view, "funcion_requerida", None)
    if funcion_req:
        codigos.append(funcion_req)
    modulo = getattr(view, "modulo_permiso", None)
    if modulo in MAPA_MODULO_A_FUNCION:
        codigos.append(MAPA_MODULO_A_FUNCION[modulo])
    for codigo in codigos:
        if not funcion_activa(codigo, estudio=estudio_id):
            return codigo
    return None


class RequiereFuncionAPI(BasePermission):
    """Exige que ``api_rest`` y la función del viewset estén activas."""

    message = "El módulo solicitado se encuentra desactivado."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        estudio_id = (
            user.estudio_id if user is not None and user.is_authenticated else None
        )
        bloqueada = _funcion_bloqueada_para_vista(estudio_id, view)
        if bloqueada is not None:
            self.message = mensaje_funcion_desactivada(bloqueada)
            return False
        return True


class PermisoModuloEstudio(BasePermission):
    """Permiso DRF basado en ``view.modulo_permiso`` y el método HTTP."""

    message = "No tenés permiso para realizar esta acción en el estudio."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False

        bloqueada = _funcion_bloqueada_para_vista(user.estudio_id, view)
        if bloqueada is not None:
            self.message = mensaje_funcion_desactivada(bloqueada)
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
