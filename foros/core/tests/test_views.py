from __future__ import annotations

from datetime import UTC
from datetime import datetime
from http import HTTPStatus

import pytest
from django.urls import reverse

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import ColorTablero
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CausaUsuario
from foros.core.models import CeldaTablero
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.siped.models import Expediente
from foros.siped.models import Movimiento

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa(user) -> Causa:
    causa = Causa.objects.create(
        tipo=TipoCausa.JUDICIAL,
        numero="123/2024",
        caratula="Pérez c/ Estado",
    )
    CausaUsuario.objects.create(causa=causa, usuario=user)
    return causa


def test_anonimo_es_redirigido_al_login(client) -> None:
    respuesta = client.get(reverse("core:causa_lista"))

    assert respuesta.status_code == HTTPStatus.FOUND
    assert reverse("account_login") in respuesta["Location"]


def test_lista_muestra_causas(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_lista"))

    assert respuesta.status_code == HTTPStatus.OK
    assert "123/2024" in respuesta.content.decode()


def test_filtro_por_numero(client, user, causa) -> None:
    Causa.objects.create(tipo=TipoCausa.ADMINISTRATIVA, numero="999/2025")
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_lista"), {"q": "123"})

    contenido = respuesta.content.decode()
    assert "123/2024" in contenido
    assert "999/2025" not in contenido


def test_filtro_por_estado_no_distingue_mayusculas(client, user, causa) -> None:
    causa.estado = "PUBLICADO"
    causa.save(update_fields=["estado"])
    Causa.objects.create(
        tipo=TipoCausa.JUDICIAL,
        numero="999/2025",
        estado="A DESPACHO",
    )
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_lista"), {"estado": "publicado"})

    contenido = respuesta.content.decode()
    assert "123/2024" in contenido
    assert "999/2025" not in contenido


def test_filtro_por_juzgado(client, user, causa) -> None:
    juzgado = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    causa.juzgado = juzgado
    causa.save(update_fields=["juzgado"])
    Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="999/2025")
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_lista"), {"juzgado": str(juzgado.pk)})

    contenido = respuesta.content.decode()
    assert "123/2024" in contenido
    assert "999/2025" not in contenido


def test_el_filtro_de_estado_ofrece_los_valores_reales(client, user, causa) -> None:
    causa.estado = "PUBLICADO"
    causa.save(update_fields=["estado"])
    Causa.objects.create(
        tipo=TipoCausa.JUDICIAL,
        numero="999/2025",
        estado="A DESPACHO",
    )
    client.force_login(user)

    contenido = client.get(reverse("core:causa_lista")).content.decode()

    assert '<select class="form-select" id="estado" name="estado">' in contenido
    assert 'value="PUBLICADO"' in contenido
    assert 'value="A DESPACHO"' in contenido
    assert "En trámite" not in contenido
    assert 'id="estados-causa-filtro"' not in contenido


def test_el_filtro_de_juzgado_omite_los_que_no_tienen_causas(
    client,
    user,
    causa,
) -> None:
    con_causas = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Con causas",
    )
    Contacto.objects.create(tipo=TipoContacto.JUZGADO, nombre="Sin causas")
    causa.juzgado = con_causas
    causa.save(update_fields=["juzgado"])
    client.force_login(user)

    contenido = client.get(reverse("core:causa_lista")).content.decode()

    assert "Con causas" in contenido
    assert "Sin causas" not in contenido


def test_filtro_solo_mias(client, user, causa) -> None:
    ajena = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="999/2025")
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_lista"), {"mias": "1"})

    contenido = respuesta.content.decode()
    assert "123/2024" in contenido
    assert ajena.numero not in contenido


