"""Middleware para aplicar bloqueos de módulos transversales (allauth/clientes)."""

from __future__ import annotations

from django.core.exceptions import PermissionDenied

from .funciones import exigir_funcion
from .funciones import funcion_activa
from .funciones import mensaje_funcion_desactivada
from .funciones_catalogo import Funcion

URLS_EXENTAS_PORTAL_CLIENTE = frozenset({"account_logout", "account_login"})
URLS_REGISTRO_PUBLICO = frozenset({"account_signup", "socialaccount_signup"})


class FuncionesMiddleware:
    """Bloquea con HTTP 403 el acceso a módulos transversales desactivados."""

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = getattr(request, "resolver_match", None)
        url_name = match.url_name if match is not None else ""

        usuario = getattr(request, "user", None)
        if (
            usuario is not None
            and usuario.is_authenticated
            and getattr(usuario, "es_cliente", False)
            and url_name not in URLS_EXENTAS_PORTAL_CLIENTE
            and not funcion_activa(
                Funcion.PORTAL_CLIENTES.value,
                estudio=usuario.estudio,
            )
        ):
            raise PermissionDenied(
                mensaje_funcion_desactivada(Funcion.PORTAL_CLIENTES.value),
            )

        if url_name and url_name.startswith("mfa_"):
            exigir_funcion(request, Funcion.MFA.value)

        if url_name in URLS_REGISTRO_PUBLICO and not funcion_activa(
            Funcion.REGISTRO_PUBLICO.value,
        ):
            raise PermissionDenied(
                mensaje_funcion_desactivada(Funcion.REGISTRO_PUBLICO.value),
            )
