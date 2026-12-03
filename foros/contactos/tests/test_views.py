from __future__ import annotations

from http import HTTPStatus

import pytest
from django.urls import reverse

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import DatosCliente

pytestmark = pytest.mark.django_db


def _datos_cliente(**cambios) -> dict[str, str]:
    datos = {
        "tipo": TipoContacto.CLIENTE,
        "nombre": "Pérez, Juan",
        "notas": "",
        "activo": "on",
        "dni": "30111222",
        "cuil": "",
        "empleadora": "",
        "domicilios-TOTAL_FORMS": "1",
        "domicilios-INITIAL_FORMS": "0",
        "domicilios-MIN_NUM_FORMS": "0",
        "domicilios-MAX_NUM_FORMS": "1000",
        "domicilios-0-tipo": "real",
        "domicilios-0-calle": "San Martín",
        "domicilios-0-numero": "123",
        "domicilios-0-piso": "",
        "domicilios-0-departamento": "",
        "domicilios-0-localidad": "Río Gallegos",
        "domicilios-0-provincia": "Santa Cruz",
        "domicilios-0-codigo_postal": "",
        "medios-TOTAL_FORMS": "1",
        "medios-INITIAL_FORMS": "0",
        "medios-MIN_NUM_FORMS": "0",
        "medios-MAX_NUM_FORMS": "1000",
        "medios-0-tipo": "telefono",
        "medios-0-valor": "2966-123456",
        "medios-0-etiqueta": "",
    }
    datos.update(cambios)
    return datos


def test_anonimo_es_redirigido_al_login(client) -> None:
    respuesta = client.get(reverse("contactos:lista"))

    assert respuesta.status_code == HTTPStatus.FOUND
    assert reverse("account_login") in respuesta["Location"]


def test_lista_muestra_contactos(client, user) -> None:
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    client.force_login(user)

    respuesta = client.get(reverse("contactos:lista"))

    assert respuesta.status_code == HTTPStatus.OK
    assert "Pérez, Juan" in respuesta.content.decode()


def test_filtro_htmx_devuelve_solo_la_tabla(client, user) -> None:
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    Contacto.objects.create(tipo=TipoContacto.PERITO, nombre="Gómez, Ana")
    client.force_login(user)

    respuesta = client.get(
        reverse("contactos:lista"),
        {"q": "Pérez"},
        HTTP_HX_REQUEST="true",
    )

    contenido = respuesta.content.decode()
    assert respuesta.status_code == HTTPStatus.OK
    assert "Pérez, Juan" in contenido
    assert "Gómez, Ana" not in contenido
    assert "<html" not in contenido


def test_filtro_por_tipo(client, user) -> None:
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    Contacto.objects.create(tipo=TipoContacto.PERITO, nombre="Gómez, Ana")
    client.force_login(user)

    respuesta = client.get(reverse("contactos:lista"), {"tipo": "perito"})

    assert "Gómez, Ana" in respuesta.content.decode()
    assert "Pérez, Juan" not in respuesta.content.decode()


def test_crear_cliente_con_detalle_y_domicilio(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(reverse("contactos:crear"), _datos_cliente())

    assert respuesta.status_code == HTTPStatus.FOUND
    contacto = Contacto.objects.get(nombre="Pérez, Juan")
    assert contacto.tipo == TipoContacto.CLIENTE
    assert contacto.creado_por == user
    assert contacto.cliente.dni == "30111222"
    assert contacto.domicilios.get().calle == "San Martín"
    assert contacto.medios.get().valor == "2966-123456"


def test_crear_sin_nombre_no_guarda(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(reverse("contactos:crear"), _datos_cliente(nombre=""))

    assert respuesta.status_code == HTTPStatus.OK
    assert not Contacto.objects.exists()


def test_editar_conserva_el_tipo(client, user) -> None:
    contacto = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    DatosCliente.objects.create(contacto=contacto, dni="30111222")
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:editar", args=[contacto.pk]),
        _datos_cliente(nombre="Pérez, Juan Carlos"),
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    contacto.refresh_from_db()
    assert contacto.nombre == "Pérez, Juan Carlos"
    assert contacto.tipo == TipoContacto.CLIENTE


def test_eliminar_contacto(client, user) -> None:
    contacto = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    client.force_login(user)

    respuesta = client.post(reverse("contactos:eliminar", args=[contacto.pk]))

    assert respuesta.status_code == HTTPStatus.FOUND
    assert not Contacto.objects.filter(pk=contacto.pk).exists()


def test_desactivar_contacto(client, user) -> None:
    contacto = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    client.force_login(user)

    client.post(reverse("contactos:cambiar_estado", args=[contacto.pk]))

    contacto.refresh_from_db()
    assert contacto.activo is False


def test_formulario_de_juzgado_ofrece_secretarias(client, user) -> None:
    client.force_login(user)

    respuesta = client.get(reverse("contactos:crear"), {"tipo": TipoContacto.JUZGADO})

    assert respuesta.status_code == HTTPStatus.OK
    assert "Secretarías" in respuesta.content.decode()


def test_crear_abogado_con_matricula(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:crear"),
        {
            "tipo": TipoContacto.ABOGADO,
            "nombre": "Gómez, Ana",
            "notas": "",
            "activo": "on",
            "domicilios-TOTAL_FORMS": "0",
            "domicilios-INITIAL_FORMS": "0",
            "domicilios-MIN_NUM_FORMS": "0",
            "domicilios-MAX_NUM_FORMS": "1000",
            "medios-TOTAL_FORMS": "0",
            "medios-INITIAL_FORMS": "0",
            "medios-MIN_NUM_FORMS": "0",
            "medios-MAX_NUM_FORMS": "1000",
            "matriculas-TOTAL_FORMS": "1",
            "matriculas-INITIAL_FORMS": "0",
            "matriculas-MIN_NUM_FORMS": "0",
            "matriculas-MAX_NUM_FORMS": "1000",
            "matriculas-0-colegio": "Colegio de Abogados de Santa Cruz",
            "matriculas-0-jurisdiccion": "Santa Cruz",
            "matriculas-0-tomo": "IV",
            "matriculas-0-folio": "123",
        },
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    abogado = Contacto.objects.get(nombre="Gómez, Ana")
    assert abogado.matriculas.get().tomo == "IV"


def test_crear_juzgado_con_secretaria(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:crear"),
        {
            "tipo": TipoContacto.JUZGADO,
            "nombre": "Juzgado Civil 1",
            "notas": "",
            "activo": "on",
            "instancia": "Primera",
            "fuero": "Civil",
            "domicilios-TOTAL_FORMS": "0",
            "domicilios-INITIAL_FORMS": "0",
            "domicilios-MIN_NUM_FORMS": "0",
            "domicilios-MAX_NUM_FORMS": "1000",
            "medios-TOTAL_FORMS": "0",
            "medios-INITIAL_FORMS": "0",
            "medios-MIN_NUM_FORMS": "0",
            "medios-MAX_NUM_FORMS": "1000",
            "secretarias-TOTAL_FORMS": "1",
            "secretarias-INITIAL_FORMS": "0",
            "secretarias-MIN_NUM_FORMS": "0",
            "secretarias-MAX_NUM_FORMS": "1000",
            "secretarias-0-nombre": "Secretaría 1",
            "secretarias-0-email": "",
            "secretarias-0-telefono": "",
        },
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    juzgado = Contacto.objects.get(nombre="Juzgado Civil 1")
    assert juzgado.secretarias.get().nombre == "Secretaría 1"
