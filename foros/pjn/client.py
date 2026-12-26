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
        self.datos_sesion["cookies"] = cookies
        self.session.cookies.update(cookiejar_from_dict(cookies))
        self._expedientes_autorizados: set[int] = set()

    def _renovar_tokens(self) -> None:
        nuevos = dict(refrescar_token(self.datos_sesion, session=self.session))
        cookies = dict(nuevos.get("cookies") or {})
        cookies.update(dict_from_cookiejar(self.session.cookies))
        nuevos["cookies"] = cookies
        self.datos_sesion = nuevos
        if self._al_actualizar_sesion is not None:
            self._al_actualizar_sesion(dict(nuevos))

    def _asegurar_token_vigente(self) -> None:
        if token_por_vencer(self.datos_sesion):
            self._renovar_tokens()

    def _sincronizar_cookies(self) -> None:
        nuevas = dict_from_cookiejar(self.session.cookies)
        if nuevas != (self.datos_sesion.get("cookies") or {}):
            self.datos_sesion["cookies"] = nuevas
            if self._al_actualizar_sesion is not None:
                self._al_actualizar_sesion(dict(self.datos_sesion))

    def _verificar_estado_http(
        self,
        resp: requests.Response,
        path: str,
    ) -> None:
        if resp.status_code == requests.codes.too_many_requests:
            logger.warning("SCW devolvió HTTP 429 en %s.", path)
            msg = "El PJN limitó temporalmente las solicitudes (HTTP 429)."
            raise RateLimitPJN(msg)

        if resp.status_code >= _HTTP_ERROR_SERVIDOR:
            logger.warning("SCW devolvió HTTP %d en %s.", resp.status_code, path)
            msg = f"SCW devolvió error de servidor (HTTP {resp.status_code})."
            raise SolicitudIncompletaPJN(msg)

        if resp.status_code != requests.codes.ok:
            logger.warning("SCW devolvió HTTP %d en %s.", resp.status_code, path)
            msg = f"SCW devolvió HTTP {resp.status_code} en {path}."
            raise RespuestaInesperadaPJN(msg)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        referer: str | None = None,
        reintento_auth: bool = True,
    ) -> requests.Response:
        self._asegurar_token_vigente()
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.datos_sesion.get('access_token', '')}",
            "Referer": referer or f"{self.base_url}/",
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

        if resp.status_code == requests.codes.unauthorized:
            if reintento_auth:
                logger.debug("SCW devolvió HTTP 401 en %s; renovando token.", path)
                self._renovar_tokens()
                return self._request(
                    method,
                    path,
                    params=params,
                    referer=referer,
                    reintento_auth=False,
                )
            logger.warning("SCW devolvió HTTP 401 tras renovar token en %s.", path)
            raise SesionPJNExpirada

        if resp.status_code == requests.codes.forbidden:
            logger.warning(
                "SCW devolvió HTTP 403 en %s (reintento_auth=%s): %s",
                path,
                reintento_auth,
                (resp.text or "")[:300],
            )
            if reintento_auth:
                self._renovar_tokens()
                return self._request(
                    method,
                    path,
                    params=params,
                    referer=referer,
                    reintento_auth=False,
                )
            if path == "/api/usuario/info":
                raise SesionPJNExpirada
            msg = f"SCW denegó el acceso (HTTP 403) en {path}."
            raise SolicitudIncompletaPJN(msg)

        self._verificar_estado_http(resp, path)
        return resp

    def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        referer: str | None = None,
    ) -> dict[str, Any]:
        resp = self._request("GET", path, params=params, referer=referer)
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
        referer: str | None = None,
        page_size: int = PAGE_SIZE_DEFECTO,
        max_paginas: int | None = None,
    ) -> list[dict[str, Any]]:
        resultados: list[dict[str, Any]] = []
        limite = max_paginas or MAX_PAGINAS_SEGURIDAD
        for pagina in range(limite):
            params = dict(params_base or {})
            params["page"] = pagina
            params["pageSize"] = page_size
            data = self._get_json(path, params=params, referer=referer)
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
            referer=f"{self.base_url}/mis-relacionados",
            page_size=page_size,
        )

    def listar_favoritos(
        self,
        *,
        page_size: int = PAGE_SIZE_DEFECTO,
    ) -> list[dict[str, Any]]:
        return self._paginar(
            "/api/expedientes/mis-favoritos",
            referer=f"{self.base_url}/mis-favoritos",
            page_size=page_size,
        )

    def obtener_expediente(self, pjn_id: int) -> dict[str, Any]:
        return self._get_json(
            f"/api/expedientes/{pjn_id}",
            referer=f"{self.base_url}/expediente/{pjn_id}",
        )

    def asegurar_acceso_expediente(self, pjn_id: int) -> None:
        """Consulta el expediente para inicializar su acceso en la sesión SCW."""
        if pjn_id in self._expedientes_autorizados:
            return
        data = self.obtener_expediente(pjn_id)
        acceso = data.get("acceso")
        if acceso and acceso != "PERMITIDO":
            msg = f"SCW informó acceso '{acceso}' para el expediente {pjn_id}."
            raise SolicitudIncompletaPJN(msg)
        self._expedientes_autorizados.add(pjn_id)

    def listar_actuaciones(
        self,
        pjn_id: int,
        *,
        page_size: int = PAGE_SIZE_DEFECTO,
        max_paginas: int | None = None,
    ) -> list[dict[str, Any]]:
        self.asegurar_acceso_expediente(pjn_id)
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
            referer=f"{self.base_url}/expediente/{pjn_id}",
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
        self.asegurar_acceso_expediente(pjn_id_exp)
        referer = f"{self.base_url}/expediente/{pjn_id_exp}"
        info = self._get_json(
            f"/api/actuaciones/{pjn_id_exp}/{pjn_id_act}/documento-info",
            params={"actual": str(es_actual).lower()},
            referer=referer,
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
            referer=referer,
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
            referer=referer,
        )
        contenido = resp_pdf.content
        if not contenido:
            msg = "El PDF descargado desde el PJN está vacío."
            raise SolicitudIncompletaPJN(msg)

        nombre = _extraer_nombre_pdf(resp_pdf.headers, pjn_id_exp, pjn_id_act)
        return contenido, nombre, remaining
