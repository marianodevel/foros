"""Constantes y configuración por defecto para la integración con PJN (SCW)."""

from __future__ import annotations

from django.conf import settings

CODIGO_PJN = "pjn"
NOMBRE_PJN = "PJN"

SSO_BASE_URL = "https://sso.pjn.gov.ar/auth/realms/pjn"
SSO_AUTH_URL = f"{SSO_BASE_URL}/protocol/openid-connect/auth"
SSO_TOKEN_URL = f"{SSO_BASE_URL}/protocol/openid-connect/token"

SSO_CLIENT_ID_DEFECTO = "pjn-portal"
SSO_REDIRECT_URI_DEFECTO = "https://portalpjn.pjn.gov.ar/auth/callback"
SCW_BASE_URL_DEFECTO = "https://scw-beta.pjn.gov.ar"

PERFIL_DEFECTO = "LETRADO_CAPITAL"

HTTP_TIMEOUT = 30
MARGEN_RENOVACION_SEGUNDOS = 45
PAGE_SIZE_DEFECTO = 50
MAX_PAGINAS_SEGURIDAD = 200

POLLING_INTERVALO_MINUTOS = 30
POLLING_BLOQUEO_MINUTOS = 15
POLLING_JITTER_MAXIMO = 120
POLLING_BACKOFF_MINUTOS = (5, 15, 30, 60)

PAUSA_DESCARGA_PDF_SEGUNDOS = 1.5

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def sso_client_id() -> str:
    return getattr(settings, "PJN_SSO_CLIENT_ID", SSO_CLIENT_ID_DEFECTO)


def sso_redirect_uri() -> str:
    return getattr(settings, "PJN_SSO_REDIRECT_URI", SSO_REDIRECT_URI_DEFECTO)


def scw_base_url() -> str:
    return str(getattr(settings, "PJN_SCW_BASE_URL", SCW_BASE_URL_DEFECTO)).rstrip("/")
