from __future__ import annotations

import json
from datetime import date
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.adapters.saij import SaijAdapter
from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"
TOTAL_TIPOS_FIXTURE = 4
LIMITE_CORTO = 2


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def _mock_response(payload: dict, status_code: int = HTTPStatus.OK) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.raise_for_status.return_value = None
    resp.json.return_value = payload
    return resp


def test_saij_buscar_parsea_tipos_y_respeta_limite(settings, monkeypatch) -> None:
    settings.SAIJ_API_BASE_URL = "https://mock.saij.test"
    payload = json.loads(
        (FIXTURES_DIR / "saij_busqueda.json").read_text(encoding="utf-8"),
    )
    get_mock = MagicMock(return_value=_mock_response(payload))
    monkeypatch.setattr("foros.fuentes.adapters.saij.requests.get", get_mock)

    resultados = SaijAdapter().buscar("consumidor", limite=10)
    assert len(resultados) == TOTAL_TIPOS_FIXTURE

    leg, sumario, fallo, doctrina = resultados

    assert leg.id_externo == "30602002-7000-005u-gcsr-senoiculoser"
    assert leg.tipo == "Resolución"
    assert leg.titulo.startswith("Resolución 7 - ")
    assert leg.fecha == date(2002, 6, 3)
    assert leg.url == (
        "https://mock.saij.test/rsrscgu500000720020603-2002-06-03/"
        "30602002-7000-005u-gcsr-senoiculoser"
    )
    assert leg.texto == ""
    assert leg.datos["tipo_documento"] == "legislacion"

    assert sumario.id_externo == "123456789-0abc-defg7253-800isoiramus"
    assert sumario.tipo == "Sumario"
    assert "Garantía al consumidor" in sumario.titulo
    assert sumario.fecha == date(2022, 8, 30)
    assert sumario.organismo == "Local"
    assert sumario.texto == ""

    assert fallo.id_externo == "123456789-602-0200-1ots-eupmocsollaf"
    assert fallo.tipo == "Sentencia"
    assert "RODRÍGUEZ BLANCO" in fallo.titulo
    assert "c/" in fallo.titulo
    assert "s/" in fallo.titulo
    assert fallo.organismo == "CAMARA NACIONAL DE APELACIONES EN LO CIVIL"
    assert fallo.fecha == date(2010, 4, 22)
    assert fallo.texto == ""

    assert doctrina.id_externo == "123456789-0abc-defg4100-09asanirtcod"
    assert doctrina.tipo == "Doctrina"
    assert doctrina.titulo == "El amparo"
    assert doctrina.organismo == "EDUARDO LUCIO VALLEJO"
    assert doctrina.fecha is None
    assert doctrina.datos["fecha_publicacion"] == "1983"
    assert doctrina.texto == ""

    get_mock.assert_called_once_with(
        "https://mock.saij.test/busqueda",
        params={
            "q": "consumidor",
            "o": 0,
            "p": 10,
            "f": "Total",
            "v": "colapsada",
        },
        headers={
            "User-Agent": "fuentes-juridicas/1.0",
            "Accept": "application/json",
        },
        timeout=15,
    )

    recortados = SaijAdapter().buscar("consumidor", limite=LIMITE_CORTO)
    assert len(recortados) == LIMITE_CORTO


def test_saij_buscar_error_http_lanza_fuente_error(monkeypatch) -> None:
    get_mock = MagicMock(side_effect=requests.ConnectionError("sin red"))
    monkeypatch.setattr("foros.fuentes.adapters.saij.requests.get", get_mock)

    with pytest.raises(FuenteError, match="SAIJ no disponible"):
        SaijAdapter().buscar("amparo")

    resp_500 = MagicMock()
    resp_500.raise_for_status.side_effect = requests.HTTPError("500 Server Error")
    monkeypatch.setattr(
        "foros.fuentes.adapters.saij.requests.get",
        MagicMock(return_value=resp_500),
    )

    with pytest.raises(FuenteError, match="SAIJ no disponible"):
        SaijAdapter().buscar("amparo")


