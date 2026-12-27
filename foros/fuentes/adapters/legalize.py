"""API REST oficial de Legalize (OpenAPI 3.1.0, v0.18.0).

Documentación: https://legalize.dev/api/docs
Especificación: https://legalize.dev/openapi.json
Soporta ``buscar(q, limite)`` y ``obtener(id_externo)`` (RF7).
Requiere ``LEGALIZE_API_KEY`` (Bearer token; plan gratis 2.000 llamadas/mes).
"""

from __future__ import annotations

from datetime import date
from http import HTTPStatus

import requests
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado


def _fecha(valor: str | None) -> date | None:
    try:
        return date.fromisoformat((valor or "")[:10])
    except ValueError:
        return None


def _url_http(valor: object) -> str:
    texto = str(valor or "").strip()
    if texto.startswith(("http://", "https://")):
        return texto
    return ""


def _resultado_busqueda(item: dict, portal: str) -> Resultado:
    return Resultado(
        id_externo=str(item["id"]),
        tipo=item.get("law_type") or "",
        titulo=item.get("title") or item.get("short_title") or "",
        resumen=item.get("title_snippet") or item.get("short_title") or "",
        organismo=item.get("jurisdiction") or "",
        fecha=_fecha(item.get("publication_date")),
        url=portal,
        datos={
            "status": item.get("status"),
            "text_state": item.get("text_state"),
            "article_count": item.get("article_count"),
            "reform_count": item.get("reform_count"),
        },
    )


class LegalizeAdapter(Adaptador):
    clave = "legalize"
    BASE_URL = "https://legalize.dev/api/v1/ar"
    PORTAL = "https://legalize.dev/ar"

    def _base_url(self) -> str:
        base = getattr(settings, "LEGALIZE_API_BASE_URL", self.BASE_URL)
        return (base or self.BASE_URL).rstrip("/")

    def _headers(self) -> dict[str, str]:
        api_key = getattr(settings, "LEGALIZE_API_KEY", "").strip()
        if not api_key:
            msg = "Falta LEGALIZE_API_KEY"
            raise FuenteError(msg)
        return {
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "fuentes-juridicas/1.0",
        }

    def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
        headers = self._headers()
        base = self._base_url()
        try:
            r = requests.get(
                f"{base}/laws",
                params={"q": q, "per_page": min(limite, 25), "page": 1},
                headers=headers,
                timeout=15,
            )
            r.raise_for_status()
            items = r.json()["results"]
            return [_resultado_busqueda(i, self.PORTAL) for i in items[:limite]]
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            msg = f"Legalize no disponible: {exc}"
            raise FuenteError(msg) from exc

    def obtener(self, id_externo: str) -> Resultado | None:
        headers = self._headers()
        base = self._base_url()
        try:
            r = requests.get(
                f"{base}/laws/{id_externo}",
                headers=headers,
                timeout=20,
            )
            if r.status_code == HTTPStatus.NOT_FOUND:
                return None
            r.raise_for_status()
            data = r.json()
            url = (
                _url_http(data.get("source"))
                or _url_http(data.get("content_url"))
                or self.PORTAL
            )
            return Resultado(
                id_externo=str(data.get("id") or id_externo),
                tipo=data.get("law_type") or "",
                titulo=data.get("title") or data.get("short_title") or "",
                resumen=data.get("short_title") or "",
                organismo=data.get("department") or data.get("jurisdiction") or "",
                fecha=_fecha(data.get("publication_date")),
                url=url,
                texto=data.get("content_md") or "",
                datos={
                    "kind": data.get("kind"),
                    "warning": data.get("warning"),
                    "text_state": data.get("text_state"),
                    "content_url": data.get("content_url"),
                    "last_updated": data.get("last_updated"),
                    "status": data.get("status"),
                },
            )
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            msg = f"Legalize no disponible: {exc}"
            raise FuenteError(msg) from exc
