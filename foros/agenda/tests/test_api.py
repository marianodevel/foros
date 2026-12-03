from __future__ import annotations

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.agenda.constants import EstadoActividad
from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")


def test_lista_requiere_autenticacion(api_client) -> None:
    respuesta = api_client.get(reverse("api:evento-list"))

    assert respuesta.status_code == 403  # noqa: PLR2004


def test_crear_evento(api_client, user, causa: Causa) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.post(
        reverse("api:evento-list"),
        {
            "causa": causa.pk,
            "tipo": "audiencia",
            "titulo": "Audiencia inicial",
            "inicio": "2026-12-02T10:00:00-03:00",
            "fin": "2026-12-02T11:00:00-03:00",
            "estado": "pendiente",
        },
        format="json",
    )

    assert respuesta.status_code == 201  # noqa: PLR2004
    assert Evento.objects.get().creado_por == user


def test_evento_con_fin_anterior_es_invalido(api_client, user, causa: Causa) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.post(
        reverse("api:evento-list"),
        {
            "causa": causa.pk,
            "titulo": "Mal",
            "inicio": "2026-12-02T10:00:00-03:00",
            "fin": "2026-12-02T09:00:00-03:00",
        },
        format="json",
    )

    assert respuesta.status_code == 400  # noqa: PLR2004
    assert "fin" in respuesta.json()


def test_crear_cita_sin_contacto(api_client, user) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.post(
        reverse("api:cita-list"),
        {
            "titulo": "Reunión interna",
            "inicio": "2026-12-02T10:00:00-03:00",
            "estado": "pendiente",
        },
        format="json",
    )

    assert respuesta.status_code == 201  # noqa: PLR2004
    assert Cita.objects.get().contacto is None


def test_filtra_eventos_por_causa_y_estado(api_client, user, causa: Causa) -> None:
    otra = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="2/2026")
    Evento.objects.create(
        causa=causa,
        titulo="Uno",
        inicio="2026-12-02T10:00-03:00",
    )
    Evento.objects.create(
        causa=otra,
        titulo="Dos",
        inicio="2026-12-02T10:00-03:00",
    )
    api_client.force_authenticate(user)

    respuesta = api_client.get(
        reverse("api:evento-list"),
        {"causa": causa.pk, "estado": EstadoActividad.PENDIENTE},
    )

    resultados = respuesta.json()["results"]
    assert [r["titulo"] for r in resultados] == ["Uno"]


def test_filtra_citas_por_contacto(api_client, user) -> None:
    contacto = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    Cita.objects.create(
        titulo="Con cliente",
        inicio="2026-12-02T10:00-03:00",
        contacto=contacto,
    )
    Cita.objects.create(titulo="Interna", inicio="2026-12-02T11:00-03:00")
    api_client.force_authenticate(user)

    respuesta = api_client.get(reverse("api:cita-list"), {"contacto": contacto.pk})

    resultados = respuesta.json()["results"]
    assert [r["titulo"] for r in resultados] == ["Con cliente"]


def test_fecha_invalida_no_rompe_la_lista(api_client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Uno", inicio="2026-12-02T10:00-03:00")
    api_client.force_authenticate(user)

    respuesta = api_client.get(reverse("api:evento-list"), {"desde": "2026-02-31"})

    assert respuesta.status_code == 200  # noqa: PLR2004
    assert [r["titulo"] for r in respuesta.json()["results"]] == ["Uno"]
