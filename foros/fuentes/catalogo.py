"""Registro de TODAS las fuentes de acceso público (y freemium).

Sumar una fuente es agregar una entrada. El modo dice qué puede hacer el sistema:
  INGESTA  se copia a la base local (hay descarga masiva)
  EN_VIVO  se consulta al momento (hay API documentada o verificada)
  ENLACE   solo se ofrece el enlace, hasta tener API, permiso o un adaptador
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Modo(StrEnum):
    INGESTA = "ingesta"
    EN_VIVO = "en_vivo"
    ENLACE = "enlace"


@dataclass(frozen=True)
class Fuente:
    clave: str
    nombre: str
    jurisdiccion: str
    modo: Modo
    url: str = ""
    nota: str = ""


_FUENTES = [
    Fuente(
        "infoleg",
        "InfoLEG",
        "Nación",
        Modo.INGESTA,
        "https://www.infoleg.gob.ar/",
    ),
    Fuente(
        "juridica",
        "Jurídica (consulta SAIJ)",
        "Nación",
        Modo.EN_VIVO,
        "https://juridica.ar/",
        "Privado, freemium. Requiere API key.",
    ),
    Fuente(
        "saij",
        "SAIJ",
        "Nación y provincias",
        Modo.EN_VIVO,
        "https://www.saij.gob.ar/",
        (
            "Búsqueda directa en SAIJ (legislación, jurisprudencia, sumarios y "
            "doctrina) con detalle completo bajo demanda."
        ),
    ),
    Fuente(
        "datos_jus",
        "Datos Abiertos de Justicia",
        "Nación",
        Modo.INGESTA,
        "https://datos.jus.gob.ar/",
        "Normativa provincial de SAIJ en CSV (CC BY 4.0, datos.jus.gob.ar).",
    ),
    Fuente(
        "legalize",
        "Legalize",
        "Nación",
        Modo.EN_VIVO,
        "https://legalize.dev/ar",
        "API REST OpenAPI 3.1.0 (plan gratis 2.000/mes). Requiere LEGALIZE_API_KEY.",
    ),
    Fuente(
        "csjn",
        "CSJN - Jurisprudencia",
        "Nación",
        Modo.ENLACE,
        "https://sjconsulta.csjn.gov.ar/",
        "Sin API oficial. Sitio en mantenimiento (HTTP 503) al 27/12/2026.",
    ),
    Fuente(
        "datos_csjn",
        "CSJN - Datos abiertos",
        "Nación",
        Modo.ENLACE,
        "https://datos.csjn.gov.ar/",
        (
            "API CKAN v3 verificada (311 datasets), pero sin jurisprudencia ni "
            "normativa (solo presupuesto, personal, OVD, femicidios y BGD)."
        ),
    ),
    Fuente(
        "pjn",
        "PJN - Jurisprudencia",
        "Nación y federal",
        Modo.ENLACE,
        "https://sj.pjn.gov.ar/",
        "Tiene captcha: consulta manual.",
    ),
    Fuente(
        "bora",
        "Boletín Oficial de la República",
        "Nación",
        Modo.ENLACE,
        "https://www.boletinoficial.gob.ar/",
        (
            "Sin API pública; buscador detrás de protección anti-bot F5 BIG-IP "
            "y robots.txt bloquea Segunda Sección. Normativa vía infoleg."
        ),
    ),
    Fuente(
        "juba",
        "JUBA (SCBA)",
        "Buenos Aires",
        Modo.EN_VIVO,
        "https://juba.scba.gov.ar/",
        (
            "Búsqueda en sumarios de JUBA (SCBA) con texto completo del fallo "
            "bajo demanda."
        ),
    ),
    Fuente(
        "tsj_sc",
        "TSJ Santa Cruz - Jurisprudencia",
        "Santa Cruz",
        Modo.EN_VIVO,
        "https://jurisprudencia.jussantacruz.gob.ar/",
        (
            "Búsqueda híbrida de jurisprudencia del TSJ Santa Cruz (hechos, "
            "doctrinas y enlace directo a PDF)."
        ),
    ),
    Fuente(
        "bo_sc",
        "Boletín Oficial de Santa Cruz",
        "Santa Cruz",
        Modo.EN_VIVO,
        "https://boletinoficial.santacruz.gob.ar/",
        (
            "Búsqueda en ediciones digitalizadas del Boletín Oficial de Santa Cruz "
            "(desde 2022) con texto completo bajo demanda."
        ),
    ),
    Fuente(
        "digesto_sc",
        "Digesto Jurídico de Santa Cruz",
        "Santa Cruz",
        Modo.ENLACE,
        "https://boletinoficial.santacruz.gob.ar/",
        (
            "Enlaza a www.digestosantacruz.gob.ar/leyes/ (DNS no resolvía al "
            "27/12/2026). Normativa provincial vía datos_jus."
        ),
    ),
    Fuente(
        "microjuris",
        "Microjuris - Al Día",
        "Nación",
        Modo.EN_VIVO,
        "https://aldiaargentina.microjuris.com/",
        (
            "Búsqueda vía feed RSS 2.0 público de Microjuris Al Día "
            "(solo contenido abierto)."
        ),
    ),
]

CATALOGO: dict[str, Fuente] = {f.clave: f for f in _FUENTES}
