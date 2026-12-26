"""Cifrado simétrico de tokens y cookies de sesión del PJN."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet
from cryptography.fernet import InvalidToken
from django.conf import settings


class ErrorCifradoPJN(Exception):  # noqa: N818
    """No se pudo cifrar o descifrar el material de sesión del PJN."""


def _fernet() -> Fernet:
    """Deriva una clave Fernet estable a partir de ``SECRET_KEY``."""
    digest = hashlib.sha256(f"pjn:{settings.SECRET_KEY}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def cifrar_sesion(datos: dict[str, Any]) -> str:
    """Serializa y cifra el diccionario de tokens/cookies del PJN."""
    try:
        payload = json.dumps(datos, separators=(",", ":"), ensure_ascii=False)
        return _fernet().encrypt(payload.encode("utf-8")).decode("utf-8")
    except (TypeError, ValueError) as exc:
        msg = "No se pudieron cifrar los datos de sesión del PJN."
        raise ErrorCifradoPJN(msg) from exc


def descifrar_sesion(token: str) -> dict[str, Any]:
    """Descifra el token almacenado y devuelve el diccionario de sesión."""
    if not token:
        msg = "No hay datos de sesión del PJN almacenados."
        raise ErrorCifradoPJN(msg)
    try:
        payload = _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
        datos = json.loads(payload)
    except (InvalidToken, ValueError, TypeError) as exc:
        msg = "Los datos de sesión del PJN no se pudieron descifrar."
        raise ErrorCifradoPJN(msg) from exc

    if not isinstance(datos, dict):
        msg = "El contenido cifrado del PJN no es un diccionario."
        raise ErrorCifradoPJN(msg)
    return datos
