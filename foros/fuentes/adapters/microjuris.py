"""Búsqueda por feed RSS 2.0 público de Microjuris Al Día (WordPress).

Solo consume el contenido abierto expuesto en el RSS oficial; no realiza
scraping del sitio ni elude paywalls o controles de acceso.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado

if TYPE_CHECKING:
    from datetime import date

NS_CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
NS_CREATOR = "{http://purl.org/dc/elements/1.1/}creator"
NS_POST_ID = "{com-wordpress:feed-additions:1}post-id"


def _fecha(valor: str | None) -> date | None:
    if not valor:
        return None
    try:
        return parsedate_to_datetime(valor).date()
    except (TypeError, ValueError):
        return None


def _limpiar_html(texto: str | None) -> str:
    if not texto:
        return ""
    return BeautifulSoup(texto, "html.parser").get_text(" ", strip=True)


def _id_externo(item: ET.Element, link: str) -> str:
    post_id = (item.findtext(NS_POST_ID) or "").strip()
    if post_id:
        return post_id[:200]
    guid = (item.findtext("guid") or "").strip()
    return (guid or link)[:200]


def _resultado(item: ET.Element) -> Resultado | None:
    link = (item.findtext("link") or "").strip()
    id_ext = _id_externo(item, link)
    if not id_ext:
        return None
    categorias = [
        c.text.strip() for c in item.findall("category") if c.text and c.text.strip()
    ]
    autor = (item.findtext(NS_CREATOR) or "").strip()
    tipo = categorias[0] if categorias else ""
    return Resultado(
        id_externo=id_ext,
        tipo=tipo[:100],
        titulo=(item.findtext("title") or "").strip(),
        resumen=_limpiar_html(item.findtext("description")),
        texto=_limpiar_html(item.findtext(NS_CONTENT)),
        organismo=autor or "Microjuris Al Día",
        fecha=_fecha(item.findtext("pubDate")),
        url=link,
        datos={
            "categorias": categorias,
            "autor": autor,
        },
    )


class MicrojurisAdapter(Adaptador):
    clave = "microjuris"
    URL = "https://aldiaargentina.microjuris.com/"

    def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
        url = getattr(settings, "MICROJURIS_RSS_URL", self.URL) or self.URL
        try:
            r = requests.get(
                url,
                params={"s": q, "feed": "rss2"},
                headers={"User-Agent": "fuentes-juridicas/1.0"},
                timeout=20,
            )
            r.raise_for_status()
            raiz = ET.fromstring(r.content)  # noqa: S314
        except (requests.RequestException, ET.ParseError, ValueError, TypeError) as exc:
            msg = f"Microjuris Al Día no disponible: {exc}"
            raise FuenteError(msg) from exc

        resultados: list[Resultado] = []
        for item in raiz.findall("./channel/item"):
            res = _resultado(item)
            if res is not None:
                resultados.append(res)
            if len(resultados) >= limite:
                break
        return resultados
