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

from foros.fuentes.adapters import EN_VIVO
from foros.fuentes.adapters.base import Adaptador
from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.adapters.base import Resultado
from foros.fuentes.adapters.juridica import JuridicaAdapter
from foros.fuentes.adapters.tsj_sc import PORTAL
from foros.fuentes.adapters.tsj_sc import TsjSantaCruzAdapter
from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


def test_juridica_adapter_contrato_y_settings(settings, monkeypatch) -> None:
    settings.JURIDICA_API_KEY = "clave-secreta-test"
    settings.JURIDICA_API_URL = "https://mock.juridica.test/api/v1/search"
    respuesta = MagicMock()
    respuesta.raise_for_status.return_value = None
    respuesta.json.return_value = {
        "results": [
            {
                "uuid": "uuid-123",
                "type": "fallo",
                "caratula": "Pérez c/ Estado",
                "titulo": "Fallback",
                "texto": "Sumario del fallo",
                "tribunal": "CSJN",
                "fecha": "2025-03-10T00:00:00Z",
                "jurisdiccion": "Nación",
                "url": "https://juridica.ar/fallo/123",
            },
        ],
    }
    get_mock = MagicMock(return_value=respuesta)
    monkeypatch.setattr("foros.fuentes.adapters.juridica.requests.get", get_mock)

    resultados = JuridicaAdapter().buscar("amparo", limite=5)
    assert len(resultados) == 1
    r = resultados[0]
    assert r.id_externo == "uuid-123"
    assert r.tipo == "fallo"
    assert r.titulo == "Pérez c/ Estado"
    assert r.organismo == "CSJN"
    assert r.fecha == date(2025, 3, 10)
    get_mock.assert_called_once_with(
        "https://mock.juridica.test/api/v1/search",
        params={"q": "amparo", "tipo": "todo", "limit": 5},
        headers={"Authorization": "Bearer clave-secreta-test"},
        timeout=15,
    )


def test_juridica_sin_api_key_da_error(settings) -> None:
    settings.JURIDICA_API_KEY = ""
    with pytest.raises(FuenteError, match="JURIDICA_API_KEY"):
        JuridicaAdapter().buscar("amparo")


def test_tsj_sc_adapter_con_fixture_pdf_y_doctrinas(settings, monkeypatch) -> None:
    settings.TSJ_SC_API_URL = "https://mock.tsj.test/hybridSearch"
    payload = json.loads(
        (FIXTURES_DIR / "tsj_sc_hybrid_search.json").read_text(encoding="utf-8"),
    )
    respuesta = MagicMock()
    respuesta.raise_for_status.return_value = None
    respuesta.json.return_value = payload
    post_mock = MagicMock(return_value=respuesta)
    monkeypatch.setattr("foros.fuentes.adapters.tsj_sc.requests.post", post_mock)

    resultados = TsjSantaCruzAdapter().buscar(
        "amparo",
        limite=10,
        search_in="doctrinas",
    )
    assert len(resultados) == 2  # noqa: PLR2004

    con_pdf, sin_pdf = resultados
    assert con_pdf.id_externo == "TSJI-20260417020035-DEMO0001"
    assert con_pdf.url == "https://mock.tsj.test/pdf/TSJI-20260417020035-DEMO0001"
    assert con_pdf.datos["has_pdf"] is True
    assert con_pdf.datos["pdf_url"] == con_pdf.url
    assert con_pdf.datos["protocolo"] == "DATO_1"
    assert con_pdf.texto == (
        "Texto completo anonimizado del fallo de prueba con PDF disponible."
    )

    assert sin_pdf.id_externo == "TSJI-20260417020035-DEMO0002"
    assert sin_pdf.url == PORTAL
    assert sin_pdf.datos["has_pdf"] is False
    assert sin_pdf.datos["pdf_url"] == ""
    assert (
        sin_pdf.resumen
        == "Texto coincidente de respaldo cuando no hay objeto_texto."
    )

    assert post_mock.call_args.args[0] == "https://mock.tsj.test/hybridSearch"
    assert post_mock.call_args.kwargs["json"]["search_in"] == "doctrinas"
    assert post_mock.call_args.kwargs["json"]["limit"] == 10  # noqa: PLR2004


def test_tsj_sc_search_in_invalido_lanza_error() -> None:
    with pytest.raises(ValueError, match="search_in"):
        TsjSantaCruzAdapter().buscar("amparo", search_in="invalido")


