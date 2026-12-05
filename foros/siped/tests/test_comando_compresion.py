"""Pruebas del comando que comprime los PDF ya almacenados."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from pypdf import PdfWriter

from foros.siped.models import DocumentoAdjunto
from foros.siped.models import Expediente

pytestmark = pytest.mark.django_db


def _pdf(paginas: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(paginas):
        writer.add_blank_page(width=200, height=200)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


PDF_ORIGINAL = _pdf(paginas=5)
PDF_COMPRIMIDO = _pdf(paginas=1)

COMANDO = "foros.siped.management.commands.comprimir_documentos.comprimir_pdf"


@pytest.fixture
def documento() -> DocumentoAdjunto:
    expediente = Expediente.objects.create(
        usuario_asignado="abogado",
        numero_expediente="123/2024",
        caratula="PEREZ C GOMEZ",
        link_detalle="https://intranet/detalle.php",
    )
    doc = DocumentoAdjunto(
        expediente=expediente,
        nombre_original="documento.pdf",
        es_consolidado=False,
    )
    doc.archivo.save("documento.pdf", ContentFile(PDF_ORIGINAL))
    return doc


class TestComandoComprimirDocumentos:
    def test_reemplaza_el_archivo_con_la_version_comprimida(
        self,
        documento: DocumentoAdjunto,
    ) -> None:
        with patch(COMANDO, return_value=PDF_COMPRIMIDO):
            call_command("comprimir_documentos")

        documento.refresh_from_db()
        assert documento.archivo.read() == PDF_COMPRIMIDO

    def test_dry_run_no_modifica_el_archivo(
        self,
        documento: DocumentoAdjunto,
    ) -> None:
        with patch(COMANDO, return_value=PDF_COMPRIMIDO):
            call_command("comprimir_documentos", "--dry-run")

        documento.refresh_from_db()
        assert documento.archivo.read() == PDF_ORIGINAL

    def test_conserva_el_archivo_si_no_se_reduce(
        self,
        documento: DocumentoAdjunto,
    ) -> None:
        with patch(COMANDO, return_value=PDF_ORIGINAL):
            call_command("comprimir_documentos")

        documento.refresh_from_db()
        assert documento.archivo.read() == PDF_ORIGINAL
