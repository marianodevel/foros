"""Buscador público de jurisprudencia del TSJ de Santa Cruz.

Interfaz NO documentada, operada por Inteligencia Legal y relevada desde el
navegador el 2026-12-27 (ver ``foros/fuentes/docs/tsj_sc.md``).
Puede cambiar sin aviso. Pedir autorización al TSJ antes de producción.

Nota sobre RF7: ``texto_completo`` ya llega incluido en la respuesta de
``/hybridSearch`` y el portal no expone un endpoint de detalle separado, por lo
que ``obtener(id_externo)`` devuelve ``None``.
"""

from __future__ import annotations

from datetime import date

import requests
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado

PORTAL = "https://jurisprudencia.jussantacruz.gob.ar/"
SEARCH_IN_VALIDOS = ("objetos", "doctrinas")


def _fecha(valor: str | None) -> date | None:
    try:
        return date.fromisoformat((valor or "")[:10])
    except ValueError:
        return None


def _url_pdf(api_url: str, fallo_id: str) -> str:
    base = api_url.rstrip("/").rsplit("/", 1)[0]
    return f"{base}/pdf/{fallo_id}"


def _resultado(item: dict, api_url: str) -> Resultado:
    m = item["metadata"]
    fallo_id = str(item["fallo_id"])
    has_pdf = bool(item.get("has_pdf"))
    pdf_url = _url_pdf(api_url, fallo_id) if has_pdf else ""
    return Resultado(
        id_externo=fallo_id,
        tipo=m.get("materia") or "",
        titulo=m.get("caratula") or "",
        resumen=item.get("objeto_texto") or item.get("matched_texto") or "",
        texto=item.get("texto_completo") or "",
        organismo=m.get("tribunal") or "",
        fecha=_fecha(m.get("fecha")),
        url=pdf_url or PORTAL,
        datos={
            "expediente": m.get("expediente"),
            "tomo_reg_folio": m.get("tomo_reg_folio"),
            "voces": m.get("voces"),
            "protocolo": m.get("protocolo"),
            "has_pdf": has_pdf,
            "pdf_url": pdf_url,
        },
    )


class TsjSantaCruzAdapter(Adaptador):
    clave = "tsj_sc"
    URL = "https://api.tsj-sc.inteligencialegal.com.ar/hybridSearch"

    def buscar(
        self,
        q: str,
        limite: int = 20,
        *,
        search_in: str = "objetos",
    ) -> list[Resultado]:
        if search_in not in SEARCH_IN_VALIDOS:
            msg = f"search_in inválido: {search_in!r}"
            raise ValueError(msg)
        cuerpo = {
            "query": q,
            "search_in": search_in,
            "tomo_reg_folio": None,
            "caratula": None,
            "expediente": None,
            "fecha_desde": None,
            "fecha_hasta": None,
            "genero": False,
            "limit": limite,
            "materias": [],
            "tribunales": [],
        }
        url = getattr(settings, "TSJ_SC_API_URL", self.URL) or self.URL
        try:
            r = requests.post(
                url,
                json=cuerpo,
                headers={"User-Agent": "fuentes-juridicas/1.0"},
                timeout=30,
            )
            r.raise_for_status()
            return [_resultado(i, url) for i in r.json()["results"][:limite]]
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            msg = f"TSJ Santa Cruz no disponible: {exc}"
            raise FuenteError(msg) from exc
