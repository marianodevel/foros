"""Consulta en vivo al portal público de SAIJ (sin API oficial documentada).

Endpoints observados:
  - Búsqueda: ``GET /busqueda?q={q}&o=0&p={limite}&f=Total&v=colapsada``
  - Detalle: ``GET /view-document?guid={uuid}``

Soporta ``buscar(q, limite)`` y ``obtener(id_externo)`` (RF7).
Uso local / no productivo.
"""

from __future__ import annotations

import json
import re
from datetime import date
from http import HTTPStatus
from typing import Any

import requests
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado

_MAX_LIMITE = 25
_MAX_RESUMEN_LEN = 500
_MAX_DESCRIPTORES = 10
_MIN_FECHA_ISO_LEN = 10

_RE_CIERRE_PARRAFO = re.compile(r"\[\[/p\]\]", re.IGNORECASE)
_RE_TAG_SAIJ = re.compile(r"\[\[[^\]]+\]\]")
_RE_ESPACIOS_HORIZ = re.compile(r"[ \t\r\f\v]+")
_RE_SALTOS_MULTIPLES = re.compile(r"\n{3,}")

_TIPOS_CONTENIDO = {
    "legislacion": "Legislación",
    "sumario": "Sumario",
    "jurisprudencia": "Fallo",
    "doctrina": "Doctrina",
    "dictamen": "Dictamen",
    "novedad": "Novedad",
}

_CAMPOS_TITULO = (
    "titulo",
    "titulo-norma",
    "titulo_norma",
    "titulo-doctrina",
    "titulo-articulo",
    "titulo_noticia",
    "titulo_1",
    "caratula",
)

_CAMPOS_RESUMEN = ("sintesis", "asunto", "sumario", "texto", "sobre")


def _limpiar_markup(valor: Any) -> str:
    if not isinstance(valor, str):
        return ""
    texto = _RE_CIERRE_PARRAFO.sub("\n\n", valor)
    texto = _RE_TAG_SAIJ.sub("", texto)
    lineas = [_RE_ESPACIOS_HORIZ.sub(" ", linea).strip() for linea in texto.split("\n")]
    texto = "\n".join(lineas)
    return _RE_SALTOS_MULTIPLES.sub("\n\n", texto).strip()


def _limpiar_linea(valor: Any) -> str:
    texto = _limpiar_markup(valor)
    return _RE_ESPACIOS_HORIZ.sub(" ", texto.replace("\n", " ")).strip()


def _fecha(valor: Any) -> date | None:
    if not isinstance(valor, str):
        return None
    candidato = valor.strip()
    if len(candidato) < _MIN_FECHA_ISO_LEN:
        return None
    prefijo = candidato[:_MIN_FECHA_ISO_LEN]
    try:
        return date.fromisoformat(prefijo)
    except ValueError:
        return None


def _valor_str(contenedor: dict[str, Any], clave: str) -> str:
    valor = contenedor.get(clave)
    return valor.strip() if isinstance(valor, str) else ""


def _url_documento(
    base: str,
    meta: dict[str, Any],
    content: dict[str, Any],
    uuid: str,
) -> str:
    friendly = meta.get("friendly-url")
    if isinstance(friendly, dict):
        desc = _valor_str(friendly, "description").strip("/")
        if desc and uuid:
            return f"{base}/{desc}/{uuid}"
    id_infojus = _valor_str(content, "id-infojus") or _valor_str(meta, "id-infojus")
    if id_infojus:
        return f"{base}/{id_infojus}"
    return f"{base}/"


def _tipo_documento(meta: dict[str, Any], content: dict[str, Any]) -> str:
    tipo_norma = content.get("tipo-norma")
    if isinstance(tipo_norma, dict):
        texto = _valor_str(tipo_norma, "texto")
        if texto:
            return texto
    subtipo = _valor_str(content, "subtipo")
    if subtipo:
        return subtipo
    tipo_fallo = _valor_str(content, "tipo-fallo")
    if tipo_fallo:
        return tipo_fallo.capitalize()
    content_type = _valor_str(meta, "document-content-type").lower()
    return _TIPOS_CONTENIDO.get(content_type, content_type.capitalize())


def _titulo_legislacion(content: dict[str, Any], tipo: str) -> str:
    asunto = _limpiar_linea(content.get("asunto"))
    if not asunto:
        return ""
    numero = content.get("numero")
    encabezado = f"{tipo} {numero}" if numero not in (None, "") else tipo
    encabezado = encabezado.strip()
    return f"{encabezado} - {asunto}" if encabezado else asunto


def _titulo_jurisprudencia(content: dict[str, Any]) -> str:
    actor = _limpiar_linea(content.get("actor"))
    demandado = _limpiar_linea(content.get("demandado"))
    sobre = _limpiar_linea(content.get("sobre"))
    if not (actor or demandado or sobre):
        return ""
    partes: list[str] = []
    if actor:
        partes.append(actor)
    if demandado:
        partes.append(f"c/ {demandado}")
    if sobre:
        partes.append(f"s/ {sobre}")
    return " ".join(partes)