def test_saij_obtener_legislacion_y_sumario(settings, monkeypatch) -> None:
    settings.SAIJ_API_BASE_URL = "https://mock.saij.test"
    leg_payload = json.loads(
        (FIXTURES_DIR / "saij_doc_legislacion.json").read_text(encoding="utf-8"),
    )
    sum_payload = json.loads(
        (FIXTURES_DIR / "saij_doc_sumario.json").read_text(encoding="utf-8"),
    )

    monkeypatch.setattr(
        "foros.fuentes.adapters.saij.requests.get",
        MagicMock(return_value=_mock_response(leg_payload)),
    )
    res_leg = SaijAdapter().obtener("30602002-7000-005u-gcsr-senoiculoser")
    assert res_leg is not None
    assert "VISTO:" in res_leg.texto
    assert "CONSIDERANDO:" in res_leg.texto
    assert "CAPITULO I DISPOSICIONES GENERALES" in res_leg.texto
    assert "Artículo 1°" in res_leg.texto
    assert "[[" not in res_leg.texto
    assert res_leg.datos["id_infojus"] == "RSRSCGU500000720020603"
    assert res_leg.datos["descriptores"]

    monkeypatch.setattr(
        "foros.fuentes.adapters.saij.requests.get",
        MagicMock(return_value=_mock_response(sum_payload)),
    )
    res_sum = SaijAdapter().obtener("123456789-0abc-defg7253-800isoiramus")
    assert res_sum is not None
    assert "art. 17 de la LDC" in res_sum.texto
    assert "[[" not in res_sum.texto
    assert res_sum.datos["id_infojus"] == "SUI0083527"
    assert res_sum.datos["provincia"] == "Entre Ríos"

    resp_404 = MagicMock()
    resp_404.status_code = HTTPStatus.NOT_FOUND
    monkeypatch.setattr(
        "foros.fuentes.adapters.saij.requests.get",
        MagicMock(return_value=resp_404),
    )
    assert SaijAdapter().obtener("inexistente") is None

    monkeypatch.setattr(
        "foros.fuentes.adapters.saij.requests.get",
        MagicMock(return_value=_mock_response({"guid": "x", "data": ""})),
    )
    assert SaijAdapter().obtener("vacio") is None


def test_saij_obtener_error_lanza_fuente_error(monkeypatch) -> None:
    monkeypatch.setattr(
        "foros.fuentes.adapters.saij.requests.get",
        MagicMock(side_effect=requests.Timeout("timeout")),
    )

    with pytest.raises(FuenteError, match="SAIJ no disponible"):
        SaijAdapter().obtener("30602002-7000-005u-gcsr-senoiculoser")


def test_saij_flujo_api_y_rf7(user, settings, monkeypatch) -> None:
    settings.SAIJ_API_BASE_URL = "https://mock.saij.test"
    busqueda_payload = json.loads(
        (FIXTURES_DIR / "saij_busqueda.json").read_text(encoding="utf-8"),
    )
    leg_payload = json.loads(
        (FIXTURES_DIR / "saij_doc_legislacion.json").read_text(encoding="utf-8"),
    )
    sum_payload = json.loads(
        (FIXTURES_DIR / "saij_doc_sumario.json").read_text(encoding="utf-8"),
    )

    def _fake_get(url: str, **kwargs):
        if url.endswith("/busqueda"):
            return _mock_response(busqueda_payload)
        guid = kwargs.get("params", {}).get("guid")
        if guid == "30602002-7000-005u-gcsr-senoiculoser":
            return _mock_response(leg_payload)
        return _mock_response(sum_payload)

    get_mock = MagicMock(side_effect=_fake_get)
    monkeypatch.setattr("foros.fuentes.adapters.saij.requests.get", get_mock)

    api_client = APIClient()
    api_client.force_authenticate(user)

    url_buscar = reverse("fuentes_api:buscar")
    r1 = api_client.get(url_buscar, {"q": "consumidor", "fuente": "saij"})
    assert r1.status_code == HTTPStatus.OK
    items = r1.json()["resultados"]
    assert len(items) == TOTAL_TIPOS_FIXTURE
    assert Documento.objects.filter(fuente="saij").count() == TOTAL_TIPOS_FIXTURE
    assert get_mock.call_count == 1

    # Segunda búsqueda idéntica usa caché de 24 h
    r2 = api_client.get(url_buscar, {"q": "consumidor", "fuente": "saij"})
    assert r2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 1

    # Detalle de legislación dispara RF7 (obtener) y persiste texto completo
    doc_leg = Documento.objects.get(
        fuente="saij",
        id_externo="30602002-7000-005u-gcsr-senoiculoser",
    )
    assert doc_leg.texto == ""
    url_detalle = reverse("fuentes_api:documento-detalle", args=[doc_leg.pk])
    d1 = api_client.get(url_detalle)
    assert d1.status_code == HTTPStatus.OK
    assert "Artículo 1°" in d1.json()["texto"]
    assert "[[" not in d1.json()["texto"]
    assert d1.json()["datos"]["id_infojus"] == "RSRSCGU500000720020603"
    assert get_mock.call_count == 2  # noqa: PLR2004

    # Segunda consulta al detalle no repite el pedido HTTP
    d2 = api_client.get(url_detalle)
    assert d2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 2  # noqa: PLR2004
