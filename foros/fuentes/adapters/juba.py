"""Búsqueda en vivo en JUBA (Suprema Corte de Buenos Aires).

Interactúa con los formularios ASP.NET WebForms públicos de ``juba.scba.gov.ar``:
  - Búsqueda: ``GET`` + ``POST /Buscar.aspx`` (conservando campos ocultos).
  - Detalle: ``GET /VerTextoCompleto.aspx?idFallo={id}`` (RF7).

Uso local / no productivo.
"""

from __future__ import annotations

import re
from datetime import date
from http import HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import parse_qs
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado

if TYPE_CHECKING:
    from bs4 import Tag

_HEADERS = {"User-Agent": "fuentes-juridicas/1.0"}
_RE_FECHA_AR = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_RE_ESPACIOS = re.compile(r"\s+")
_RE_PREFIJO_FALLO = re.compile(r"^([A-Z0-9]+(?:\s+[A-Z0-9]{1,4})?)\s+\d+")
_MAX_VOCES_TITULO = 120
_MAX_RESUMEN_LEN = 1200


def _norm(texto: str | None) -> str:
    return _RE_ESPACIOS.sub(" ", (texto or "")).strip()


def _limpiar_voces(texto: str) -> str:
    partes = [_norm(p) for p in texto.split("|")]
    return " | ".join(p for p in partes if p)


def _fecha_ar(texto: str) -> date | None:
    match = _RE_FECHA_AR.search(texto or "")
    if not match:
        return None
    dia, mes, anio = (int(match.group(i)) for i in (1, 2, 3))
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def _extraer_id_fallo(bloque: Tag) -> str:
    enlace = bloque.find(
        "a",
        href=lambda h: isinstance(h, str) and "VerTextoCompleto.aspx" in h,
    )
    if not enlace:
        return ""
    href = enlace.get("href") or ""
    params = parse_qs(urlparse(str(href)).query)
    valores = params.get("idFallo") or params.get("idfallo") or []
    return valores[0].strip() if valores else ""


def _extraer_id_fallo_de_clave(id_externo: str) -> str:
    valor = (id_externo or "").strip()
    if ":" in valor:
        candidato = valor.rsplit(":", 1)[1].strip()
        return candidato if candidato.isdigit() else ""
    return valor if valor.isdigit() else ""


def _extraer_metadatos_pie(bloque: Tag) -> dict[str, str]:
    info: dict[str, str] = {}
    ultima_tr = None
    for tr in bloque.find_all("tr", recursive=False):
        if "filaRepeater" not in (tr.get("class") or []):
            ultima_tr = tr
    if ultima_tr is None:
        return info

    lineas = [
        _norm(linea)
        for linea in ultima_tr.get_text("\n", strip=True).split("\n")
        if _norm(linea)
    ]
    for linea in lineas:
        baja = linea.lower()
        if baja.startswith(("carátula:", "caratula:")):
            info["caratula"] = linea.split(":", 1)[1].strip()
        elif baja.startswith("magistrados votantes:"):
            info["magistrados"] = linea.split(":", 1)[1].strip()
        elif baja.startswith("tribunal origen:"):
            info["tribunal_origen"] = linea.split(":", 1)[1].strip()
        elif (
            "referencia_fallo" not in info
            and "ver el texto completo" not in baja
            and _RE_FECHA_AR.search(linea)
        ):
            info["referencia_fallo"] = linea
    return info


def _extraer_textos_sumario(bloque: Tag) -> tuple[str, str, str]:
    textos: list[str] = []
    observacion = ""
    for tr in bloque.find_all("tr", recursive=False):
        if "filaRepeater" not in (tr.get("class") or []):
            continue
        crudo = _norm(tr.get_text(" ", strip=True))
        if not crudo or crudo.lower() == "ver":
            continue
        if crudo.lower().startswith("obs. del sumario:"):
            observacion = crudo.split(":", 1)[1].strip()
            continue
        textos.append(crudo)

    voces = _limpiar_voces(textos[0]) if textos else ""
    resumen = "\n\n".join(textos[1:]) if len(textos) > 1 else ""
    if len(resumen) > _MAX_RESUMEN_LEN:
        resumen = resumen[: _MAX_RESUMEN_LEN - 1].rstrip() + "…"
    return voces, resumen, observacion


