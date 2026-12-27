from __future__ import annotations

import json
from datetime import date
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.adapters.legalize import LegalizeAdapter
from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def test_legalize_buscar_con_fixture(settings, monkeypatch) -> None:
    settings.LEGALIZE_API_KEY = "leg_test_key"
    settings.LEGALIZE_API_BASE_URL = "https://mock.legalize.test/api/v1/ar"
    payload = json.loads(
        (FIXTURES_DIR / "legalize_laws.json").read_text(encoding="utf-8"),
    )
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = payload
    get_mock = MagicMock(return_value=resp)
    monkeypatch.setattr("foros.fuentes.adapters.legalize.requests.get", get_mock)

    resultados = LegalizeAdapter().buscar("consumidor", limite=10)
    assert len(resultados) == 2  # noqa: PLR2004

    primero = resultados[0]
    assert primero.id_externo == "ley-24240"
    assert primero.tipo == "ley"
    assert primero.titulo == "Ley 24.240 - Defensa del Consumidor"
    assert primero.resumen == "Protección y defensa de los consumidores y usuarios."
    assert primero.fecha == date(1993, 10, 15)
    assert primero.datos["status"] == "in_force"

    get_mock.assert_called_once_with(
        "https://mock.legalize.test/api/v1/ar/laws",
        params={"q": "consumidor", "per_page": 10, "page": 1},
        headers={
            "Authorization": "Bearer leg_test_key",
            "User-Agent": "fuentes-juridicas/1.0",
        },
        timeout=15,
    )


def test_legalize_sin_api_key_responde_502(user, settings) -> None:
    settings.LEGALIZE_API_KEY = ""
    api_client = APIClient()
    api_client.force_authenticate(user)

    with pytest.raises(FuenteError, match="LEGALIZE_API_KEY"):
        LegalizeAdapter().buscar("amparo")

    resp = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "amparo", "fuente": "legalize"},
    )
    assert resp.status_code == HTTPStatus.BAD_GATEWAY


def test_legalize_obtener_texto_completo_y_404(user, settings, monkeypatch) -> None:
    settings.LEGALIZE_API_KEY = "leg_test_key"
    settings.LEGALIZE_API_BASE_URL = "https://mock.legalize.test/api/v1/ar"
    detalle = json.loads(
        (FIXTURES_DIR / "legalize_law_detail.json").read_text(encoding="utf-8"),
    )
    resp = MagicMock()
    resp.status_code = HTTPStatus.OK
    resp.raise_for_status.return_value = None
    resp.json.return_value = detalle
    get_mock = MagicMock(return_value=resp)
    monkeypatch.setattr("foros.fuentes.adapters.legalize.requests.get", get_mock)

    doc = Documento.objects.create(
        fuente="legalize",
        id_externo="ley-24240",
        titulo="Ley 24.240 - Defensa del Consumidor",
    )
    api_client = APIClient()
    api_client.force_authenticate(user)

    url = reverse("fuentes_api:documento-detalle", args=[doc.pk])
    r1 = api_client.get(url)
    assert r1.status_code == HTTPStatus.OK
    assert "defensa del consumidor" in r1.json()["texto"]
    assert r1.json()["url"].startswith("https://www.infoleg.gob.ar/")
    assert r1.json()["organismo"] == "Congreso de la Nación"

    # Segunda consulta no repite el pedido HTTP
    r2 = api_client.get(url)
    assert r2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 1

    # 404 devuelve None
    resp_404 = MagicMock()
    resp_404.status_code = HTTPStatus.NOT_FOUND
    monkeypatch.setattr(
        "foros.fuentes.adapters.legalize.requests.get",
        MagicMock(return_value=resp_404),
    )
    assert LegalizeAdapter().obtener("no-existe") is None
