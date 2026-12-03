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


def test_actualizar_evento_registra_actualizado_por(
    api_client,
    user,
    causa: Causa,
) -> None:
    evento = Evento.objects.create(
        causa=causa,
        titulo="Original",
        inicio="2026-12-02T10:00-03:00",
    )
    api_client.force_authenticate(user)

    respuesta = api_client.patch(
        reverse("api:evento-detail", args=[evento.pk]),
        {"titulo": "Corregido"},
        format="json",
    )

    assert respuesta.status_code == 200  # noqa: PLR2004
    evento.refresh_from_db()
    assert evento.titulo == "Corregido"
    assert evento.actualizado_por == user


def test_eliminar_evento(api_client, user, causa: Causa) -> None:
    evento = Evento.objects.create(
        causa=causa,
        titulo="Para borrar",
        inicio="2026-12-02T10:00-03:00",
    )
    api_client.force_authenticate(user)

    respuesta = api_client.delete(reverse("api:evento-detail", args=[evento.pk]))

    assert respuesta.status_code == 204  # noqa: PLR2004
    assert not Evento.objects.filter(pk=evento.pk).exists()


def test_filtra_eventos_por_fechas_y_texto(api_client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia inicial",
        inicio="2026-12-02T10:00-03:00",
    )
    Evento.objects.create(
        causa=causa,
        titulo="Reunión de prueba",
        inicio="2026-12-10T10:00-03:00",
    )
    api_client.force_authenticate(user)

    por_fecha = api_client.get(
        reverse("api:evento-list"),
        {"desde": "2026-12-05", "hasta": "2026-12-15"},
    )
    por_texto = api_client.get(reverse("api:evento-list"), {"q": "audien"})

    assert [r["titulo"] for r in por_fecha.json()["results"]] == ["Reunión de prueba"]
    assert [r["titulo"] for r in por_texto.json()["results"]] == ["Audiencia inicial"]
