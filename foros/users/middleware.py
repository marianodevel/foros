"""Middleware para expirar y eliminar cuentas de tipo cliente vencidas."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect


class ExpiracionUsuarioClienteMiddleware:
    """Cierra la sesión y elimina al instante una cuenta cliente vencida."""

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, "user", None)
        if (
            usuario is not None
            and usuario.is_authenticated
            and getattr(usuario, "esta_expirado", False)
        ):
            logout(request)
            usuario.delete()
            messages.warning(
                request,
                "Tu cuenta de acceso temporal venció y fue eliminada.",
            )
            return redirect(settings.LOGIN_URL)
        return self.get_response(request)
