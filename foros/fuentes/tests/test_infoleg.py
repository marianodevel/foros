from __future__ import annotations

import csv
import io
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from foros.fuentes.adapters import infoleg
from foros.fuentes.models import Documento
from foros.fuentes.tasks import actualizar_infoleg

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"

ENCABEZADO = [
    "id_norma",
    "tipo_norma",
    "numero_norma",
    "organismo_origen",
    "fecha_sancion",
    "fecha_boletin",
    "titulo_resumido",
    "titulo_sumario",
    "texto_resumido",
    "texto_original",
    "texto_actualizado",
]


def _generar_csv(filas: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=ENCABEZADO)
    writer.writeheader()
    for fila in filas:
        writer.writerow(fila)
    return buf.getvalue()


def _fila_ejemplo(**overrides: str) -> dict[str, str]:
    base = {
        "id_norma": "24240",
        "tipo_norma": "Ley",
        "numero_norma": "24240",
        "organismo_origen": "HONORABLE CONGRESO DE LA NACION",
        "fecha_sancion": "1993-09-22",
        "fecha_boletin": "1993-10-15",
        "titulo_resumido": "Defensa del Consumidor",
        "titulo_sumario": "Régimen legal",
        "texto_resumido": "Normas de protección y defensa de los consumidores.",
        "texto_original": "https://www.infoleg.gob.ar/original",
        "texto_actualizado": "https://www.infoleg.gob.ar/actualizado",
    }
    base.update(overrides)
    return base


def test_importar_csv_y_reimportar_es_idempotente(tmp_path: Path) -> None:
    archivo = tmp_path / "infoleg.csv"
    archivo.write_text(_generar_csv([_fila_ejemplo()]), encoding="utf-8-sig")

    total = infoleg.importar(archivo)
    assert total == 1
    assert Documento.objects.count() == 1

    doc = Documento.objects.get(fuente="infoleg", id_externo="24240")
    assert doc.tipo == "Ley"
    assert doc.titulo == "Ley 24240 - Defensa del Consumidor - Régimen legal"
    assert doc.fecha == date(1993, 9, 22)
    assert doc.url == "https://www.infoleg.gob.ar/actualizado"

    # Reimportar con un resumen actualizado no debe duplicar.
    archivo.write_text(
        _generar_csv(
            [
                _fila_ejemplo(texto_resumido="Resumen actualizado."),
                _fila_ejemplo(id_norma="", titulo_resumido="Sin ID"),
            ],
        ),
        encoding="utf-8-sig",
    )
    total_reimport = infoleg.importar(archivo)
    assert total_reimport == 1
    assert Documento.objects.count() == 1
    doc.refresh_from_db()
    assert doc.resumen == "Resumen actualizado."


def test_importar_zip_con_csv(tmp_path: Path) -> None:
    zip_path = tmp_path / "infoleg.zip"
    contenido = _generar_csv(
        [
            _fila_ejemplo(id_norma="100", numero_norma="100"),
            _fila_ejemplo(
                id_norma="100",
                numero_norma="100",
                texto_resumido="Última versión en mismo lote",
            ),
            _fila_ejemplo(id_norma="101", numero_norma="101"),
        ],
    )
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("base-infoleg.csv", contenido.encode("utf-8-sig"))

    total = infoleg.importar(zip_path)
    assert total == 2  # noqa: PLR2004
    assert Documento.objects.count() == 2  # noqa: PLR2004
    assert (
        Documento.objects.get(id_externo="100").resumen
        == "Última versión en mismo lote"
    )


def test_importar_columnas_faltantes_lanza_error(tmp_path: Path) -> None:
    archivo = tmp_path / "malo.csv"
    archivo.write_text("id_norma,tipo_norma\n1,Ley\n", encoding="utf-8")

    with pytest.raises(ValueError, match="columnas"):
        infoleg.importar(archivo)


def test_importar_zip_sin_csv_lanza_error(tmp_path: Path) -> None:
    zip_path = tmp_path / "vacio.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("leeme.txt", b"sin csv")

    with pytest.raises(ValueError, match="CSV"):
        infoleg.importar(zip_path)


def test_tarea_actualizar_infoleg_requiere_url(settings) -> None:
    settings.INFOLEG_ZIP_URL = ""
    with pytest.raises(ValueError, match="INFOLEG_ZIP_URL"):
        actualizar_infoleg()


def test_tarea_actualizar_infoleg_descarga_e_importa(
    settings,
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings.INFOLEG_ZIP_URL = "https://datos.jus.gob.ar/fake-infoleg.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("infoleg.csv", _generar_csv([_fila_ejemplo()]).encode("utf-8-sig"))
    zip_bytes = buf.getvalue()

    respuesta = MagicMock()
    respuesta.raise_for_status.return_value = None
    respuesta.iter_content.return_value = [zip_bytes]
    respuesta.__enter__.return_value = respuesta
    respuesta.__exit__.return_value = False

    get_mock = MagicMock(return_value=respuesta)
    monkeypatch.setattr("foros.fuentes.tasks.requests.get", get_mock)

    total = actualizar_infoleg()
    assert total == 1
    assert Documento.objects.filter(fuente="infoleg", id_externo="24240").exists()
    get_mock.assert_called_once()


def test_command_importar_infoleg(tmp_path: Path) -> None:
    archivo = tmp_path / "cmd.csv"
    archivo.write_text(_generar_csv([_fila_ejemplo()]), encoding="utf-8-sig")

    salida = io.StringIO()
    call_command("importar_infoleg", str(archivo), stdout=salida)
    assert "Normas procesadas: 1" in salida.getvalue()
    assert Documento.objects.count() == 1

    with pytest.raises(CommandError, match="No existe"):
        call_command("importar_infoleg", str(tmp_path / "no-existe.csv"))


def test_importar_fixture_real_infoleg_17_columnas() -> None:
    fixture = FIXTURES_DIR / "infoleg_muestreo.csv"

    assert infoleg.importar(fixture) == 3  # noqa: PLR2004
    assert Documento.objects.filter(fuente="infoleg").count() == 3  # noqa: PLR2004

    doc = Documento.objects.get(fuente="infoleg", id_externo="374675")
    assert doc.tipo == "Resolución"
    assert doc.fecha == date(2022, 11, 3)
    assert doc.url == (
        "http://servicios.infoleg.gob.ar/infolegInternet/anexos/"
        "370000-374999/374675/norma.htm"
    )

    # Reimportar no duplica
    assert infoleg.importar(fixture) == 3  # noqa: PLR2004
    assert Documento.objects.filter(fuente="infoleg").count() == 3  # noqa: PLR2004
