from __future__ import annotations

from http import HTTPStatus

import pytest
from django import forms
from django.urls import reverse

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import DatosCliente
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import RolContacto

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="123/2026")


def _datos_cliente(**cambios) -> dict[str, str]:
    datos = {
        "tipo": TipoContacto.CLIENTE,
        "nombre": "Pérez, Juan",
        "notas": "",
        "activo": "on",
        "dni": "30111222",
        "cuil": "",
        "empleadora_nombre": "",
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


def test_contacto_admite_varios_domicilios(client, user) -> None:
    client.force_login(user)
    datos = _datos_cliente()
    datos.update(
        {
            "domicilios-TOTAL_FORMS": "2",
            "domicilios-1-tipo": "electronico",
            "domicilios-1-calle": "DNI 30.111.222",
            "domicilios-1-numero": "",
            "domicilios-1-piso": "",
            "domicilios-1-departamento": "",
            "domicilios-1-localidad": "",
            "domicilios-1-provincia": "",
            "domicilios-1-codigo_postal": "",
        },
    )

    respuesta = client.post(reverse("contactos:crear"), datos)

    assert respuesta.status_code == HTTPStatus.FOUND
    contacto = Contacto.objects.get(nombre="Pérez, Juan")
    assert contacto.domicilios.count() == 2  # noqa: PLR2004
    electronico = contacto.domicilios.get(tipo="electronico")
    assert electronico.calle == "DNI 30.111.222"


def test_contacto_admite_varios_medios(client, user) -> None:
    client.force_login(user)
    datos = _datos_cliente()
    datos.update(
        {
            "medios-TOTAL_FORMS": "2",
            "medios-1-tipo": "email",
            "medios-1-valor": "juan@example.com",
            "medios-1-etiqueta": "particular",
        },
    )

    respuesta = client.post(reverse("contactos:crear"), datos)

    assert respuesta.status_code == HTTPStatus.FOUND
    contacto = Contacto.objects.get(nombre="Pérez, Juan")
    assert contacto.medios.count() == 2  # noqa: PLR2004
    assert contacto.medios.filter(tipo="email").get().valor == "juan@example.com"


def test_empleadora_es_un_campo_de_texto(client, user) -> None:
    Contacto.objects.create(tipo=TipoContacto.TERCERO, nombre="ACME S.A.")
    client.force_login(user)

    respuesta = client.get(reverse("contactos:crear"))

    formulario = respuesta.context["detalle_form"]
    assert isinstance(formulario.fields["empleadora_nombre"].widget, forms.TextInput)
    contenido = respuesta.content.decode()
    assert 'name="empleadora_nombre"' in contenido
    assert '<datalist id="empleadoras-terceros">' in contenido
    assert "ACME S.A." in contenido


def test_crear_cliente_crea_empleadora_desde_texto(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:crear"),
        _datos_cliente(empleadora_nombre="ACME S.A."),
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    cliente = Contacto.objects.get(nombre="Pérez, Juan")
    empleadora = Contacto.objects.get(
        tipo=TipoContacto.TERCERO,
        nombre="ACME S.A.",
    )
    assert cliente.cliente.empleadora == empleadora
    assert empleadora.creado_por == user
    assert empleadora.actualizado_por == user


def test_crear_cliente_reutiliza_empleadora_existente(client, user) -> None:
    empleadora = Contacto.objects.create(
        tipo=TipoContacto.TERCERO,
        nombre="ACME S.A.",
    )
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:crear"),
        _datos_cliente(empleadora_nombre="acme s.a."),
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    cliente = Contacto.objects.get(nombre="Pérez, Juan")
    assert cliente.cliente.empleadora == empleadora
    assert Contacto.objects.filter(tipo=TipoContacto.TERCERO).count() == 1


def test_editar_cliente_precarga_empleadora_como_texto(client, user) -> None:
    empleadora = Contacto.objects.create(
        tipo=TipoContacto.TERCERO,
        nombre="ACME S.A.",
    )
    cliente = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    DatosCliente.objects.create(contacto=cliente, empleadora=empleadora)
    client.force_login(user)

    respuesta = client.get(reverse("contactos:editar", args=[cliente.pk]))

    formulario = respuesta.context["detalle_form"]
    assert formulario.initial["empleadora_nombre"] == "ACME S.A."
    assert 'value="ACME S.A."' in respuesta.content.decode()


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


def test_no_se_puede_desactivar_un_juzgado(client, user) -> None:
    juzgado = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    client.force_login(user)

    respuesta = client.post(reverse("contactos:cambiar_estado", args=[juzgado.pk]))

    assert respuesta.status_code == HTTPStatus.NOT_FOUND
    juzgado.refresh_from_db()
    assert juzgado.activo is True


def test_el_formulario_de_juzgado_no_ofrece_activo(client, user) -> None:
    juzgado = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    client.force_login(user)

    respuesta = client.get(reverse("contactos:editar", args=[juzgado.pk]))

    assert respuesta.status_code == HTTPStatus.OK
    assert 'name="activo"' not in respuesta.content.decode()


def test_editar_contacto_permite_cambiar_el_tipo(client, user) -> None:
    contacto = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    DatosCliente.objects.create(contacto=contacto, dni="30111222")
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:editar", args=[contacto.pk]),
        _datos_cliente(tipo=TipoContacto.PERITO, especialidad="Civil"),
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    contacto.refresh_from_db()
    assert contacto.tipo == TipoContacto.PERITO
    assert contacto.perito.especialidad == "Civil"
    assert DatosCliente.objects.filter(contacto=contacto).exists()

    detalle = client.get(
        reverse("contactos:detalle", args=[contacto.pk]),
    ).content.decode()
    assert "30111222" not in detalle
    assert "Civil" in detalle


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


def test_formulario_modal_desde_causa(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.get(
        reverse("contactos:crear"),
        {"modal": "1", "causa": causa.pk},
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.OK
    contenido = respuesta.content.decode()
    assert "<html" not in contenido
    assert "Rol en la causa" in contenido


def test_crear_contacto_desde_causa_lo_vincula(client, user, causa) -> None:
    rol = RolContacto.objects.create(nombre="Patrocinante")
    client.force_login(user)
    datos = _datos_cliente()
    datos["rol"] = str(rol.pk)

    respuesta = client.post(
        reverse("contactos:crear") + f"?modal=1&causa={causa.pk}",
        datos,
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.NO_CONTENT
    assert respuesta["HX-Redirect"] == reverse(
        "core:causa_detalle",
        args=[causa.pk],
    )
    contacto = Contacto.objects.get(nombre="Pérez, Juan")
    assert CausaContacto.objects.filter(
        causa=causa,
        contacto=contacto,
        rol=rol,
    ).exists()


def test_crear_contacto_desde_causa_exige_rol(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:crear") + f"?modal=1&causa={causa.pk}",
        _datos_cliente(),
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.OK
    assert not Contacto.objects.exists()
    assert respuesta.context["rol_form"].errors


def test_editar_contacto_desde_causa(client, user, causa) -> None:
    contacto = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
    )
    DatosCliente.objects.create(contacto=contacto, dni="30111222")
    client.force_login(user)

    respuesta = client.post(
        reverse("contactos:editar", args=[contacto.pk]) + f"?modal=1&causa={causa.pk}",
        _datos_cliente(nombre="Pérez, Juan Carlos"),
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.NO_CONTENT
    assert respuesta["HX-Redirect"] == reverse(
        "core:causa_detalle",
        args=[causa.pk],
    )
    contacto.refresh_from_db()
    assert contacto.nombre == "Pérez, Juan Carlos"


def test_crear_contacto_desde_causa_sin_htmx_redirige(client, user, causa) -> None:
    rol = RolContacto.objects.create(nombre="Patrocinante")
    client.force_login(user)
    datos = _datos_cliente()
    datos["rol"] = str(rol.pk)

    respuesta = client.post(
        reverse("contactos:crear") + f"?modal=1&causa={causa.pk}",
        datos,
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    assert respuesta["Location"] == reverse("core:causa_detalle", args=[causa.pk])


def test_formulario_con_causa_inexistente_da_404(client, user) -> None:
    client.force_login(user)

    respuesta = client.get(
        reverse("contactos:crear"),
        {"modal": "1", "causa": "999999"},
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.NOT_FOUND
