from __future__ import annotations

import io
import zipfile
from datetime import date
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework.test import APIClient

from foros.fuentes.adapters import datos_jus
from foros.fuentes.models import Documento
from foros.fuentes.tasks import actualizar_datos_jus

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"
FIXTURE_CSV = FIXTURES_DIR / "datos_jus_provincial.csv"


def test_importar_fixture_real_y_idempotencia() -> None:
    assert datos_jus.importar(FIXTURE_CSV) == 3  # noqa: PLR2004
    assert Documento.objects.filter(fuente="datos_jus").count() == 3  # noqa: PLR2004

    doc = Documento.objects.get(fuente="datos_jus", id_externo="LPZ0000000")
    assert doc.tipo == "Constitución Provincial"
    assert doc.organismo == "Santa Cruz"
    assert doc.fecha == date(1998, 11, 27)
    assert doc.url == "https://www.saij.gob.ar/LPZ0000000"
    assert doc.datos["provincia_id"] == "78"
    assert doc.datos["estado_vigencia"] == "Vigente, de alcance general"

    ley = Documento.objects.get(fuente="datos_jus", id_externo="LPZ0000010")
    assert ley.titulo.startswith("Ley 10 -")
    assert "Subvención al precio del pan y la harina" in ley.resumen

    # Reimportar actualiza sin duplicar
    assert datos_jus.importar(FIXTURE_CSV) == 3  # noqa: PLR2004
    assert Documento.objects.filter(fuente="datos_jus").count() == 3  # noqa: PLR2004


def test_importar_filtrado_por_provincia() -> None:
    total = datos_jus.importar(FIXTURE_CSV, provincia="santa cruz")
    assert total == 2  # noqa: PLR2004
    ids = set(
        Documento.objects.filter(fuente="datos_jus").values_list(
            "id_externo",
            flat=True,
        ),
    )
    assert ids == {"LPZ0000000", "LPZ0000010"}


def test_importar_zip_y_errores(tmp_path: Path) -> None:
    zip_path = tmp_path / "provincial.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr(
            "base-saij-normativa-provincial.csv",
            FIXTURE_CSV.read_bytes(),
        )
    assert datos_jus.importar(zip_path) == 3  # noqa: PLR2004

    malo = tmp_path / "malo.csv"
    malo.write_text("provincia_nombre,tipo_norma\nSanta Cruz,Ley\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columnas"):
        datos_jus.importar(malo)

    vacio = tmp_path / "vacio.zip"
    with zipfile.ZipFile(vacio, "w") as z:
        z.writestr("leeme.txt", b"sin csv")
    with pytest.raises(ValueError, match="CSV"):
        datos_jus.importar(vacio)


def test_busqueda_local_datos_jus_sin_salir_a_terceros(user) -> None:
    datos_jus.importar(FIXTURE_CSV)
    api_client = APIClient()
    api_client.force_authenticate(user)

    resp = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "constitucion", "fuente": "datos_jus"},
    )
    assert resp.status_code == HTTPStatus.OK
    resultados = resp.json()["resultados"]
    assert len(resultados) == 2  # noqa: PLR2004
    assert all(r["fuente"] == "datos_jus" for r in resultados)


def test_tarea_actualizar_datos_jus(settings, monkeypatch) -> None:
    settings.DATOS_JUS_CSV_URL = ""
    with pytest.raises(ValueError, match="DATOS_JUS_CSV_URL"):
        actualizar_datos_jus()

    settings.DATOS_JUS_CSV_URL = "https://datos.jus.gob.ar/fake-provincial.csv"
    respuesta = MagicMock()
    respuesta.raise_for_status.return_value = None
    respuesta.iter_content.return_value = [FIXTURE_CSV.read_bytes()]
    respuesta.__enter__.return_value = respuesta
    respuesta.__exit__.return_value = False
    get_mock = MagicMock(return_value=respuesta)
    monkeypatch.setattr("foros.fuentes.tasks.requests.get", get_mock)

    assert actualizar_datos_jus() == 3  # noqa: PLR2004
    get_mock.assert_called_once()


def test_command_importar_datos_jus(tmp_path: Path) -> None:
    salida = io.StringIO()
    call_command(
        "importar_datos_jus",
        str(FIXTURE_CSV),
        "--provincia",
        "Santa Cruz",
        stdout=salida,
    )
    assert "Normas provinciales procesadas: 2" in salida.getvalue()
    assert Documento.objects.filter(fuente="datos_jus").count() == 2  # noqa: PLR2004

    with pytest.raises(CommandError, match="No existe"):
        call_command("importar_datos_jus", str(tmp_path / "no-existe.csv"))
