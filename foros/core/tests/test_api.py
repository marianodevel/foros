from __future__ import annotations

from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


def test_listar_causas(api_client, user) -> None:
    Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="123/2024")
    api_client.force_authenticate(user)

    respuesta = api_client.get(reverse("api:causa-list"))

    assert respuesta.status_code == HTTPStatus.OK
    assert respuesta.json()["results"][0]["numero"] == "123/2024"


def test_crear_causa(api_client, user) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.post(
        reverse("api:causa-list"),
        {
            "tipo": TipoCausa.ADMINISTRATIVA,
            "numero": "45/2026",
            "caratula": "Expediente administrativo",
        },
        format="json",
    )

    assert respuesta.status_code == HTTPStatus.CREATED
    assert Causa.objects.filter(numero="45/2026").exists()


def test_crear_contacto_de_causa(api_client, user) -> None:
    causa = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="123/2024")
    contacto = Contacto.objects.create(
        tipo=TipoContacto.ABOGADO,
        nombre="Gómez, Ana",
    )
    rol = RolContacto.objects.create(nombre="Patrocinante")
    api_client.force_authenticate(user)

    respuesta = api_client.post(
        reverse("api:causa-contacto-list"),
        {"causa": causa.pk, "contacto": contacto.pk, "rol": rol.pk},
        format="json",
    )

    assert respuesta.status_code == HTTPStatus.CREATED
    assert CausaContacto.objects.filter(causa=causa, contacto=contacto).exists()


def test_sistemas_externos_solo_para_superusuarios(api_client, user) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.get(reverse("api:sistema-externo-list"))

    assert respuesta.status_code == HTTPStatus.FORBIDDEN


def test_superusuario_administra_sistemas_externos(api_client) -> None:
    administrador = UserFactory(is_superuser=True, is_staff=True)
    api_client.force_authenticate(administrador)

    respuesta = api_client.post(
        reverse("api:sistema-externo-list"),
        {"codigo": "pjn", "nombre": "PJN"},
        format="json",
    )

    assert respuesta.status_code == HTTPStatus.CREATED
    assert SistemaExterno.objects.filter(codigo="pjn").exists()


def test_cuentas_externas_solo_para_superusuarios(api_client, user) -> None:
    api_client.force_authenticate(user)

    respuesta = api_client.get(reverse("api:cuenta-externa-list"))

    assert respuesta.status_code == HTTPStatus.FORBIDDEN
