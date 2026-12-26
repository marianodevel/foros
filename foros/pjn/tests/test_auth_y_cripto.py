"""Pruebas de autenticación OIDC PKCE y cifrado para PJN."""

from __future__ import annotations

import base64
import hashlib
import json
import time
from unittest.mock import MagicMock

import pytest

from foros.pjn import auth
from foros.pjn import cripto
from foros.pjn.exceptions import RespuestaInesperadaPJN
from foros.pjn.exceptions import SesionPJNExpirada


def _fake_jwt(payload: dict) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"RS256"}').rstrip(b"=").decode("ascii")
    body = (
        base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8"))
        .rstrip(b"=")
        .decode("ascii")
    )
    return f"{header}.{body}.firma"


def test_cifrar_y_descifrar_sesion_roundtrip() -> None:
    datos = {
        "access_token": "abc.def.ghi",
        "refresh_token": "ref-123",
        "cuit": "20123456789",
        "cookies": {"SESSION": "xyz"},
    }
    cifrado = cripto.cifrar_sesion(datos)
    assert "abc.def.ghi" not in cifrado
    assert cripto.descifrar_sesion(cifrado) == datos


def test_descifrar_sesion_invalida_lanza_error() -> None:
    with pytest.raises(cripto.ErrorCifradoPJN):
        cripto.descifrar_sesion("")
    with pytest.raises(cripto.ErrorCifradoPJN):
        cripto.descifrar_sesion("token-corrupto")


def test_generar_pkce_es_s256_valido() -> None:
    verifier, challenge = auth.generar_pkce()
    esperado = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert challenge == esperado
    assert "=" not in challenge


def test_autenticar_en_pjn_flujo_completo() -> None:
    jwt_token = _fake_jwt(
        {
            "cuil": "20123456789",
            "name": "ABOGADO PRUEBA",
            "preferred_username": "20123456789",
        },
    )
    html_login = (
        '<html><body><form id="kc-form-login" method="post" '
        'action="/auth/realms/pjn/login-actions/authenticate?session_code=123">'
        "</form></body></html>"
    )
    estado_enviado: dict[str, str] = {}

    session = MagicMock()
    session.cookies = {}

    def fake_get(url, params=None, timeout=None):
        assert params["client_id"] == "pjn-scw"
        assert params["redirect_uri"] == "https://scw-beta.pjn.gov.ar/"
        estado_enviado["state"] = params["state"]
        estado_enviado["challenge"] = params["code_challenge"]
        assert params["code_challenge_method"] == "S256"
        resp = MagicMock()
        resp.status_code = 200
        resp.text = html_login
        resp.url = url
        return resp

    def fake_post(url, data=None, *, allow_redirects=True, timeout=None):
        resp = MagicMock()
        if "login-actions/authenticate" in url:
            assert data["username"] == "20123456789"
            assert data["password"] == "secreto"  # noqa: S105
            resp.status_code = 302
            resp.headers = {
                "Location": (
                    "https://scw-beta.pjn.gov.ar/"
                    f"?state={estado_enviado['state']}&code=code-oidc-1"
                ),
            }
            return resp
        assert data["grant_type"] == "authorization_code"
        assert data["code"] == "code-oidc-1"
        assert data["code_verifier"]
        resp.status_code = 200
        resp.json.return_value = {
            "access_token": jwt_token,
            "refresh_token": "refresh-1",
            "expires_in": 300,
        }
        return resp

    session.get.side_effect = fake_get
    session.post.side_effect = fake_post

    datos = auth.autenticar_en_pjn("20-12345678-9", "secreto", session=session)
    assert datos is not None
    assert datos["access_token"] == jwt_token
    assert datos["refresh_token"] == "refresh-1"  # noqa: S105
    assert datos["cuit"] == "20123456789"
    assert datos["nombre_usuario"] == "ABOGADO PRUEBA"
    assert datos["expires_at"] > time.time()


def test_autenticar_en_pjn_credenciales_invalidas_devuelve_none() -> None:
    session = MagicMock()
    session.cookies = {}
    resp_get = MagicMock(
        status_code=200,
        text='<form id="kc-form-login" action="/login"></form>',
        url="https://sso.pjn.gov.ar/auth",
    )
    resp_post = MagicMock(status_code=200, headers={})
    session.get.return_value = resp_get
    session.post.return_value = resp_post

    assert auth.autenticar_en_pjn("20-11111111-1", "mal", session=session) is None


def test_autenticar_en_pjn_state_distinto_lanza_error() -> None:
    session = MagicMock()
    session.cookies = {}
    resp_get = MagicMock(
        status_code=200,
        text='<form id="kc-form-login" action="/login"></form>',
        url="https://sso.pjn.gov.ar/auth",
    )
    resp_post = MagicMock(
        status_code=302,
        headers={
            "Location": "https://scw-beta.pjn.gov.ar/?state=otro&code=c1",
        },
    )
    session.get.return_value = resp_get
    session.post.return_value = resp_post

    with pytest.raises(RespuestaInesperadaPJN):
        auth.autenticar_en_pjn("20111111111", "ok", session=session)


def test_refrescar_token_exitoso_y_expirado() -> None:
    session = MagicMock()
    session.cookies = {}
    resp_ok = MagicMock(status_code=200)
    resp_ok.json.return_value = {
        "access_token": _fake_jwt({"cuil": "20123456789", "name": "DRA TEST"}),
        "refresh_token": "ref-nuevo",
        "expires_in": 300,
    }
    session.post.return_value = resp_ok

    nuevos = auth.refrescar_token(
        {"refresh_token": "ref-viejo", "cuit": "20123456789", "cookies": {}},
        session=session,
    )
    assert nuevos["refresh_token"] == "ref-nuevo"  # noqa: S105
    assert nuevos["nombre_usuario"] == "DRA TEST"

    resp_400 = MagicMock(status_code=400)
    resp_400.json.return_value = {
        "error": "invalid_grant",
        "error_description": "Session not active",
    }
    session.post.return_value = resp_400
    with pytest.raises(SesionPJNExpirada):
        auth.refrescar_token({"refresh_token": "ref-vencido"}, session=session)


def test_sesion_expirada_prefijo_y_limpieza() -> None:
    exc = SesionPJNExpirada("Token revocado.")
    assert SesionPJNExpirada.es_resultado(exc)
    assert SesionPJNExpirada.limpiar_mensaje(exc) == "Token revocado."
    assert not SesionPJNExpirada.es_resultado("ok")