def test_dos_busquedas_en_vivo_iguales_generan_un_solo_pedido_y_persisten(
    api_client,
    user,
    settings,
    monkeypatch,
) -> None:
    settings.JURIDICA_API_KEY = "clave-test"
    respuesta = MagicMock()
    respuesta.raise_for_status.return_value = None
    respuesta.json.return_value = {
        "results": [
            {
                "uuid": "uuid-cache-1",
                "type": "fallo",
                "caratula": "Fallo Cacheado",
                "texto": "Resumen cacheado",
                "tribunal": "CSJN",
                "fecha": "2025-01-20",
                "url": "https://juridica.ar/fallo/cache-1",
            },
        ],
    }
    get_mock = MagicMock(return_value=respuesta)
    monkeypatch.setattr("foros.fuentes.adapters.juridica.requests.get", get_mock)
    api_client.force_authenticate(user)

    resp1 = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "Amparo", "fuente": "juridica", "limite": 5},
    )
    resp2 = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "  amparo  ", "fuente": "juridica", "limite": 5},
    )

    assert resp1.status_code == HTTPStatus.OK
    assert resp2.status_code == HTTPStatus.OK
    assert get_mock.call_count == 1
    assert Documento.objects.filter(
        fuente="juridica",
        id_externo="uuid-cache-1",
    ).exists()
    assert resp1.json()["resultados"][0]["id"] == resp2.json()["resultados"][0]["id"]


def test_falla_en_fuente_externa_responde_502_sin_afectar_local(
    api_client,
    user,
    settings,
    monkeypatch,
) -> None:
    settings.JURIDICA_API_KEY = "clave-test"
    Documento.objects.create(
        fuente="infoleg",
        id_externo="local-1",
        titulo="Amparo local",
        resumen="Acción de amparo.",
    )
    monkeypatch.setattr(
        "foros.fuentes.adapters.juridica.requests.get",
        MagicMock(side_effect=requests.Timeout("timeout")),
    )
    api_client.force_authenticate(user)

    resp_ext = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "amparo", "fuente": "juridica"},
    )
    assert resp_ext.status_code == HTTPStatus.BAD_GATEWAY

    resp_local = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "amparo"},
    )
    assert resp_local.status_code == HTTPStatus.OK
    assert len(resp_local.json()["resultados"]) == 1


def test_obtener_texto_completo_bajo_demanda_y_cache(
    api_client,
    user,
    monkeypatch,
) -> None:
    llamadas = []

    class FakeAdapter(Adaptador):
        clave = "fake_rf7"

        def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
            return []

        def obtener(self, id_externo: str) -> Resultado | None:
            llamadas.append(id_externo)
            return Resultado(
                id_externo=id_externo,
                texto="Texto completo traído bajo demanda.",
                organismo="Organismo completado",
                datos={"origen_detalle": "simulado"},
            )

    monkeypatch.setitem(EN_VIVO, "fake_rf7", FakeAdapter)
    doc = Documento.objects.create(
        fuente="fake_rf7",
        id_externo="doc-1",
        titulo="Documento sin texto",
        resumen="Resumen inicial.",
    )
    api_client.force_authenticate(user)

    url = reverse("fuentes_api:documento-detalle", args=[doc.pk])
    resp1 = api_client.get(url)
    assert resp1.status_code == HTTPStatus.OK
    assert resp1.json()["texto"] == "Texto completo traído bajo demanda."
    assert resp1.json()["organismo"] == "Organismo completado"
    assert resp1.json()["datos"]["origen_detalle"] == "simulado"

    resp2 = api_client.get(url)
    assert resp2.status_code == HTTPStatus.OK
    assert llamadas == ["doc-1"]

    doc.refresh_from_db()
    assert doc.texto == "Texto completo traído bajo demanda."


def test_obtener_none_se_cachea_para_no_repetir_pedidos(
    api_client,
    user,
    monkeypatch,
) -> None:
    llamadas = []

    class FakeNoneAdapter(Adaptador):
        clave = "fake_none"

        def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
            return []

        def obtener(self, id_externo: str) -> Resultado | None:
            llamadas.append(id_externo)
            return None

    monkeypatch.setitem(EN_VIVO, "fake_none", FakeNoneAdapter)
    doc = Documento.objects.create(
        fuente="fake_none",
        id_externo="doc-none",
        titulo="Sin endpoint de detalle",
    )
    api_client.force_authenticate(user)

    url = reverse("fuentes_api:documento-detalle", args=[doc.pk])
    assert api_client.get(url).status_code == HTTPStatus.OK
    assert api_client.get(url).status_code == HTTPStatus.OK
    assert llamadas == ["doc-none"]


def test_obtener_error_da_502_en_api_y_alerta_en_web(
    api_client,
    client,
    user,
    monkeypatch,
) -> None:
    class FakeErrorAdapter(Adaptador):
        clave = "fake_err"

        def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
            return []

        def obtener(self, id_externo: str) -> Resultado | None:
            msg = "Falla al traer texto completo"
            raise FuenteError(msg)

    monkeypatch.setitem(EN_VIVO, "fake_err", FakeErrorAdapter)
    doc = Documento.objects.create(
        fuente="fake_err",
        id_externo="doc-err",
        titulo="Documento con falla",
        resumen="Resumen visible aun con error.",
    )

    api_client.force_authenticate(user)
    resp_api = api_client.get(reverse("fuentes_api:documento-detalle", args=[doc.pk]))
    assert resp_api.status_code == HTTPStatus.BAD_GATEWAY

    client.force_login(user)
    resp_web = client.get(reverse("fuentes:documento_detalle", args=[doc.pk]))
    assert resp_web.status_code == HTTPStatus.OK
    html = resp_web.content.decode()
    assert "Falla al traer texto completo" in html
    assert "Resumen visible aun con error." in html
