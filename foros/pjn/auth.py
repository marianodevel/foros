"""Autenticación OIDC + PKCE (S256) contra el SSO Keycloak del PJN."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import time
from typing import Any
from urllib.parse import parse_qs
from urllib.parse import urljoin
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from requests.utils import dict_from_cookiejar

from .constants import HTTP_TIMEOUT
from .constants import MARGEN_RENOVACION_SEGUNDOS
from .constants import SSO_AUTH_URL
from .constants import SSO_TOKEN_URL
from .constants import USER_AGENT
from .constants import sso_client_id
from .constants import sso_redirect_uri
from .exceptions import RespuestaInesperadaPJN
from .exceptions import SesionPJNExpirada
from .exceptions import SolicitudIncompletaPJN

logger = logging.getLogger(__name__)

_CODIGOS_REDIRECCION = (301, 302, 303, 307, 308)
_MIN_SEPARADORES_JWT = 2


def normalizar_cuit(cuit: str) -> str:
    """Quita espacios y guiones de un CUIT/CUIL."""
    return "".join(ch for ch in (cuit or "") if ch.isdigit())


def generar_pkce() -> tuple[str, str]:
    """Genera un par ``(code_verifier, code_challenge)`` PKCE S256."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def decodificar_claims_jwt(access_token: str) -> dict[str, Any]:
    """Decodifica el payload de un JWT sin verificar firma (sólo lectura)."""
    if not access_token or access_token.count(".") < _MIN_SEPARADORES_JWT:
        return {}
    try:
        payload_b64 = access_token.split(".")[1]
        padding = "=" * (-len(payload_b64) % 4)
        crudo = base64.urlsafe_b64decode(payload_b64 + padding)
        datos = json.loads(crudo.decode("utf-8"))
    except (ValueError, TypeError, UnicodeDecodeError):
        return {}
    return datos if isinstance(datos, dict) else {}


def _extraer_code_y_state(location: str) -> tuple[str, str]:
    parsed = urlparse(location)
    params = parse_qs(parsed.query)
    if not params.get("code") and parsed.fragment:
        params = parse_qs(parsed.fragment)
    code = (params.get("code") or [""])[0]
    state = (params.get("state") or [""])[0]
    return code, state


