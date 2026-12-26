"""Cliente HTTP autenticado para la API JSON de SCW v3.3.0 (PJN)."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING
from typing import Any

import requests
from requests.utils import cookiejar_from_dict
from requests.utils import dict_from_cookiejar

from .auth import refrescar_token
from .auth import token_por_vencer
from .constants import HTTP_TIMEOUT
from .constants import MAX_PAGINAS_SEGURIDAD
from .constants import PAGE_SIZE_DEFECTO
from .constants import USER_AGENT
from .constants import scw_base_url
from .exceptions import RateLimitPJN
from .exceptions import RespuestaInesperadaPJN
from .exceptions import SesionPJNExpirada
from .exceptions import SolicitudIncompletaPJN

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

_RE_FILENAME = re.compile(r'filename="?([^";]+)"?', re.IGNORECASE)
_HTTP_ERROR_SERVIDOR = 500


def _extraer_nombre_pdf(headers: Any, pjn_id_exp: int, pjn_id_act: int) -> str:
    disposicion = str(headers.get("Content-Disposition") or "")
    match = _RE_FILENAME.search(disposicion)
    if match:
        nombre = match.group(1).strip()
        if nombre:
            return nombre
    return f"pjn_{pjn_id_exp}_{pjn_id_act}.pdf"


def _parsear_rate_limit_remaining(headers: Any) -> int | None:
    valor = headers.get("x-rate-limit-remaining")
    if valor is None:
        return None
    try:
        return int(str(valor).strip())
    except ValueError:
        return None


class ClientePJN:
    """Wrapper sobre ``requests.Session`` con renovación automática de JWT."""

    def __init__(
        self,
        datos_sesion: dict[str, Any],
        *,
        al_actualizar_sesion: Callable[[dict[str, Any]], None] | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.datos_sesion = dict(datos_sesion)
        self._al_actualizar_sesion = al_actualizar_sesion
        self.base_url = scw_base_url()
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/plain, */*",
            },
        )
        cookies = dict(self.datos_sesion.get("cookies") or {})
        cookies.setdefault("SCW_BETA_ENABLED", "true")
        self.session.cookies.update(cookiejar_from_dict(cookies))

    def _renovar_tokens(self) -> None:
        nuevos = refrescar_token(self.datos_sesion, session=self.session)
        self.datos_sesion = nuevos
        if self._al_actualizar_sesion is not None:
            self._al_actualizar_sesion(dict(nuevos))

    def _asegurar_token_vigente(self) -> None:
        if token_por_vencer(self.datos_sesion):
            self._renovar_tokens()

    def _sincronizar_cookies(self) -> None:
        self.datos_sesion["cookies"] = dict_from_cookiejar(self.session.cookies)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        reintento_auth: bool = True,
    ) -> requests.Response:
        self._asegurar_token_vigente()
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.datos_sesion.get('access_token', '')}",
        }
        try:
            resp = self.session.request(
                method,
                url,
                params=params,
                headers=headers,
                timeout=HTTP_TIMEOUT,
            )
        except requests.RequestException as exc:
            msg = f"Error de conexión con SCW ({path})."
            raise SolicitudIncompletaPJN(msg) from exc

        self._sincronizar_cookies()

        if resp.status_code in (401, 403):
            if reintento_auth:
                self._renovar_tokens()
                return self._request(
                    method,
                    path,
                    params=params,
                    reintento_auth=False,
                )
            raise SesionPJNExpirada

        if resp.status_code == requests.codes.too_many_requests:
            msg = "El PJN limitó temporalmente las solicitudes (HTTP 429)."
            raise RateLimitPJN(msg)

        if resp.status_code >= _HTTP_ERROR_SERVIDOR:
            msg = f"SCW devolvió error de servidor (HTTP {resp.status_code})."
            raise SolicitudIncompletaPJN(msg)

        if resp.status_code != requests.codes.ok:
            msg = f"SCW devolvió HTTP {resp.status_code} en {path}."
            raise RespuestaInesperadaPJN(msg)

        return resp

    def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        resp = self._request("GET", path, params=params)
        try:
            data = resp.json()
        except ValueError as exc:
            msg = f"SCW no devolvió JSON válido en {path}."
            raise RespuestaInesperadaPJN(msg) from exc
        if not isinstance(data, dict):
            msg = f"SCW devolvió un JSON inesperado en {path}."
            raise RespuestaInesperadaPJN(msg)
        return data

    def _paginar(
        self,
        path: str,
        *,
        params_base: dict[str, Any] | None = None,
        page_size: int = PAGE_SIZE_DEFECTO,
        max_paginas: int | None = None,
    ) -> list[dict[str, Any]]:
        resultados: list[dict[str, Any]] = []
        limite = max_paginas or MAX_PAGINAS_SEGURIDAD
        for pagina in range(limite):
            params = dict(params_base or {})
            params["page"] = pagina
            params["pageSize"] = page_size
            data = self._get_json(path, params=params)
            items = data.get("items")
            if not isinstance(items, list):
                msg = f"La respuesta paginada de {path} no contiene 'items'."
                raise RespuestaInesperadaPJN(msg)
            resultados.extend(items)
            if not data.get("hasNext"):
                break
        return resultados

    def obtener_info_usuario(self) -> dict[str, Any]:
        return self._get_json("/api/usuario/info")

    def listar_relacionados(
        self,
        *,
        perfil: str,
        incluir_fuera_de_tramite: bool = False,
        page_size: int = PAGE_SIZE_DEFECTO,
    ) -> list[dict[str, Any]]:
        return self._paginar(
            "/api/expedientes/mis-relacionados",
            params_base={
                "allItems": str(incluir_fuera_de_tramite).lower(),
                "onlyDejarNota": "false",
                "perfil": perfil,
            },
            page_size=page_size,
        )

    def listar_favoritos(
        self,
        *,
        page_size: int = PAGE_SIZE_DEFECTO,
    ) -> list[dict[str, Any]]:
        return self._paginar(
            "/api/expedientes/mis-favoritos",
            page_size=page_size,
        )

    def obtener_expediente(self, pjn_id: int) -> dict[str, Any]:
        return self._get_json(f"/api/expedientes/{pjn_id}")

    def listar_actuaciones(
        self,
        pjn_id: int,
        *,
        page_size: int = PAGE_SIZE_DEFECTO,
        max_paginas: int | None = None,
    ) -> list[dict[str, Any]]:
        return self._paginar(
            f"/api/actuaciones/{pjn_id}",
            params_base={
                "despachosYEscritos": "true",
                "notificaciones": "true",
                "oficios": "true",
                "documentosDigitalizados": "true",
                "informacion": "true",
                "otrasActuaciones": "true",
                "desc": "true",
            },
            page_size=page_size,
            max_paginas=max_paginas,
        )

    def descargar_pdf_actuacion(
        self,
        pjn_id_exp: int,
        pjn_id_act: int,
        *,
        es_actual: bool = True,
    ) -> tuple[bytes, str, int | None]:
        """Descarga el PDF de una actuación usando el flujo de 3 pasos de SCW."""
        info = self._get_json(
            f"/api/actuaciones/{pjn_id_exp}/{pjn_id_act}/documento-info",
            params={"actual": str(es_actual).lower()},
        )
        doc_id = info.get("id")
        tipo_doc = info.get("tipo")
        if not doc_id or not tipo_doc:
            msg = "documento-info del PJN no devolvió 'id' ni 'tipo'."
            raise RespuestaInesperadaPJN(msg)

        resp_access = self._request(
            "GET",
            "/api/documentos/access",
            params={"id": doc_id, "tipoDoc": tipo_doc},
        )
        remaining = _parsear_rate_limit_remaining(resp_access.headers)
        try:
            access_data = resp_access.json()
        except ValueError as exc:
            msg = "Respuesta inválida en /api/documentos/access."
            raise RespuestaInesperadaPJN(msg) from exc

        key = access_data.get("code")
        if not key:
            msg = "/api/documentos/access no devolvió la clave de descarga."
            raise RespuestaInesperadaPJN(msg)

        resp_pdf = self._request(
            "GET",
            "/api/documentos/download",
            params={"id": doc_id, "tipoDoc": tipo_doc, "key": key},
        )
        contenido = resp_pdf.content
        if not contenido:
            msg = "El PDF descargado desde el PJN está vacío."
            raise SolicitudIncompletaPJN(msg)

        nombre = _extraer_nombre_pdf(resp_pdf.headers, pjn_id_exp, pjn_id_act)
        return contenido, nombre, remaining