def _organismo_de_pie(pie: dict[str, str]) -> str:
    if pie.get("tribunal_origen"):
        return pie["tribunal_origen"]
    ref = pie.get("referencia_fallo", "")
    match = _RE_PREFIJO_FALLO.match(ref)
    if match:
        return match.group(1)
    return "SCBA - JUBA"


def _parsear_bloque(base: str, bloque: Tag) -> Resultado | None:
    grupo = bloque.find("div", class_="grupo-flex")
    materia = ""
    codigo_sumario = ""
    if grupo:
        h2 = grupo.find("h2")
        p = grupo.find("p")
        materia = _norm(h2.get_text(" ", strip=True)) if h2 else ""
        codigo_sumario = _norm(p.get_text(" ", strip=True)) if p else ""

    voces, resumen, observacion = _extraer_textos_sumario(bloque)
    pie = _extraer_metadatos_pie(bloque)
    id_fallo = _extraer_id_fallo(bloque)

    if not codigo_sumario and not id_fallo:
        return None

    id_externo = (
        f"{codigo_sumario}:{id_fallo}"
        if codigo_sumario and id_fallo
        else codigo_sumario or id_fallo
    )
    caratula = pie.get("caratula", "")
    if caratula:
        titulo = f"{codigo_sumario} - {caratula}" if codigo_sumario else caratula
    else:
        voces_cortas = voces[:_MAX_VOCES_TITULO]
        titulo = (
            f"{codigo_sumario} - {voces_cortas}" if codigo_sumario else voces_cortas
        )

    url = (
        f"{base}/VerTextoCompleto.aspx?idFallo={id_fallo}"
        if id_fallo
        else f"{base}/Buscar.aspx"
    )
    datos_crudos = {
        "codigo_sumario": codigo_sumario,
        "id_fallo": id_fallo,
        "materia": materia,
        "voces": voces,
        "caratula": caratula,
        "magistrados": pie.get("magistrados", ""),
        "tribunal_origen": pie.get("tribunal_origen", ""),
        "referencia_fallo": pie.get("referencia_fallo", ""),
        "observacion": observacion,
    }
    return Resultado(
        id_externo=id_externo[:200],
        tipo=materia.title() if materia else "Sumario",
        titulo=titulo,
        resumen=resumen,
        organismo=_organismo_de_pie(pie),
        fecha=_fecha_ar(pie.get("referencia_fallo", "")),
        url=url,
        texto="" if id_fallo else resumen,
        datos={k: v for k, v in datos_crudos.items() if v},
    )


def _span_text(soup: BeautifulSoup, element_id: str) -> str:
    el = soup.find(id=element_id)
    return _norm(el.get_text(" ", strip=True)) if el else ""


def _extraer_texto_fallo(soup: BeautifulSoup) -> str:
    panel = soup.find(id="cphMainContent_UpdatePanelRepeaterGeneral") or soup
    tabla_texto = None
    for tabla in panel.find_all("table"):
        if "TEXTO COMPLETO" in tabla.get_text(" ", strip=True).upper():
            tabla_texto = tabla
            break
    if tabla_texto is None:
        return ""

    omitir = {"imprimir", "descargar", "texto completo"}
    parrafos: list[str] = []
    for p in tabla_texto.find_all("p"):
        if p.find("p") is not None:
            continue
        texto = _norm(p.get_text(" ", strip=True))
        if not texto or texto.lower() in omitir:
            continue
        parrafos.append(texto)

    if not parrafos:
        texto = _norm(tabla_texto.get_text("\n", strip=True))
        for palabra in ("Imprimir", "Descargar", "TEXTO COMPLETO"):
            texto = texto.replace(palabra, "")
        return texto.strip()
    return "\n\n".join(parrafos)