def test_filtro_htmx_devuelve_solo_la_tabla(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.get(
        reverse("core:causa_lista"),
        {"q": "123"},
        HTTP_HX_REQUEST="true",
    )

    contenido = respuesta.content.decode()
    assert respuesta.status_code == HTTPStatus.OK
    assert "123/2024" in contenido
    assert "<html" not in contenido


def test_formulario_de_causa_se_renderiza(client, user) -> None:
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_crear"))

    assert respuesta.status_code == HTTPStatus.OK
    assert "Nueva causa" in respuesta.content.decode()


def test_crear_causa(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("core:causa_crear"),
        {
            "tipo": TipoCausa.ADMINISTRATIVA,
            "numero": "45/2026",
            "caratula": "Expediente administrativo",
            "estado": "En trámite",
            "notas": "",
            "juzgado": "",
            "secretaria": "",
            "organismo": "",
        },
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    causa = Causa.objects.get(numero="45/2026")
    assert causa.tipo == TipoCausa.ADMINISTRATIVA
    assert causa.creado_por == user


def test_detalle_muestra_contactos(client, user, causa) -> None:
    abogado = Contacto.objects.create(
        tipo=TipoContacto.ABOGADO,
        nombre="Gómez, Ana",
    )
    rol = RolContacto.objects.create(nombre="Patrocinante")
    CausaContacto.objects.create(causa=causa, contacto=abogado, rol=rol)
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    contenido = respuesta.content.decode()
    assert "Gómez, Ana" in contenido
    assert "Patrocinante" in contenido
    assert reverse("contactos:editar", args=[abogado.pk]) in contenido


def test_detalle_ofrece_modal_para_contactos(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    contenido = respuesta.content.decode()
    assert "Nuevo contacto" in contenido
    assert 'id="modal-contacto"' in contenido


def test_agregar_contacto_por_htmx(client, user, causa) -> None:
    abogado = Contacto.objects.create(
        tipo=TipoContacto.ABOGADO,
        nombre="Gómez, Ana",
    )
    rol = RolContacto.objects.create(nombre="Patrocinante")
    client.force_login(user)

    respuesta = client.post(
        reverse("core:causa_contacto_agregar", args=[causa.pk]),
        {"contacto": abogado.pk, "rol": rol.pk},
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.OK
    assert CausaContacto.objects.filter(causa=causa, contacto=abogado).exists()
    contenido = respuesta.content.decode()
    assert "Gómez, Ana" in contenido
    assert "<html" not in contenido


def test_quitar_contacto_por_htmx(client, user, causa) -> None:
    abogado = Contacto.objects.create(
        tipo=TipoContacto.ABOGADO,
        nombre="Gómez, Ana",
    )
    rol = RolContacto.objects.create(nombre="Patrocinante")
    vinculo = CausaContacto.objects.create(causa=causa, contacto=abogado, rol=rol)
    client.force_login(user)

    respuesta = client.post(
        reverse("core:causa_contacto_quitar", args=[causa.pk, vinculo.pk]),
        HTTP_HX_REQUEST="true",
    )

    assert respuesta.status_code == HTTPStatus.OK
    assert not CausaContacto.objects.filter(pk=vinculo.pk).exists()


def test_eliminar_causa(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.post(reverse("core:causa_eliminar", args=[causa.pk]))

    assert respuesta.status_code == HTTPStatus.FOUND
    assert not Causa.objects.filter(pk=causa.pk).exists()


def test_agregar_cuenta_externa_propia(client, user) -> None:
    sistema = SistemaExterno.objects.create(codigo="siped", nombre="SIPED")
    client.force_login(user)

    respuesta = client.post(
        reverse("core:cuentas"),
        {"sistema": sistema.pk, "identificador": "jperez"},
    )

    assert respuesta.status_code == HTTPStatus.FOUND
    assert CuentaExterna.objects.filter(usuario=user, identificador="jperez").exists()


def test_eliminar_cuenta_externa(client, user) -> None:
    sistema = SistemaExterno.objects.create(codigo="siped", nombre="SIPED")
    cuenta = CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema,
        identificador="jperez",
    )
    client.force_login(user)

    respuesta = client.post(reverse("core:cuenta_eliminar", args=[cuenta.pk]))

    assert respuesta.status_code == HTTPStatus.FOUND
    assert not CuentaExterna.objects.filter(pk=cuenta.pk).exists()


def test_detalle_causa_con_movimientos_siped(client, user) -> None:
    expediente = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="999/2026",
        caratula="PEREZ C/ GOMEZ S/ DAÑOS",
    )
    Movimiento.objects.create(
        expediente=expediente,
        tipo="Providencia",
        descripcion="Téngase presente lo manifestado.",
        fecha_publicacion=datetime(2026, 12, 10, 10, 0, tzinfo=UTC),
    )
    causa = Causa.objects.get(referencia_externa=str(expediente.pk))
    user.is_superuser = True
    user.save(update_fields=["is_superuser"])
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    assert respuesta.status_code == HTTPStatus.OK
    assert respuesta.context["tab_inicial"] == "movimientos"
    contenido = respuesta.content.decode()
    assert "Téngase presente lo manifestado." in contenido


def test_detalle_causa_sin_siped_abre_en_eventos(client, user, causa) -> None:
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    assert respuesta.status_code == HTTPStatus.OK
    assert respuesta.context["tab_inicial"] == "eventos"
    contenido = respuesta.content.decode()
    assert (
        "no está vinculada a un expediente sincronizado de un sistema externo"
        in contenido
    )


def test_eliminar_causa_informa_registros_asociados(client, user, causa) -> None:
    CeldaTablero.objects.create(
        causa=causa,
        titulo="Pendiente asociado",
        color=ColorTablero.ROJO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_eliminar", args=[causa.pk]))

    assert respuesta.status_code == HTTPStatus.OK
    contenido = respuesta.content.decode()
    assert "1 pendiente del tablero" in contenido


def test_detalle_causa_muestra_pestana_pendientes_y_link_limpio(
    client,
    user,
    causa,
) -> None:
    CeldaTablero.objects.create(
        causa=causa,
        titulo="Presentar alegato",
        color=ColorTablero.ROJO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    assert respuesta.status_code == HTTPStatus.OK
    contenido = respuesta.content.decode()
    assert 'id="tab-btn-pendientes"' in contenido
    assert "Presentar alegato" in contenido
    assert f"{reverse('core:tablero_causas')}?causa={causa.pk}" in contenido
    assert "localStorage.setItem('tablero_causa_activa'" not in contenido


def test_detalle_causa_badge_pendientes_muestra_solo_activos(
    client,
    user,
    causa,
) -> None:
    CeldaTablero.objects.create(
        causa=causa,
        titulo="Urgente",
        color=ColorTablero.ROJO,
    )
    CeldaTablero.objects.create(
        causa=causa,
        titulo="Hecho",
        color=ColorTablero.VERDE,
    )
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    assert respuesta.status_code == HTTPStatus.OK
    contenido = respuesta.content.decode()
    assert 'aria-label="1 pendiente activo">1</span>' in contenido


def test_causa_lista_htmx_actualiza_limpiar_filtros_por_oob(
    client,
    user,
    causa,
) -> None:
    client.force_login(user)

    con_filtro = client.get(
        reverse("core:causa_lista"),
        {"q": "123"},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert 'id="causas-limpiar-filtros" hx-swap-oob="outerHTML"' in con_filtro
    assert "Limpiar filtros" in con_filtro

    sin_filtro = client.get(
        reverse("core:causa_lista"),
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert 'id="causas-limpiar-filtros" hx-swap-oob="outerHTML"' in sin_filtro
    assert "Limpiar filtros" not in sin_filtro
