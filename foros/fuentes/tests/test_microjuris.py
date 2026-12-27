from __future__ import annotations

from datetime import date
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.adapters.microjuris import MicrojurisAdapter

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def test_microjuris_buscar_con_fixture_rss(settings, monkeypatch) -> None:
    settings.MICROJURIS_RSS_URL = "https://mock.microjuris.test/"
    xml_bytes = (FIXTURES_DIR / "microjuris_search_rss.xml").read_bytes()
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.content = xml_bytes
    get_mock = MagicMock(return_value=resp)
    monkeypatch.setattr("foros.fuentes.adapters.microjuris.requests.get", get_mock)

    resultados = MicrojurisAdapter().buscar("amparo", limite=5)
    assert len(resultados) == 2  # noqa: PLR2004

    primero = resultados[0]
    assert primero.id_externo == "90001"
    assert primero.tipo == "DOCTRINA"
    assert "legitimación activa" in primero.resumen
    assert "<strong>" not in primero.resumen
    assert primero.texto == "Texto abierto publicado en el feed RSS de ejemplo."
    assert primero.organismo == "Redacción Al Día"
    assert primero.fecha == date(2026, 12, 22)
    assert primero.datos["categorias"] == ["DOCTRINA", "FALLOS"]
    assert MicrojurisAdapter().obtener("90001") is None

    get_mock.assert_called_once_with(
        "https://mock.microjuris.test/",
        params={"s": "amparo", "feed": "rss2"},
        headers={"User-Agent": "fuentes-juridicas/1.0"},
        timeout=20,
    )


def test_microjuris_api_cache_y_error_xml(user, monkeypatch) -> None:
    xml_bytes = (FIXTURES_DIR / "microjuris_search_rss.xml").read_bytes()
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.content = xml_bytes
    get_mock = MagicMock(return_value=resp)
    monkeypatch.setattr("foros.fuentes.adapters.microjuris.requests.get", get_mock)

    api_client = APIClient()
    api_client.force_authenticate(user)
    r1 = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "amparo", "fuente": "microjuris"},
    )
    r2 = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "  Amparo ", "fuente": "microjuris"},
    )
    assert r1.status_code == HTTPStatus.OK
    assert r2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 1
    assert len(r1.json()["resultados"]) == 2  # noqa: PLR2004

    malo = MagicMock()
    malo.raise_for_status.return_value = None
    malo.content = b"<rss><roto"
    monkeypatch.setattr(
        "foros.fuentes.adapters.microjuris.requests.get",
        MagicMock(return_value=malo),
    )
    with pytest.raises(FuenteError, match="Microjuris"):
        MicrojurisAdapter().buscar("amparo")
