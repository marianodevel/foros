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
from foros.fuentes.adapters.juba import JubaAdapter
from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"
TOTAL_RESULTADOS_FIXTURE = 3
LIMITE_CORTO = 2


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def _mock_html(html: str, status_code: int = HTTPStatus.OK) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = html
    resp.raise_for_status.return_value = None
    return resp


def test_juba_buscar_parsea_bloques_y_respeta_limite(settings, monkeypatch) -> None:
    settings.JUBA_BASE_URL = "https://mock.juba.test"
    form_html = (FIXTURES_DIR / "juba_buscar.html").read_text(encoding="utf-8")
    res_html = (FIXTURES_DIR / "juba_resultados.html").read_text(encoding="utf-8")

    session_mock = MagicMock()
    session_mock.headers = {}
    session_mock.get.return_value = _mock_html(form_html)
    session_mock.post.return_value = _mock_html(res_html)
    monkeypatch.setattr(
        "foros.fuentes.adapters.juba.requests.Session",
        MagicMock(return_value=session_mock),
    )

    resultados = JubaAdapter().buscar("consumidor", limite=10)
    assert len(resultados) == TOTAL_RESULTADOS_FIXTURE

    r0, r1, r2 = resultados

    assert r0.id_externo == "B259895:199192"
    assert r0.tipo == "Civil Y Comercial"
    assert "B259895" in r0.titulo
    assert "CREDIL SRL" in r0.titulo
    assert r0.fecha == date(2026, 10, 27)
    assert r0.url == "https://mock.juba.test/VerTextoCompleto.aspx?idFallo=199192"
    assert r0.texto == ""
    assert r0.datos["id_fallo"] == "199192"
    assert r0.datos["codigo_sumario"] == "B259895"

    # Segundo sumario no tiene enlace VerTextoCompleto.aspx
    assert r1.id_externo == "B5096976"
    assert r1.fecha == date(2026, 10, 22)
    assert r1.texto != ""
    assert "id_fallo" not in r1.datos

    # Tercer sumario incluye observación
    assert r2.id_externo == "B5096920:198714"
    assert r2.fecha == date(2026, 10, 8)
    assert r2.texto == ""
    assert "DAÑO PUNITIVO" in r2.datos["observacion"]

    post_data = session_mock.post.call_args.kwargs["data"]
    assert post_data["ctl00$cphMainContent$txtExpresionBusquedaRapida"] == "consumidor"
    assert post_data["ctl00$cphMainContent$ddlMateria"] == "Todos"
    assert "__VIEWSTATE" in post_data

    recortados = JubaAdapter().buscar("consumidor", limite=LIMITE_CORTO)
    assert len(recortados) == LIMITE_CORTO


def test_juba_buscar_error_lanza_fuente_error(monkeypatch) -> None:
    session_mock = MagicMock()
    session_mock.headers = {}
    session_mock.get.side_effect = requests.ConnectionError("sin conexión")
    monkeypatch.setattr(
        "foros.fuentes.adapters.juba.requests.Session",
        MagicMock(return_value=session_mock),
    )

    with pytest.raises(FuenteError, match="JUBA no disponible"):
        JubaAdapter().buscar("consumidor")


def test_juba_obtener_detalle_404_y_sin_id_fallo(settings, monkeypatch) -> None:
    settings.JUBA_BASE_URL = "https://mock.juba.test"
    fallo_html = (FIXTURES_DIR / "juba_fallo.html").read_text(encoding="utf-8")

    # Sin idFallo numérico no hace pedido HTTP
    get_mock = MagicMock()
    monkeypatch.setattr("foros.fuentes.adapters.juba.requests.get", get_mock)
    assert JubaAdapter().obtener("B5096976") is None
    assert JubaAdapter().obtener("sin-id") is None
    get_mock.assert_not_called()

    # Detalle completo
    get_mock.return_value = _mock_html(fallo_html)
    res = JubaAdapter().obtener("B259895:199192")
    assert res is not None
    assert "En la ciudad de La Plata" in res.texto
    assert res.fecha == date(2026, 10, 27)
    assert res.datos["causa"] == "141327"
    assert res.datos["nro_registro"] == "351"
    assert "CAMARA II" in res.organismo

    # 404 devuelve None
    get_mock.return_value = _mock_html("", status_code=HTTPStatus.NOT_FOUND)
    assert JubaAdapter().obtener("999999") is None

    # Error de red -> FuenteError
    get_mock.side_effect = requests.Timeout("timeout")
    with pytest.raises(FuenteError, match="JUBA no disponible"):
        JubaAdapter().obtener("199192")


def test_juba_flujo_api_y_rf7(user, settings, monkeypatch) -> None:
    settings.JUBA_BASE_URL = "https://mock.juba.test"
    form_html = (FIXTURES_DIR / "juba_buscar.html").read_text(encoding="utf-8")
    res_html = (FIXTURES_DIR / "juba_resultados.html").read_text(encoding="utf-8")
    fallo_html = (FIXTURES_DIR / "juba_fallo.html").read_text(encoding="utf-8")

    session_mock = MagicMock()
    session_mock.headers = {}
    session_mock.get.return_value = _mock_html(form_html)
    session_mock.post.return_value = _mock_html(res_html)
    monkeypatch.setattr(
        "foros.fuentes.adapters.juba.requests.Session",
        MagicMock(return_value=session_mock),
    )
    get_mock = MagicMock(return_value=_mock_html(fallo_html))
    monkeypatch.setattr("foros.fuentes.adapters.juba.requests.get", get_mock)

    api_client = APIClient()
    api_client.force_authenticate(user)

    url_buscar = reverse("fuentes_api:buscar")
    r1 = api_client.get(url_buscar, {"q": "consumidor", "fuente": "juba"})
    assert r1.status_code == HTTPStatus.OK
    assert len(r1.json()["resultados"]) == TOTAL_RESULTADOS_FIXTURE
    assert session_mock.post.call_count == 1

    # Caché 24 h en búsqueda
    r2 = api_client.get(url_buscar, {"q": "consumidor", "fuente": "juba"})
    assert r2.status_code == HTTPStatus.OK
    assert session_mock.post.call_count == 1

    # RF7 al abrir detalle
    doc = Documento.objects.get(fuente="juba", id_externo="B259895:199192")
    assert doc.texto == ""
    url_detalle = reverse("fuentes_api:documento-detalle", args=[doc.pk])
    d1 = api_client.get(url_detalle)
    assert d1.status_code == HTTPStatus.OK
    assert "En la ciudad de La Plata" in d1.json()["texto"]
    assert get_mock.call_count == 1

    d2 = api_client.get(url_detalle)
    assert d2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 1