def _titulo_documento(content: dict[str, Any], tipo: str) -> str:
    for campo in _CAMPOS_TITULO:
        valor = _limpiar_linea(content.get(campo))
        if valor:
            return valor
    titulo_leg = _titulo_legislacion(content, tipo)
    if titulo_leg:
        return titulo_leg
    return _titulo_jurisprudencia(content)


def _texto_de_dict(valor: Any, clave: str) -> str:
    return _limpiar_linea(valor.get(clave)) if isinstance(valor, dict) else ""


def _organismo_documento(content: dict[str, Any]) -> str:
    candidatos = (
        _limpiar_linea(content.get("tribunal")),
        _texto_de_dict(content.get("organismo-emisor"), "organismo"),
        _limpiar_linea(content.get("organismo")),
        _limpiar_linea(content.get("org_emisor")),
        _texto_de_dict(content.get("autor-doctrina"), "autor"),
        _texto_de_dict(content.get("jurisdiccion"), "descripcion"),
        _limpiar_linea(content.get("provincia")),
    )
    for candidato in candidatos:
        if candidato:
            return candidato
    return ""


def _resumen_documento(content: dict[str, Any]) -> str:
    for campo in _CAMPOS_RESUMEN:
        texto = _limpiar_markup(content.get(campo))
        if texto:
            if len(texto) > _MAX_RESUMEN_LEN:
                return texto[: _MAX_RESUMEN_LEN - 1].rstrip() + "…"
            return texto
    return ""


def _extraer_descriptores(content: dict[str, Any]) -> list[str]:
    contenedor = content.get("descriptores")
    if not isinstance(contenedor, dict):
        return []
    crudo = contenedor.get("descriptor")
    items = (
        crudo
        if isinstance(crudo, list)
        else [crudo]
        if isinstance(crudo, dict)
        else []
    )
    vistos: set[str] = set()
    salida: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        termino = (
            _texto_de_dict(item.get("elegido"), "termino")
            or _texto_de_dict(item.get("preferido"), "termino")
        )
        clave = termino.lower()
        if termino and clave not in vistos:
            vistos.add(clave)
            salida.append(termino)
            if len(salida) >= _MAX_DESCRIPTORES:
                break
    return salida


def _extraer_sumarios_relacionados(content: dict[str, Any]) -> list[str]:
    contenedor = content.get("sumarios-relacionados")
    if not isinstance(contenedor, dict):
        return []
    crudo = contenedor.get("sumario-relacionado")
    if isinstance(crudo, list):
        return [str(s).strip() for s in crudo if str(s).strip()]
    if isinstance(crudo, str) and crudo.strip():
        return [crudo.strip()]
    return []


def _extraer_texto_bloque(bloque: Any) -> list[str]:
    partes: list[str] = []
    if isinstance(bloque, str):
        texto = _limpiar_markup(bloque)
        if texto:
            partes.append(texto)
    elif isinstance(bloque, dict):
        for clave in ("texto", "resuelve"):
            texto = _limpiar_markup(bloque.get(clave))
            if texto:
                partes.append(texto)
    return partes


def _extraer_texto_articulos(articulo: Any) -> list[str]:
    items = (
        articulo
        if isinstance(articulo, list)
        else [articulo]
        if isinstance(articulo, dict)
        else []
    )
    partes: list[str] = []
    for item in items:
        if isinstance(item, dict):
            texto = _limpiar_markup(item.get("texto"))
            if texto:
                partes.append(texto)
    return partes


def _extraer_texto_segmentos(nodo: Any) -> list[str]:
    if isinstance(nodo, list):
        partes: list[str] = []
        for sub in nodo:
            partes.extend(_extraer_texto_segmentos(sub))
        return partes
    if not isinstance(nodo, dict):
        return []
    partes = []
    titulo = _limpiar_linea(nodo.get("titulo-particion"))
    if titulo:
        partes.append(titulo)
    partes.extend(_extraer_texto_articulos(nodo.get("articulo")))
    if "segmento" in nodo:
        partes.extend(_extraer_texto_segmentos(nodo["segmento"]))
    return partes


def _extraer_texto_completo(content: dict[str, Any]) -> str:
    partes: list[str] = []
    visto = _extraer_texto_bloque(content.get("visto"))
    if visto:
        partes.append("VISTO: " + "\n\n".join(visto))
    considerando = _extraer_texto_bloque(content.get("considerando"))
    if considerando:
        partes.append("CONSIDERANDO:\n\n" + "\n\n".join(considerando))
    partes.extend(_extraer_texto_segmentos(content.get("segmento")))
    partes.extend(_extraer_texto_articulos(content.get("articulo")))
    if partes:
        return "\n\n".join(partes)
    for campo in ("texto-completo", "texto", "sumario", "sintesis"):
        texto = _limpiar_markup(content.get(campo))
        if texto:
            return texto
    return ""


