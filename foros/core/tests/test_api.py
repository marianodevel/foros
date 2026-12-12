from __future__ import annotations

from datetime import UTC
from datetime import datetime
from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.agenda.constants import EstadoActividad
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import ColorTablero
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CeldaTablero
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.siped.models import Expediente
from foros.siped.models import Movimiento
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


def test_api_tablero_celdas_sync_con_eventos(api_client, user) -> None:
    causa = Causa.objects.create(numero="777/2026", caratula="API Sync")
    api_client.force_authenticate(user)

    resp_crear = api_client.post(
        reverse("api:tablero-celda-list"),
        {
            "causa": causa.pk,
            "titulo": "Oficio API",
            "descripcion": "Detalle API",
            "fecha": "2026-12-20",
            "color": ColorTablero.ROJO,
        },
        format="json",
    )
    assert resp_crear.status_code == HTTPStatus.CREATED
    celda = CeldaTablero.objects.get(pk=resp_crear.data["id"])
    assert celda.evento_origen is not None

    # Editar evento desde /api/eventos/<pk>/ propaga a CeldaTablero
    resp_patch = api_client.patch(
        reverse("api:evento-detail", args=[celda.evento_origen.pk]),
        {"titulo": "Oficio cumplido", "estado": EstadoActividad.CUMPLIDO},
        format="json",
    )
    assert resp_patch.status_code == HTTPStatus.OK
    celda.refresh_from_db()
    assert celda.titulo == "Oficio cumplido"
    assert celda.color == ColorTablero.VERDE

    # Eliminar celda vía API elimina el evento vinculado
    resp_del = api_client.delete(reverse("api:tablero-celda-detail", args=[celda.pk]))
    assert resp_del.status_code == HTTPStatus.NO_CONTENT
    assert not Evento.objects.filter(pk=celda.evento_origen_id).exists()


def test_api_causa_movimientos_siped(api_client, user) -> None:
    expediente = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="888/2026",
        caratula="API MOVS",
    )
    Movimiento.objects.create(
        expediente=expediente,
        tipo="Providencia",
        descripcion="Vista conferida.",
        fecha_publicacion=datetime(2026, 12, 11, 10, 0, tzinfo=UTC),
    )
    causa = Causa.objects.get(referencia_externa=str(expediente.pk))
    api_client.force_authenticate(user)

    resp = api_client.get(reverse("api:causa-movimientos", args=[causa.pk]))
    assert resp.status_code == HTTPStatus.OK
    assert len(resp.data["results"]) == 1
    assert resp.data["results"][0]["descripcion"] == "Vista conferida."
