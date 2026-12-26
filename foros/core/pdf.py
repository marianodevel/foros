"""Utilidades compartidas de compresión, consolidación y nombrado de PDFs."""

from __future__ import annotations

import logging
import re
import subprocess
from io import BytesIO
from typing import TYPE_CHECKING

from pypdf import PdfReader
from pypdf import PdfWriter
from pypdf.errors import PdfReadError

if TYPE_CHECKING:
    from collections.abc import Iterable

logger = logging.getLogger(__name__)

# ``/ebook`` baja las imágenes a 150 dpi y recomprime fuentes y flujos; sobre
# documentos judiciales con mucho texto reduce el archivo sin volver ilegible
# el contenido.
PRESET_GHOSTSCRIPT = "/ebook"
TIEMPO_MAXIMO_SEGUNDOS = 180
_LARGO_MAX_CARATULA = 80
_LARGO_MAX_BASE_NOMBRE = 240
_SUFIJO_CONSOLIDADO = "_consolidado.pdf"
_RE_CARACTERES_INVALIDOS = re.compile(r'[\\/*?:"<>|]')

_COMANDO_GHOSTSCRIPT = (
    "gs",
    "-sDEVICE=pdfwrite",
    "-dCompatibilityLevel=1.5",
    f"-dPDFSETTINGS={PRESET_GHOSTSCRIPT}",
    "-dNOPAUSE",
    "-dQUIET",
    "-dBATCH",
    "-dSAFER",
    "-dAutoRotatePages=/None",
    "-sOutputFile=-",
    "-",
)


def comprimir_pdf(contenido: bytes) -> bytes:
    """Comprime un PDF con Ghostscript.

    Devuelve el original si la entrada no es un PDF o si Ghostscript falla,
    no devuelve un PDF válido o no logra reducirlo.
    """
    if not contenido.startswith(b"%PDF"):
        return contenido

    try:
        resultado = subprocess.run(  # noqa: S603 - comando fijo, sin entrada externa
            _COMANDO_GHOSTSCRIPT,
            input=contenido,
            capture_output=True,
            timeout=TIEMPO_MAXIMO_SEGUNDOS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.warning(
            "Ghostscript no está disponible o agotó el tiempo",
            exc_info=True,
        )
        return contenido

    comprimido = resultado.stdout
    if resultado.returncode != 0 or not comprimido.startswith(b"%PDF"):
        logger.warning(
            "Ghostscript no devolvió un PDF válido; se conserva el original: %s",
            resultado.stderr[-500:],
        )
        return contenido

    if len(comprimido) >= len(contenido):
        logger.info("La compresión no redujo el PDF; se conserva el original.")
        return contenido

    logger.info(
        "PDF comprimido de %d a %d bytes.",
        len(contenido),
        len(comprimido),
    )
    return comprimido


def consolidar_pdfs(pdfs: Iterable[bytes], *, comprimir: bool = True) -> bytes | None:
    """Une múltiples PDFs en orden usando ``pypdf``.

    Ignora entradas vacías o corruptas sin abortar el resto. Devuelve ``None``
    si no se pudo agregar ninguna página.
    """
    writer = PdfWriter()
    paginas_agregadas = 0

    for indice, contenido in enumerate(pdfs, start=1):
        if not contenido:
            logger.warning("Se omitió el PDF #%d porque está vacío.", indice)
            continue
        try:
            reader = PdfReader(BytesIO(contenido))
            for pagina in reader.pages:
                writer.add_page(pagina)
                paginas_agregadas += 1
        except (PdfReadError, ValueError, OSError, KeyError):
            logger.warning(
                "Se omitió el PDF #%d por error al leerlo.",
                indice,
                exc_info=True,
            )

    if paginas_agregadas == 0:
        return None

    salida = BytesIO()
    writer.write(salida)
    resultado = salida.getvalue()
    if comprimir:
        return comprimir_pdf(resultado)
    return resultado


def nombre_pdf_consolidado(clave: str, caratula: str = "") -> str:
    """Construye un nombre seguro para el PDF consolidado de un expediente."""
    clave_limpia = _RE_CARACTERES_INVALIDOS.sub("", (clave or "").replace("/", "-"))
    clave_limpia = clave_limpia.strip() or "expediente"
    caratula_limpia = _RE_CARACTERES_INVALIDOS.sub("", caratula or "")[
        :_LARGO_MAX_CARATULA
    ].strip()

    base = f"{clave_limpia} - {caratula_limpia}" if caratula_limpia else clave_limpia
    base = base[:_LARGO_MAX_BASE_NOMBRE].strip(" -") or "expediente"
    return f"{base}{_SUFIJO_CONSOLIDADO}"