def _datos_extra(meta: dict[str, Any], content: dict[str, Any]) -> dict[str, Any]:
    crudo: dict[str, Any] = {
        "id_infojus": (
            _valor_str(content, "id-infojus") or _valor_str(meta, "id-infojus")
        ),
        "tipo_documento": _valor_str(meta, "document-content-type"),
        "jurisdiccion": _texto_de_dict(content.get("jurisdiccion"), "descripcion"),
        "provincia": _limpiar_linea(content.get("provincia")),
        "estado": _limpiar_linea(content.get("estado")),
        "numero": (
            str(content["numero"]).strip()
            if content.get("numero") not in (None, "")
            else ""
        ),
        "descriptores": _extraer_descriptores(content),
        "magistrados": _limpiar_linea(content.get("magistrados")),
        "sumarios_relacionados": _extraer_sumarios_relacionados(content),
        "publicacion": _limpiar_linea(content.get("publicacion")),
        "editorial": _limpiar_linea(content.get("editorial")),
        "fecha_publicacion": (
            str(content["fecha-publicacion"]).strip()
            if content.get("fecha-publicacion") not in (None, "")
            else ""
        ),
    }
    return {k: v for k, v in crudo.items() if v not in ("", None, [])}


def _construir_resultado(
    base: str,
    uuid: str,
    meta: dict[str, Any],
    content: dict[str, Any],
    *,
    con_texto: bool,
) -> Resultado:
    tipo = _tipo_documento(meta, content)
    fecha_raw = content.get("fecha") or content.get("fecha-publicacion")
    return Resultado(
        id_externo=uuid,
        tipo=tipo,
        titulo=_titulo_documento(content, tipo),
        resumen=_resumen_documento(content),
        organismo=_organismo_documento(content),
        fecha=_fecha(fecha_raw),
        url=_url_documento(base, meta, content, uuid),
        texto=_extraer_texto_completo(content) if con_texto else "",
        datos=_datos_extra(meta, content),
    )


def _parsear_item_busqueda(base: str, item: dict[str, Any]) -> Resultado | None:
    abstract_str = item.get("documentAbstract")
    if not isinstance(abstract_str, str) or not abstract_str.strip():
        return None
    doc = json.loads(abstract_str).get("document")
    if not isinstance(doc, dict):
        return None
    meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
    content = doc.get("content") if isinstance(doc.get("content"), dict) else {}
    uuid = str(item.get("uuid") or meta.get("uuid") or "").strip()
    if not uuid:
        return None
    return _construir_resultado(base, uuid, meta, content, con_texto=False)


class SaijAdapter(Adaptador):
    clave = "saij"
    BASE_URL = "https://www.saij.gob.ar"

    def _base_url(self) -> str:
        base = getattr(settings, "SAIJ_API_BASE_URL", self.BASE_URL)
        return (base or self.BASE_URL).rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": "fuentes-juridicas/1.0",
            "Accept": "application/json",
        }

    def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
        base = self._base_url()
        try:
            r = requests.get(
                f"{base}/busqueda",
                params={
                    "q": q,
                    "o": 0,
                    "p": min(limite, _MAX_LIMITE),
                    "f": "Total",
                    "v": "colapsada",
                },
                headers=self._headers(),
                timeout=15,
            )
            r.raise_for_status()
            items = r.json()["searchResults"].get("documentResultList", [])
            resultados: list[Resultado] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                resultado = _parsear_item_busqueda(base, item)
                if resultado is not None:
                    resultados.append(resultado)
                    if len(resultados) >= limite:
                        break
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            msg = f"SAIJ no disponible: {exc}"
            raise FuenteError(msg) from exc
        else:
            return resultados

    def obtener(self, id_externo: str) -> Resultado | None:
        base = self._base_url()
        try:
            r = requests.get(
                f"{base}/view-document",
                params={"guid": id_externo},
                headers=self._headers(),
                timeout=20,
            )
            if r.status_code == HTTPStatus.NOT_FOUND:
                return None
            r.raise_for_status()
            raw = r.json()
            data_str = raw.get("data")
            if not isinstance(data_str, str) or not data_str.strip():
                return None
            doc = json.loads(data_str).get("document")
            if not isinstance(doc, dict):
                return None
            meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
            content = doc.get("content") if isinstance(doc.get("content"), dict) else {}
            uuid = str(raw.get("guid") or meta.get("uuid") or id_externo).strip()
            return _construir_resultado(base, uuid, meta, content, con_texto=True)
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            msg = f"SAIJ no disponible: {exc}"
            raise FuenteError(msg) from exc
