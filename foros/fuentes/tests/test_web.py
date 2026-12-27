from __future__ import annotations

from http import HTTPStatus
from unittest.mock import MagicMock

import pytest
from django.core.cache import cache
from django.urls import reverse

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.models import Causa
from foros.core.models import CausaUsuario
from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.permisos_catalogo import ROL_LECTURA
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


@pytest.fixture
def documento() -> Documento:
    return Documento.objects.create(
        fuente="infoleg",
        id_externo="24240",
        titulo="Ley 24240",
        resumen="Protección de los consumidores.",
        texto="Texto completo de la ley.",
        url="https://www.infoleg.gob.ar/24240",
    )


def _crear_cliente(estudio):
    contacto = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Web",
    )
    return UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto,
        rol=estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE),
    )


def test_vistas_web_bloquean_anonimo_y_cliente(client, user, documento) -> None:
    assert client.get(reverse("fuentes:buscar")).status_code == HTTPStatus.FOUND

    cliente = _crear_cliente(user.estudio)
    client.force_login(cliente)
    assert client.get(reverse("fuentes:buscar")).status_code == HTTPStatus.FORBIDDEN
    assert client.get(reverse("fuentes:catalogo")).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.get(
            reverse("fuentes:documento_detalle", args=[documento.pk]),
        ).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_busqueda_web_local_htmx_enlace_y_error_vivo(
    client,
    user,
    documento,
    monkeypatch,
) -> None:
    client.force_login(user)

    resp = client.get(reverse("fuentes:buscar"), {"q": "consumidor"})
    assert resp.status_code == HTTPStatus.OK
    assert "Ley 24240" in resp.content.decode()

    resp_htmx = client.get(
        reverse("fuentes:buscar"),
        {"q": "consumidor"},
        HTTP_HX_REQUEST="true",
    )
    assert resp_htmx.status_code == HTTPStatus.OK
    contenido_htmx = resp_htmx.content.decode()
    assert "Ley 24240" in contenido_htmx
    assert "<html" not in contenido_htmx

    resp_enlace = client.get(
        reverse("fuentes:buscar"),
        {"q": "amparo", "fuente": "pjn"},
    )
    assert resp_enlace.status_code == HTTPStatus.OK
    assert "https://sj.pjn.gov.ar/" in resp_enlace.content.decode()

    monkeypatch.setattr(
        "foros.fuentes.services.buscar_en_vivo",
        MagicMock(side_effect=FuenteError("Servicio externo caído")),
    )
    resp_err = client.get(
        reverse("fuentes:buscar"),
        {"q": "amparo", "fuente": "juridica"},
    )
    assert resp_err.status_code == HTTPStatus.OK
    assert "Servicio externo caído" in resp_err.content.decode()


def test_catalogo_y_detalle_web(client, user, documento) -> None:
    documento.datos = {
        "voces": ["AMPARO", "CONSUMIDOR"],
        "has_pdf": True,
        "pdf_url": "https://ejemplo.test/fallo.pdf",
    }
    documento.save(update_fields=["datos"])

    client.force_login(user)
    resp_cat = client.get(reverse("fuentes:catalogo"))
    assert resp_cat.status_code == HTTPStatus.OK
    html_cat = resp_cat.content.decode()
    assert "InfoLEG" in html_cat
    assert "TSJ Santa Cruz" in html_cat
    assert "badge-nord-exito" in html_cat
    assert "badge-nord-info" in html_cat
    assert '<div class="card">' not in html_cat

    resp_det = client.get(reverse("fuentes:documento_detalle", args=[documento.pk]))
    assert resp_det.status_code == HTTPStatus.OK
    html_det = resp_det.content.decode()
    assert "Texto completo de la ley." in html_det
    assert "Voces" in html_det
    assert "AMPARO" in html_det
    assert "PDF disponible" in html_det
    assert "Sí" in html_det
    assert 'href="https://ejemplo.test/fallo.pdf"' in html_det


def test_buscar_con_y_sin_causa_preseleccionada(client, user, documento) -> None:
    causa = Causa.objects.create(estudio=user.estudio, numero="205/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)
    client.force_login(user)

    resp_modal = client.get(reverse("fuentes:buscar"), {"q": "consumidor"})
    html_modal = resp_modal.content.decode()
    assert "modal-citar-fuente" in html_modal
    assert "Citar en causa" in html_modal

    resp_causa = client.get(
        reverse("fuentes:buscar"),
        {"q": "consumidor", "causa": str(causa.pk)},
    )
    html_causa = resp_causa.content.decode()
    assert "Citando en causa" in html_causa
    assert "205/2026" in html_causa
    assert "Citar en esta causa" in html_causa
    assert "modal-citar-fuente" not in html_causa


def test_flujo_citar_ver_en_causa_y_eliminar_web(client, user, documento) -> None:
    causa = Causa.objects.create(estudio=user.estudio, numero="200/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)
    no_asignado = UserFactory(estudio=user.estudio)
    lectura = UserFactory(
        estudio=user.estudio,
        rol=user.estudio.obtener_o_crear_rol_predefinido(ROL_LECTURA),
    )
    CausaUsuario.objects.create(causa=causa, usuario=lectura)

    # Crear cita vía web
    client.force_login(user)
    resp_crear = client.post(
        reverse("fuentes:cita_crear"),
        {
            "documento": str(documento.pk),
            "modelo": "core.causa",
            "object_id": str(causa.pk),
            "next": reverse("core:causa_detalle", args=[causa.pk]),
        },
    )
    assert resp_crear.status_code == HTTPStatus.FOUND
    cita = Cita.objects.get(object_id=str(causa.pk))

    # Abogado asignado ve la pestaña de citas jurídicas en causa_detalle
    resp_detalle = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_detalle.status_code == HTTPStatus.OK
    html = resp_detalle.content.decode()
    assert "Citas jurídicas" in html
    assert "Ley 24240" in html
    assert 'data-confirmar="' in html

    # No asignado no ve la pestaña de citas ni puede crear/borrar
    client.force_login(no_asignado)
    resp_no_asig = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert "Citas jurídicas" not in resp_no_asig.content.decode()
    assert (
        client.post(
            reverse("fuentes:cita_crear"),
            {
                "documento": str(documento.pk),
                "modelo": "core.causa",
                "object_id": str(causa.pk),
            },
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.post(
            reverse("fuentes:cita_eliminar", args=[cita.pk]),
        ).status_code
        == HTTPStatus.FORBIDDEN
    )

    # Lectura asignado ve la pestaña pero no el botón Buscar y citar
    client.force_login(lectura)
    resp_lectura = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    html_lectura = resp_lectura.content.decode()
    assert "Citas jurídicas" in html_lectura
    assert "Buscar y citar" not in html_lectura

    # Abogado asignado con causas.editar elimina la cita
    client.force_login(user)
    resp_del = client.post(
        reverse("fuentes:cita_eliminar", args=[cita.pk]),
        {"next": reverse("core:causa_detalle", args=[causa.pk])},
    )
    assert resp_del.status_code == HTTPStatus.FOUND
    assert not Cita.objects.filter(pk=cita.pk).exists()
