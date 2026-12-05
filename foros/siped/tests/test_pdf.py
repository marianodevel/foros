"""Pruebas de la compresión de PDF con Ghostscript."""

from __future__ import annotations

import subprocess
from io import BytesIO
from unittest.mock import Mock
from unittest.mock import patch

import pytest
from pypdf import PdfWriter

from foros.siped import pdf

pytestmark = pytest.mark.django_db


def _pdf_minimo(paginas: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(paginas):
        writer.add_blank_page(width=200, height=200)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _resultado_gs(salida: bytes, returncode: int = 0) -> Mock:
    return Mock(returncode=returncode, stdout=salida, stderr=b"")


class TestComprimirPdf:
    def test_comprime_cuando_ghostscript_devuelve_un_pdf_mas_chico(self) -> None:
        original = _pdf_minimo(paginas=5)
        comprimido = b"%PDF-1.5\n" + b"z" * 20
        resultado = _resultado_gs(comprimido)

        with patch("foros.siped.pdf.subprocess.run", return_value=resultado) as run:
            assert pdf.comprimir_pdf(original) == comprimido

        comando = run.call_args.args[0]
        assert "-dPDFSETTINGS=/ebook" in comando
        assert run.call_args.kwargs["input"] == original

    def test_conserva_el_original_si_ghostscript_falla(self) -> None:
        original = _pdf_minimo()
        resultado = _resultado_gs(b"", returncode=1)

        with patch("foros.siped.pdf.subprocess.run", return_value=resultado):
            assert pdf.comprimir_pdf(original) == original

    def test_conserva_el_original_si_la_salida_no_es_un_pdf(self) -> None:
        original = _pdf_minimo()
        resultado = _resultado_gs(b"<html>error</html>")

        with patch("foros.siped.pdf.subprocess.run", return_value=resultado):
            assert pdf.comprimir_pdf(original) == original

    def test_conserva_el_original_si_no_reduce_el_tamano(self) -> None:
        original = _pdf_minimo()
        resultado = _resultado_gs(b"%PDF-1.5\n" + b"z" * len(original))

        with patch("foros.siped.pdf.subprocess.run", return_value=resultado):
            assert pdf.comprimir_pdf(original) == original

    def test_conserva_el_original_si_ghostscript_agota_el_tiempo(self) -> None:
        original = _pdf_minimo()

        with patch(
            "foros.siped.pdf.subprocess.run",
            side_effect=subprocess.TimeoutExpired("gs", 180),
        ):
            assert pdf.comprimir_pdf(original) == original

    def test_no_procesa_una_entrada_que_no_es_pdf(self) -> None:
        original = b"<html>login</html>"

        with patch("foros.siped.pdf.subprocess.run") as run:
            assert pdf.comprimir_pdf(original) == original

        run.assert_not_called()
