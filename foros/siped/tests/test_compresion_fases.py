"""Pruebas de compresión en las fases que descargan y consolidan PDF."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import Mock

import pytest
from pypdf import PdfWriter

from foros.siped.fases.descarga_publica import ejecutar_descarga_publica
from foros.siped.fases.sincronizacion_documentos import (
    ejecutar_sincronizacion_documentos,
)
from foros.siped.fases.sincronizacion_individual import (
    ejecutar_sincronizacion_individual,
)
from foros.siped.models import DocumentoAdjunto
from foros.siped.models import Expediente
from foros.siped.models import Movimiento

pytestmark = pytest.mark.django_db

URL_ESCRITO = "https://intranet/escrito.php"
URL_PDF = "https://intranet/pdf.php"


def _pdf(paginas: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(paginas):
        writer.add_blank_page(width=200, height=200)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


PDF_ORIGINAL = _pdf(paginas=2)
PDF_COMPRIMIDO = _pdf(paginas=1)


def _expediente(origen: str = "PRIVADO") -> Expediente:
    return Expediente.objects.create(
        usuario_asignado="abogado",
        numero_expediente="123/2024",
        caratula="PEREZ C GOMEZ",
        link_detalle="https://intranet/detalle.php",
        origen=origen,
    )


def _movimiento(expediente: Expediente) -> Movimiento:
    return Movimiento.objects.create(
        expediente=expediente,
        link_escrito=URL_ESCRITO,
        descripcion="ESCRITO CON PDF",
    )


def _parchear_scraper(monkeypatch, modulo: str) -> None:
    monkeypatch.setattr(
        f"foros.siped.fases.{modulo}.scraper_tasks.raspar_movimientos_de_expediente",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        f"foros.siped.fases.{modulo}.scraper_tasks.raspar_contenido_documento",
        lambda *args, **kwargs: {
            "url_pdf_principal": URL_PDF,
            "adjuntos": [],
        },
    )
    monkeypatch.setattr(
        f"foros.siped.fases.{modulo}.scraper_tasks.descargar_pdf_en_memoria",
        lambda *args, **kwargs: PDF_ORIGINAL,
    )
    monkeypatch.setattr(f"foros.siped.fases.{modulo}.time.sleep", lambda segundos: None)


def _parchear_compresion(monkeypatch, modulo: str) -> list[bytes]:
    llamadas: list[bytes] = []

    def comprimir(contenido: bytes) -> bytes:
        llamadas.append(contenido)
        return PDF_COMPRIMIDO

    monkeypatch.setattr(
        f"foros.siped.fases.{modulo}.comprimir_pdf",
        comprimir,
    )
    return llamadas


COMPRESIONES_ESPERADAS = 2


def _assert_documentos_comprimidos(
    expediente: Expediente,
    llamadas: list[bytes],
) -> None:
    individual = DocumentoAdjunto.objects.get(
        expediente=expediente,
        es_consolidado=False,
    )
    consolidado = DocumentoAdjunto.objects.get(
        expediente=expediente,
        es_consolidado=True,
    )
    assert individual.archivo.read() == PDF_COMPRIMIDO
    assert consolidado.archivo.read() == PDF_COMPRIMIDO
    assert len(llamadas) == COMPRESIONES_ESPERADAS


class TestCompresionEnFases:
    def test_sincronizacion_individual_guarda_pdf_comprimidos(
        self,
        monkeypatch,
    ) -> None:
        expediente = _expediente()
        _movimiento(expediente)
        modulo = "sincronizacion_individual"
        _parchear_scraper(monkeypatch, modulo)
        llamadas = _parchear_compresion(monkeypatch, modulo)

        ejecutar_sincronizacion_individual.__wrapped__(
            Mock(),
            expediente.numero_expediente,
            "abogado",
        )

        _assert_documentos_comprimidos(expediente, llamadas)

    def test_descarga_publica_guarda_pdf_comprimidos(self, monkeypatch) -> None:
        expediente = _expediente(origen="PUBLICO")
        _movimiento(expediente)
        modulo = "descarga_publica"
        _parchear_scraper(monkeypatch, modulo)
        llamadas = _parchear_compresion(monkeypatch, modulo)

        ejecutar_descarga_publica.__wrapped__(
            Mock(),
            expediente.link_detalle,
            "abogado",
        )

        _assert_documentos_comprimidos(expediente, llamadas)

    def test_sincronizacion_documentos_guarda_pdf_comprimidos(
        self,
        monkeypatch,
    ) -> None:
        expediente = _expediente()
        _movimiento(expediente)
        modulo = "sincronizacion_documentos"
        _parchear_scraper(monkeypatch, modulo)
        llamadas = _parchear_compresion(monkeypatch, modulo)

        ejecutar_sincronizacion_documentos.__wrapped__(Mock(), "abogado")

        _assert_documentos_comprimidos(expediente, llamadas)
