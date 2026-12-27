from __future__ import annotations

from datetime import date
from http import HTTPStatus
from unittest.mock import MagicMock

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


def test_buscar_espanol_stemming_consumidor_encuentra_consumidores(
    api_client,
    user,
) -> None:
    Documento.objects.create(
        fuente="infoleg",
        id_externo="24240",
        titulo="Ley 24240",
        resumen="Protección y defensa de los consumidores.",
        texto="Texto extenso que no debe aparecer en el listado.",
        fecha=date(1993, 9, 22),
    )
    api_client.force_authenticate(user)

    resp = api_client.get(reverse("fuentes_api:buscar"), {"q": "consumidor"})
    assert resp.status_code == HTTPStatus.OK
    resultados = resp.json()["resultados"]
    assert len(resultados) == 1
    assert resultados[0]["titulo"] == "Ley 24240"
    assert "texto" not in resultados[0]


def test_buscar_sin_fuente_no_llama_a_terceros(
    api_client,
    user,
    monkeypatch,
) -> None:
    Documento.objects.create(
        fuente="infoleg",
        id_externo="1",
        titulo="Contrato de alquiler",
        resumen="Locación de inmuebles.",
    )
    mock_en_vivo = MagicMock()
    monkeypatch.setattr("foros.fuentes.services.buscar_en_vivo", mock_en_vivo)
    api_client.force_authenticate(user)

    resp = api_client.get(reverse("fuentes_api:buscar"), {"q": "alquiler"})
    assert resp.status_code == HTTPStatus.OK
    assert len(resp.json()["resultados"]) == 1
    mock_en_vivo.assert_not_called()


def test_buscar_ordena_por_relevancia_y_fecha_nulls_last(api_client, user) -> None:
    Documento.objects.create(
        fuente="infoleg",
        id_externo="sin-fecha",
        titulo="Amparo",
        resumen="Acción de amparo.",
        fecha=None,
    )
    Documento.objects.create(
        fuente="infoleg",
        id_externo="con-fecha",
        titulo="Amparo",
        resumen="Acción de amparo.",
        fecha=date(2024, 5, 1),
    )
    api_client.force_authenticate(user)

    resp = api_client.get(reverse("fuentes_api:buscar"), {"q": "amparo"})
    assert resp.status_code == HTTPStatus.OK
    titulos_ids = [item["id"] for item in resp.json()["resultados"]]
    doc_con_fecha = Documento.objects.get(id_externo="con-fecha")
    doc_sin_fecha = Documento.objects.get(id_externo="sin-fecha")
    assert titulos_ids == [doc_con_fecha.pk, doc_sin_fecha.pk]


def test_detalle_devuelve_texto_completo(api_client, user) -> None:
    doc = Documento.objects.create(
        fuente="tsj_sc",
        id_externo="f-1",
        titulo="Fallo de prueba",
        resumen="Resumen corto",
        texto="Texto íntegro del fallo.",
    )
    api_client.force_authenticate(user)

    resp = api_client.get(reverse("fuentes_api:documento-detalle", args=[doc.pk]))
    assert resp.status_code == HTTPStatus.OK
    assert resp.json()["texto"] == "Texto íntegro del fallo."


def test_buscar_validaciones_fuente_y_enlace(api_client, user) -> None:
    api_client.force_authenticate(user)

    assert (
        api_client.get(reverse("fuentes_api:buscar"), {"q": "a"}).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api_client.get(
            reverse("fuentes_api:buscar"),
            {"q": "amparo", "limite": 99},
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api_client.get(
            reverse("fuentes_api:buscar"),
            {"q": "amparo", "fuente": "inexistente"},
        ).status_code
        == HTTPStatus.NOT_FOUND
    )

    resp_enlace = api_client.get(
        reverse("fuentes_api:buscar"),
        {"q": "amparo", "fuente": "pjn"},
    )
    assert resp_enlace.status_code == HTTPStatus.OK
    data = resp_enlace.json()
    assert data["resultados"] == []
    assert data["enlace"] == "https://sj.pjn.gov.ar/"
    assert "captcha" in data["nota"].lower()
