"""Búsqueda en vivo en ediciones digitalizadas del Boletín Oficial de Santa Cruz.

Parsea el buscador HTML Joomla/K2 de ``boletinoficial.santacruz.gob.ar``:
  - Búsqueda: ``GET /resultados-de-busqueda/search?searchword={q}&categories=...``
  - Detalle: ``GET /{ruta}`` (RF7)

Uso local / no productivo.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from http import HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado

if TYPE_CHECKING:
    from bs4 import Tag

_HEADERS = {"User-Agent": "fuentes-juridicas/1.0"}
_CATEGORIAS_DIGITAL = (
    "155,159,162,171,156,157,158,160,161,163,164,165,166,167,168,169,170,"
    "172,173,174,175,176,178,179"
)
_POR_PAGINA = 10
_MAX_PAGINAS = 3
_MAX_TITULO_LEN = 220

_MESES_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_RE_ESPACIOS = re.compile(r"\s+")
_RE_FECHA_ES = re.compile(r"\b(\d{1,2})\s+(?:de\s+)?([a-z]+)\s+(?:de\s+)?(\d{4})\b")
_RE_BOLETIN = re.compile(r"\bBO\s*\d+\b", re.IGNORECASE)
_RE_RUTA_SEGURA = re.compile(r"^[A-Za-z0-9/_-]+$")


def _norm(texto: str | None) -> str:
    return _RE_ESPACIOS.sub(" ", (texto or "")).strip()


def _quitar_tildes(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normalizado if not unicodedata.combining(c))


def _fecha_es(texto: str) -> date | None:
    if not texto:
        return None
    limpio = _quitar_tildes(texto).lower()
    match = _RE_FECHA_ES.search(limpio)
    if not match:
        return None
    dia = int(match.group(1))
    mes = _MESES_ES.get(match.group(2))
    anio = int(match.group(3))
    if not mes:
        return None
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def _validar_ruta(id_externo: str) -> str:
    ruta = (id_externo or "").strip().strip("/")
    if not ruta or ".." in ruta or "//" in ruta:
        return ""
    if not _RE_RUTA_SEGURA.fullmatch(ruta):
        return ""
    return ruta


def _parsear_encabezado(texto: str) -> tuple[str, date | None, str]:
    partes = [_norm(p) for p in (texto or "").split("/") if _norm(p)]
    seccion = partes[0] if partes else ""
    fecha = None
    boletin = ""
    for parte in partes[1:]:
        if fecha is None:
            fecha = _fecha_es(parte)
        if not boletin:
            match = _RE_BOLETIN.search(parte)
            if match:
                boletin = _norm(match.group(0)).upper()
    return seccion, fecha, boletin


def _combinar_titulo(titulo_norma: str, resumen: str) -> str:
    if titulo_norma and resumen:
        combinado = f"{titulo_norma} - {resumen}"
    else:
        combinado = titulo_norma or resumen
    if len(combinado) > _MAX_TITULO_LEN:
        return combinado[: _MAX_TITULO_LEN - 1].rstrip() + "…"
    return combinado


def _parsear_item_busqueda(base: str, item: Tag) -> Resultado | None:
    enlace = item.find("a", href=True)
    if not enlace:
        return None
    ruta = _validar_ruta(str(enlace.get("href") or ""))
    if not ruta:
        return None

    span_header = item.select_one(".catItemHeader span")
    seccion, fecha, boletin = _parsear_encabezado(
        span_header.get_text(" ", strip=True) if span_header else "",
    )
    titulo_el = item.select_one("h3.catItemTitle")
    intro_el = item.select_one(".catItemIntroText")
    titulo_norma = _norm(titulo_el.get_text(" ", strip=True)) if titulo_el else ""
    resumen = _norm(intro_el.get_text(" ", strip=True)) if intro_el else ""

    datos: dict[str, str] = {}
    if seccion:
        datos["seccion"] = seccion
    if boletin:
        datos["boletin"] = boletin

    return Resultado(
        id_externo=ruta[:200],
        tipo=seccion[:100],
        titulo=_combinar_titulo(titulo_norma, resumen),
        resumen=resumen,
        organismo="Boletín Oficial de Santa Cruz",
        fecha=fecha,
        url=f"{base}/{ruta}",
        texto="",
        datos=datos,
    )


def _extraer_texto_articulo(soup: BeautifulSoup) -> str:
    contenedor = soup.select_one(".itemFullText") or soup.select_one(".itemBody")
    if contenedor is None:
        return ""
    parrafos = [
        _norm(p.get_text(" ", strip=True))
        for p in contenedor.find_all(["p", "li"])
        if _norm(p.get_text(" ", strip=True))
    ]
    if parrafos:
        return "\n\n".join(parrafos)
    return _norm(contenedor.get_text("\n", strip=True))


def _extraer_pdf_url(base: str, soup: BeautifulSoup) -> str:
    raiz = soup.find(id="t3-content") or soup
    enlace = raiz.find("a", href=lambda h: isinstance(h, str) and ".pdf" in h.lower())
    if not enlace:
        return ""
    return urljoin(f"{base}/", str(enlace.get("href") or "").strip())


def _buscar_pagina(
    base: str,
    q: str,
    start: int,
) -> tuple[list[Resultado], int]:
    params: dict[str, str | int] = {
        "searchword": q,
        "categories": _CATEGORIAS_DIGITAL,
        "Itemid": "808",
    }
    if start > 0:
        params["start"] = start
    r = requests.get(
        f"{base}/resultados-de-busqueda/search",
        params=params,
        headers=_HEADERS,
        timeout=15,
    )
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    items = soup.select(".catItemView")
    return [
        res
        for item in items
        if (res := _parsear_item_busqueda(base, item)) is not None
    ], len(items)


class BoletinOficialSantaCruzAdapter(Adaptador):
    clave = "bo_sc"
    BASE_URL = "https://boletinoficial.santacruz.gob.ar"

    def _base_url(self) -> str:
        base = getattr(settings, "BO_SC_BASE_URL", self.BASE_URL)
        return (base or self.BASE_URL).rstrip("/")

    def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
        base = self._base_url()
        resultados: list[Resultado] = []
        vistos: set[str] = set()
        try:
            for pagina in range(_MAX_PAGINAS):
                if len(resultados) >= limite:
                    break
                items_pagina, total_crudo = _buscar_pagina(
                    base,
                    q,
                    pagina * _POR_PAGINA,
                )
                if not total_crudo:
                    break
                nuevos = [r for r in items_pagina if r.id_externo not in vistos]
                if not nuevos:
                    break
                for res in nuevos:
                    vistos.add(res.id_externo)
                    resultados.append(res)
                    if len(resultados) >= limite:
                        break
                if total_crudo < _POR_PAGINA:
                    break
        except (requests.RequestException, ValueError, TypeError) as exc:
            msg = f"Boletín Oficial de Santa Cruz no disponible: {exc}"
            raise FuenteError(msg) from exc
        else:
            return resultados

    def obtener(self, id_externo: str) -> Resultado | None:
        ruta = _validar_ruta(id_externo)
        if not ruta:
            return None
        base = self._base_url()
        url = f"{base}/{ruta}"
        try:
            r = requests.get(url, headers=_HEADERS, timeout=20)
            if r.status_code == HTTPStatus.NOT_FOUND:
                return None
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            texto = _extraer_texto_articulo(soup)
            if not texto:
                return None
            titulo_el = soup.select_one("h2.itemTitle")
            intro_el = soup.select_one(".itemIntroText")
            header_el = soup.select_one(".itemHeader")
            seccion, fecha, boletin = _parsear_encabezado(
                header_el.get_text(" ", strip=True) if header_el else "",
            )
            titulo_norma = (
                _norm(titulo_el.get_text(" ", strip=True)) if titulo_el else ""
            )
            resumen = _norm(intro_el.get_text(" ", strip=True)) if intro_el else ""
            datos: dict[str, str] = {}
            if seccion:
                datos["seccion"] = seccion
            if boletin:
                datos["boletin"] = boletin
            pdf_url = _extraer_pdf_url(base, soup)
            if pdf_url:
                datos["pdf_url"] = pdf_url
            return Resultado(
                id_externo=ruta[:200],
                tipo=seccion[:100],
                titulo=_combinar_titulo(titulo_norma, resumen),
                resumen=resumen,
                organismo="Boletín Oficial de Santa Cruz",
                fecha=fecha,
                url=url,
                texto=texto,
                datos=datos,
            )
        except (requests.RequestException, ValueError, TypeError) as exc:
            msg = f"Boletín Oficial de Santa Cruz no disponible: {exc}"
            raise FuenteError(msg) from exc
