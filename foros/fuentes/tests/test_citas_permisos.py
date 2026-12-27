from __future__ import annotations

from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.models import Causa
from foros.core.models import CausaUsuario
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.permisos_catalogo import ROL_LECTURA
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def documento() -> Documento:
    return Documento.objects.create(
        fuente="infoleg",
        id_externo="24240",
        titulo="Ley 24240",
        resumen="Defensa del consumidor",
        texto="Artículo 1...",
        url="https://www.infoleg.gob.ar/24240",
    )


def _crear_cliente(estudio):
    contacto = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Portal",
    )
    return UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto,
        rol=estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE),
    )


def test_anonimo_rechazado_en_toda_la_api(api_client, documento) -> None:
    assert (
        api_client.get(reverse("fuentes_api:catalogo")).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(
            reverse("fuentes_api:buscar"),
            {"q": "ley"},
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(
            reverse("fuentes_api:documento-detalle", args=[documento.pk]),
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(reverse("fuentes_api:cita-lista")).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_usuario_cliente_rechazado_en_toda_la_api(api_client, user, documento) -> None:
    cliente = _crear_cliente(user.estudio)
    causa = Causa.objects.create(estudio=user.estudio, numero="1/2026")
    api_client.force_authenticate(cliente)

    assert (
        api_client.get(reverse("fuentes_api:catalogo")).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(
            reverse("fuentes_api:buscar"),
            {"q": "ley"},
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(
            reverse("fuentes_api:documento-detalle", args=[documento.pk]),
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.post(
            reverse("fuentes_api:cita-lista"),
            {
                "documento": documento.pk,
                "modelo": "core.causa",
                "object_id": str(causa.pk),
            },
            format="json",
        ).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_catalogo_y_documento_accesibles_a_miembro_interno(
    api_client,
    user,
    documento,
) -> None:
    api_client.force_authenticate(user)
    resp_cat = api_client.get(reverse("fuentes_api:catalogo"))
    assert resp_cat.status_code == HTTPStatus.OK
    assert len(resp_cat.json()) == 14  # noqa: PLR2004

    resp_doc = api_client.get(
        reverse("fuentes_api:documento-detalle", args=[documento.pk]),
    )
    assert resp_doc.status_code == HTTPStatus.OK
    assert resp_doc.json()["texto"] == "Artículo 1..."


def test_permisos_citas_por_asignacion_estudio_y_rol(
    api_client,
    user,
    documento,
) -> None:
    causa = Causa.objects.create(estudio=user.estudio, numero="100/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)

    otro_abogado_mismo_estudio = UserFactory(estudio=user.estudio)
    lectura_asignado = UserFactory(
        estudio=user.estudio,
        rol=user.estudio.obtener_o_crear_rol_predefinido(ROL_LECTURA),
    )
    CausaUsuario.objects.create(causa=causa, usuario=lectura_asignado)

    otro_estudio = EstudioFactory()
    abogado_otro_estudio = UserFactory(estudio=otro_estudio)

    # 1. Abogado asignado con causas.editar puede crear la cita.
    api_client.force_authenticate(user)
    resp_crear = api_client.post(
        reverse("fuentes_api:cita-lista"),
        {
            "documento": documento.pk,
            "modelo": "core.causa",
            "object_id": str(causa.pk),
        },
        format="json",
    )
    assert resp_crear.status_code == HTTPStatus.CREATED
    cita_id = resp_crear.json()["id"]
    assert resp_crear.json()["modelo"] == "core.causa"
    assert resp_crear.json()["titulo_citado"] == "Ley 24240"

    # 2. Abogado no asignado del mismo estudio NO puede citar ni ver citas.
    api_client.force_authenticate(otro_abogado_mismo_estudio)
    assert (
        api_client.post(
            reverse("fuentes_api:cita-lista"),
            {
                "documento": documento.pk,
                "modelo": "core.causa",
                "object_id": str(causa.pk),
            },
            format="json",
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(
            reverse("fuentes_api:cita-lista"),
            {"modelo": "core.causa", "object_id": str(causa.pk)},
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(reverse("fuentes_api:cita-detalle", args=[cita_id])).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert api_client.get(reverse("fuentes_api:cita-lista")).json()["results"] == []

    # 3. Abogado de otro estudio NO puede citar ni ver citas.
    api_client.force_authenticate(abogado_otro_estudio)
    assert (
        api_client.get(
            reverse("fuentes_api:cita-lista"),
            {"modelo": "core.causa", "object_id": str(causa.pk)},
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.get(reverse("fuentes_api:cita-detalle", args=[cita_id])).status_code
        == HTTPStatus.FORBIDDEN
    )

    # 4. Usuario asignado con rol Lectura puede ver citas, pero NO crear ni borrar.
    api_client.force_authenticate(lectura_asignado)
    resp_ver = api_client.get(
        reverse("fuentes_api:cita-lista"),
        {"modelo": "core.causa", "object_id": str(causa.pk)},
    )
    assert resp_ver.status_code == HTTPStatus.OK
    assert len(resp_ver.json()["results"]) == 1
    assert (
        api_client.get(reverse("fuentes_api:cita-detalle", args=[cita_id])).status_code
        == HTTPStatus.OK
    )
    assert (
        api_client.post(
            reverse("fuentes_api:cita-lista"),
            {
                "documento": documento.pk,
                "modelo": "core.causa",
                "object_id": str(causa.pk),
            },
            format="json",
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api_client.delete(
            reverse("fuentes_api:cita-detalle", args=[cita_id]),
        ).status_code
        == HTTPStatus.FORBIDDEN
    )

    # 5. Abogado asignado con causas.editar sí puede eliminarla.
    api_client.force_authenticate(user)
    resp_del = api_client.delete(reverse("fuentes_api:cita-detalle", args=[cita_id]))
    assert resp_del.status_code == HTTPStatus.NO_CONTENT
    assert not Cita.objects.filter(pk=cita_id).exists()
