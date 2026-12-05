"""Compresión de PDF para reducir el tamaño de los documentos de SIPED."""

from __future__ import annotations

import logging
import subprocess

logger = logging.getLogger(__name__)

# ``/ebook`` baja las imágenes a 150 dpi y recomprime fuentes y flujos; sobre
# documentos judiciales con mucho texto reduce el archivo a la mitad sin
# volver ilegible el contenido.
PRESET_GHOSTSCRIPT = "/ebook"
TIEMPO_MAXIMO_SEGUNDOS = 180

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
    """
    Comprime un PDF con Ghostscript.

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