class JubaAdapter(Adaptador):
    clave = "juba"
    BASE_URL = "https://juba.scba.gov.ar"

    def _base_url(self) -> str:
        base = getattr(settings, "JUBA_BASE_URL", self.BASE_URL)
        return (base or self.BASE_URL).rstrip("/")

    def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
        base = self._base_url()
        url = f"{base}/Buscar.aspx"
        try:
            sesion = requests.Session()
            sesion.headers.update(_HEADERS)
            r1 = sesion.get(url, timeout=15)
            r1.raise_for_status()
            soup_form = BeautifulSoup(r1.text, "html.parser")
            datos_form: dict[str, str] = {}
            for inp in soup_form.find_all("input"):
                name = inp.get("name")
                if name and inp.get("type") == "hidden":
                    datos_form[str(name)] = str(inp.get("value") or "")
            datos_form["ctl00$cphMainContent$txtExpresionBusquedaRapida"] = q
            datos_form["ctl00$cphMainContent$ddlMateria"] = "Todos"
            datos_form["ctl00$cphMainContent$btnUnicaBusqueda"] = "Buscar"

            r2 = sesion.post(url, data=datos_form, timeout=25)
            r2.raise_for_status()
            soup = BeautifulSoup(r2.text, "html.parser")
            spans = soup.select(
                'span[id^="cphMainContent_RepeaterDatosResultados_lblCantidad_"]',
            )
            resultados: list[Resultado] = []
            vistos: set[str] = set()
            for span in spans:
                bloque = span.find_parent(
                    "div",
                    id=lambda x: isinstance(x, str) and x.isdigit(),
                )
                if bloque is None:
                    continue
                res = _parsear_bloque(base, bloque)
                if res is not None and res.id_externo not in vistos:
                    vistos.add(res.id_externo)
                    resultados.append(res)
                    if len(resultados) >= limite:
                        break
        except (requests.RequestException, ValueError, TypeError) as exc:
            msg = f"JUBA no disponible: {exc}"
            raise FuenteError(msg) from exc
        else:
            return resultados

    def obtener(self, id_externo: str) -> Resultado | None:
        id_fallo = _extraer_id_fallo_de_clave(id_externo)
        if not id_fallo:
            return None
        base = self._base_url()
        url = f"{base}/VerTextoCompleto.aspx?idFallo={id_fallo}"
        try:
            r = requests.get(
                f"{base}/VerTextoCompleto.aspx",
                params={"idFallo": id_fallo},
                headers=_HEADERS,
                timeout=20,
            )
            if r.status_code == HTTPStatus.NOT_FOUND:
                return None
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            texto = _extraer_texto_fallo(soup)
            if not texto:
                return None
            materia = _span_text(soup, "lblMateria")
            tipo_fallo = _span_text(soup, "lblTipoDeFallo")
            tribunal_emisor = _span_text(soup, "lblTribunalEmisor")
            caratula = _span_text(soup, "lblCaratulaPublica")
            fecha_str = _span_text(soup, "lblFecha")
            datos_crudos = {
                "id_fallo": id_fallo,
                "materia": materia,
                "causa": _span_text(soup, "lblCausa"),
                "nro_registro": _span_text(soup, "lblNroregistroInterno"),
                "caratula": caratula,
                "magistrados": _span_text(soup, "lblmagistradosVotantes"),
                "tribunal_origen": _span_text(soup, "lblTribunalOrigen"),
            }
            return Resultado(
                id_externo=id_externo,
                tipo=tipo_fallo or (materia.title() if materia else "Fallo"),
                titulo=caratula or f"Fallo {id_fallo}",
                organismo=tribunal_emisor or "SCBA - JUBA",
                fecha=_fecha_ar(fecha_str),
                url=url,
                texto=texto,
                datos={k: v for k, v in datos_crudos.items() if v},
            )
        except (requests.RequestException, ValueError, TypeError) as exc:
            msg = f"JUBA no disponible: {exc}"
            raise FuenteError(msg) from exc
