from __future__ import annotations

from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


def test_lista_requiere_autenticacion(api_client) -> None:
    respuesta = api_client.get(reverse("api:contacto-list"))

    assert respuesta.status_code == HTTPStatus.FORBIDDEN


def test_listar_contactos(api_client, user) -> None:
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    api_client.force_authenticate(user)

    respuesta = api_client.get(reverse("api:contacto-list"))

    assert respuesta.status_code == HTTPStatus.OK
    assert respuesta.json()["results"][0]["nombre"] == "Pérez, Juan"


def test_crear_contacto(api_client, user) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.post(
        reverse("api:contacto-list"),
        {"tipo": TipoContacto.PERITO, "nombre": "Gómez, Ana"},
        format="json",
    )

    assert respuesta.status_code == HTTPStatus.CREATED
    assert Contacto.objects.filter(nombre="Gómez, Ana").exists()


def test_editar_y_eliminar_contacto(api_client, user) -> None:
    contacto = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    api_client.force_authenticate(user)

    respuesta = api_client.patch(
        reverse("api:contacto-detail", args=[contacto.pk]),
        {"nombre": "Pérez, Juan Carlos"},
        format="json",
    )
    assert respuesta.status_code == HTTPStatus.OK

    respuesta = api_client.delete(
        reverse("api:contacto-detail", args=[contacto.pk]),
    )
    assert respuesta.status_code == HTTPStatus.NO_CONTENT
    assert not Contacto.objects.filter(pk=contacto.pk).exists()