def _extraer_action_login(html: str, base_url: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    form = soup.find("form", id="kc-form-login")
    if form is None or not form.get("action"):
        msg = "No se encontró el formulario de inicio de sesión en el SSO del PJN."
        raise RespuestaInesperadaPJN(msg)
    return urljoin(base_url, str(form["action"]))


def _construir_datos_sesion(
    token_data: dict[str, Any],
    *,
    cuit_fallback: str,
    cookies: dict[str, str],
    refresh_fallback: str = "",
) -> dict[str, Any]:
    access_token = str(token_data.get("access_token") or "")
    if not access_token:
        msg = "La respuesta de token del SSO del PJN no incluye access_token."
        raise RespuestaInesperadaPJN(msg)
    expires_in = int(token_data.get("expires_in") or 300)
    claims = decodificar_claims_jwt(access_token)
    cuit_jwt = normalizar_cuit(
        str(claims.get("cuil") or claims.get("preferred_username") or cuit_fallback),
    )
    return {
        "access_token": access_token,
        "refresh_token": str(token_data.get("refresh_token") or refresh_fallback),
        "expires_at": time.time() + expires_in,
        "cuit": cuit_jwt or normalizar_cuit(cuit_fallback),
        "nombre_usuario": str(claims.get("name") or "").strip(),
        "cookies": cookies,
    }


def _crear_sesion_http() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def autenticar_en_pjn(
    cuit: str,
    password: str,
    *,
    session: requests.Session | None = None,
) -> dict[str, Any] | None:
    """Autentica al usuario en el SSO del PJN y devuelve el dict de sesión.

    Devuelve ``None`` si las credenciales son rechazadas.
    Lanza ``RespuestaInesperadaPJN`` o ``SolicitudIncompletaPJN`` ante errores
    estructurales o de red.
    """
    cuit_norm = normalizar_cuit(cuit)
    http = session or _crear_sesion_http()
    verifier, challenge = generar_pkce()
    state = secrets.token_urlsafe(24)
    client_id = sso_client_id()
    redirect_uri = sso_redirect_uri()

    try:
        resp_form = http.get(
            SSO_AUTH_URL,
            params={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        msg = "No se pudo conectar con el SSO del PJN."
        raise SolicitudIncompletaPJN(msg) from exc

    if resp_form.status_code != requests.codes.ok:
        msg = f"El SSO del PJN devolvió HTTP {resp_form.status_code}."
        raise RespuestaInesperadaPJN(msg)

    action_url = _extraer_action_login(resp_form.text, resp_form.url)

    try:
        resp_post = http.post(
            action_url,
            data={
                "username": cuit_norm,
                "password": password,
                "credentialId": "",
                "login": "Ingresar",
            },
            allow_redirects=False,
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        msg = "No se pudo enviar las credenciales al SSO del PJN."
        raise SolicitudIncompletaPJN(msg) from exc

    location = resp_post.headers.get("Location", "")
    if resp_post.status_code not in _CODIGOS_REDIRECCION or not location:
        return None

    code, state_recibido = _extraer_code_y_state(location)
    if state_recibido and state_recibido != state:
        msg = "El parámetro state devuelto por el SSO del PJN no coincide."
        raise RespuestaInesperadaPJN(msg)
    if not code:
        return None

    try:
        resp_token = http.post(
            SSO_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "code": code,
                "code_verifier": verifier,
            },
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        msg = "No se pudo intercambiar el código OIDC del PJN."
        raise SolicitudIncompletaPJN(msg) from exc

    if resp_token.status_code != requests.codes.ok:
        msg = f"Error al obtener token OIDC del PJN (HTTP {resp_token.status_code})."
        raise RespuestaInesperadaPJN(msg)

    try:
        token_data = resp_token.json()
    except ValueError as exc:
        msg = "La respuesta de token del SSO del PJN no es JSON válido."
        raise RespuestaInesperadaPJN(msg) from exc

    return _construir_datos_sesion(
        token_data,
        cuit_fallback=cuit_norm,
        cookies=dict_from_cookiejar(http.cookies),
    )


def refrescar_token(
    datos_sesion: dict[str, Any],
    *,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Renueva el ``access_token`` usando el ``refresh_token`` almacenado."""
    refresh = str(datos_sesion.get("refresh_token") or "")
    if not refresh:
        msg = "No hay refresh_token disponible para el PJN."
        raise SesionPJNExpirada(msg)

    http = session or _crear_sesion_http()
    try:
        resp = http.post(
            SSO_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "client_id": sso_client_id(),
                "refresh_token": refresh,
            },
            timeout=HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        msg = "No se pudo renovar el token en el SSO del PJN."
        raise SolicitudIncompletaPJN(msg) from exc

    if resp.status_code in (400, 401):
        try:
            err_data = resp.json()
        except ValueError:
            detalle = (resp.text or "")[:200]
        else:
            if isinstance(err_data, dict):
                error = str(err_data.get("error") or "").strip()
                desc = str(err_data.get("error_description") or "").strip()
                detalle = f"{error}: {desc}".strip(": ") or str(err_data)[:200]
            else:
                detalle = str(err_data)[:200]
        logger.warning(
            "Keycloak rechazó refresh_token del PJN (HTTP %d): %s",
            resp.status_code,
            detalle,
        )
        raise SesionPJNExpirada

    if resp.status_code != requests.codes.ok:
        msg = f"El SSO del PJN devolvió HTTP {resp.status_code} al renovar token."
        raise SolicitudIncompletaPJN(msg)

    try:
        token_data = resp.json()
    except ValueError as exc:
        msg = "La respuesta de renovación del SSO del PJN no es JSON válido."
        raise RespuestaInesperadaPJN(msg) from exc

    cookies = dict(datos_sesion.get("cookies") or {})
    cookies.update(dict_from_cookiejar(http.cookies))
    nuevos = _construir_datos_sesion(
        token_data,
        cuit_fallback=str(datos_sesion.get("cuit") or ""),
        cookies=cookies,
        refresh_fallback=refresh,
    )
    if not nuevos["nombre_usuario"]:
        nuevos["nombre_usuario"] = str(datos_sesion.get("nombre_usuario") or "")
    return nuevos


def token_por_vencer(
    datos_sesion: dict[str, Any],
    *,
    margen: int = MARGEN_RENOVACION_SEGUNDOS,
) -> bool:
    """Indica si el ``access_token`` está vencido o próximo a vencer."""
    if not datos_sesion.get("access_token"):
        return True
    expires_at = float(datos_sesion.get("expires_at") or 0)
    return time.time() >= (expires_at - margen)
