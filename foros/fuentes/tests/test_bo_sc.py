from __future__ import annotations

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
from foros.fuentes.adapters.bo_sc import BoletinOficialSantaCruzAdapter
from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"
TOTAL_ITEMS_FIXTURE = 3
LIMITE_CORTO = 2
EXPECTED_PAGINATION_CALLS = 2


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def _mock_html(html: str, status_code: int = HTTPStatus.OK) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = html
    resp.raise_for_status.return_value = None
    return resp


def test_bosc_buscar_parsea_y_respeta_limite(settings, monkeypatch) -> None:
    settings.BO_SC_BASE_URL = "https://mock.bosc.test"
    search_html = (FIXTURES_DIR / "bosc_search.html").read_text(encoding="utf-8")
    get_mock = MagicMock(return_value=_mock_html(search_html))
    monkeypatch.setattr("foros.fuentes.adapters.bo_sc.requests.get", get_mock)

    resultados = BoletinOficialSantaCruzAdapter().buscar("decreto", limite=10)
    assert len(resultados) == TOTAL_ITEMS_FIXTURE

    primero = resultados[0]
    assert primero.id_externo == "legislacion/leyes/63792"
    assert primero.tipo == "Leyes"
    assert "LEY N° 4044" in primero.titulo
    assert "CÓDIGO ELECTORAL" in primero.titulo
    assert primero.fecha == date(2026, 12, 22)
    assert primero.url == "https://mock.bosc.test/legislacion/leyes/63792"
    assert primero.organismo == "Boletín Oficial de Santa Cruz"
    assert primero.texto == ""
    assert primero.datos["seccion"] == "Leyes"

    # Menos de 10 ítems en la primera página detiene la paginación
    assert get_mock.call_count == 1

    recortados = BoletinOficialSantaCruzAdapter().buscar("decreto", limite=LIMITE_CORTO)
    assert len(recortados) == LIMITE_CORTO


def test_bosc_buscar_pagina_cuando_hay_diez_items(settings, monkeypatch) -> None:
    settings.BO_SC_BASE_URL = "https://mock.bosc.test"
    bloques_p1 = "".join(
        f'<div class="catItemView"><a href="/legislacion/leyes/{i}">'
        '<div class="catItemHeader"><span>Leyes / publicado el 22 Diciembre 2026'
        f'</span></div><h3 class="catItemTitle">LEY {i}</h3>'
        '<div class="catItemIntroText">Resumen</div></a></div>'
        for i in range(10)
    )
    bloques_p2 = (
        '<div class="catItemView"><a href="/legislacion/leyes/99">'
        '<div class="catItemHeader"><span>Leyes / publicado el 21 Diciembre 2026'
        '</span></div><h3 class="catItemTitle">LEY 99</h3>'
        '<div class="catItemIntroText">Resumen 99</div></a></div>'
    )
    get_mock = MagicMock(
        side_effect=[_mock_html(bloques_p1), _mock_html(bloques_p2)],
    )
    monkeypatch.setattr("foros.fuentes.adapters.bo_sc.requests.get", get_mock)

    resultados = BoletinOficialSantaCruzAdapter().buscar("ley", limite=15)
    assert len(resultados) == 11  # noqa: PLR2004
    assert get_mock.call_count == EXPECTED_PAGINATION_CALLS
    assert get_mock.call_args_list[1].kwargs["params"]["start"] == 10  # noqa: PLR2004


def test_bosc_buscar_error_lanza_fuente_error(monkeypatch) -> None:
    monkeypatch.setattr(
        "foros.fuentes.adapters.bo_sc.requests.get",
        MagicMock(side_effect=requests.ConnectionError("sin red")),
    )
    with pytest.raises(
        FuenteError,
        match="Boletín Oficial de Santa Cruz no disponible",
    ):
        BoletinOficialSantaCruzAdapter().buscar("decreto")


def test_bosc_obtener_valida_ruta_y_extrae_texto(settings, monkeypatch) -> None:
    settings.BO_SC_BASE_URL = "https://mock.bosc.test"
    art_html = (FIXTURES_DIR / "bosc_articulo.html").read_text(encoding="utf-8")

    get_mock = MagicMock()
    monkeypatch.setattr("foros.fuentes.adapters.bo_sc.requests.get", get_mock)

    # Rechaza rutas inseguras sin hacer pedidos HTTP
    assert BoletinOficialSantaCruzAdapter().obtener("../secreto") is None
    assert BoletinOficialSantaCruzAdapter().obtener("http://evil.test/x") is None
    assert BoletinOficialSantaCruzAdapter().obtener("") is None
    get_mock.assert_not_called()

    get_mock.return_value = _mock_html(art_html)
    res = BoletinOficialSantaCruzAdapter().obtener(
        "legislacion/decretos-sintetizados/63786",
    )
    assert res is not None
    assert "DECRETO N° 1306/2026" in res.titulo
    assert "DECRETO N° 1306" in res.texto
    assert res.fecha == date(2026, 12, 22)
    assert res.datos["boletin"] == "BO 6188"
    assert res.datos["seccion"] == "Decretos Sintetizados"

    # 404 devuelve None
    get_mock.return_value = _mock_html("", status_code=HTTPStatus.NOT_FOUND)
    assert BoletinOficialSantaCruzAdapter().obtener("legislacion/leyes/1") is None

    # Error de red -> FuenteError
    get_mock.side_effect = requests.Timeout("timeout")
    with pytest.raises(
        FuenteError,
        match="Boletín Oficial de Santa Cruz no disponible",
    ):
        BoletinOficialSantaCruzAdapter().obtener("legislacion/leyes/1")


def test_bosc_flujo_api_y_rf7(user, settings, monkeypatch) -> None:
    settings.BO_SC_BASE_URL = "https://mock.bosc.test"
    search_html = (FIXTURES_DIR / "bosc_search.html").read_text(encoding="utf-8")
    art_html = (FIXTURES_DIR / "bosc_articulo.html").read_text(encoding="utf-8")

    def _fake_get(url: str, **kwargs):
        if "resultados-de-busqueda" in url:
            return _mock_html(search_html)
        return _mock_html(art_html)

    get_mock = MagicMock(side_effect=_fake_get)
    monkeypatch.setattr("foros.fuentes.adapters.bo_sc.requests.get", get_mock)

    api_client = APIClient()
    api_client.force_authenticate(user)

    url_buscar = reverse("fuentes_api:buscar")
    r1 = api_client.get(url_buscar, {"q": "decreto", "fuente": "bo_sc"})
    assert r1.status_code == HTTPStatus.OK
    assert len(r1.json()["resultados"]) == TOTAL_ITEMS_FIXTURE
    assert get_mock.call_count == 1

    # Caché 24 h
    r2 = api_client.get(url_buscar, {"q": "decreto", "fuente": "bo_sc"})
    assert r2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 1

    # RF7 al abrir detalle
    doc = Documento.objects.get(fuente="bo_sc", id_externo="legislacion/leyes/63792")
    assert doc.texto == ""
    url_detalle = reverse("fuentes_api:documento-detalle", args=[doc.pk])
    d1 = api_client.get(url_detalle)
    assert d1.status_code == HTTPStatus.OK
    assert "DECRETO N° 1306" in d1.json()["texto"]
    assert get_mock.call_count == EXPECTED_PAGINATION_CALLS

    d2 = api_client.get(url_detalle)
    assert d2.status_code == HTTPStatus.OK
    assert get_mock.call_count == EXPECTED_PAGINATION_CALLS
