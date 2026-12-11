"""Pruebas del widget de expedientes recientes del dashboard general."""

from __future__ import annotations

from datetime import date
from http import HTTPStatus

import pytest
from django.urls import reverse

from foros.siped.models import Expediente

pytestmark = pytest.mark.django_db

USUARIO_SIPED = "20288216828"
LIMITE_RECIENTES = 8


def _expediente(
    numero: str,
    fecha: date | None,
    *,
    usuario: str = USUARIO_SIPED,
    origen: str = "PRIVADO",
) -> Expediente:
    return Expediente.objects.create(
        usuario_asignado=usuario,
        numero_expediente=numero,
        caratula=f"CARATULA {numero}",
        fecha_ult_mov=fecha,
        origen=origen,
    )


@pytest.fixture
def cliente_con_siped(client, user):
    client.force_login(user)
    session = client.session
    session["siped_username"] = USUARIO_SIPED
    session.save()
    return client


def test_dashboard_muestra_los_expedientes_de_la_sesion_siped(
    cliente_con_siped,
) -> None:
    _expediente("10855/2026", date(2026, 12, 4))

    respuesta = cliente_con_siped.get(reverse("dashboard"))

    assert respuesta.status_code == HTTPStatus.OK
    numeros = [
        expediente.numero_expediente
        for expediente in respuesta.context["expedientes_recientes"]
    ]
    assert numeros == ["10855/2026"]
    assert "10855/2026" in respuesta.content.decode()


def test_dashboard_no_usa_el_username_de_django(client, user) -> None:
    client.force_login(user)
    _expediente(user.username, date(2026, 12, 4))

    respuesta = client.get(reverse("dashboard"))

    assert list(respuesta.context["expedientes_recientes"]) == []
    assert respuesta.context["total_expedientes"] == 0


def test_dashboard_no_mezcla_expedientes_de_otro_usuario_siped(
    cliente_con_siped,
) -> None:
    _expediente("propio", date(2026, 12, 4))
    _expediente("ajeno", date(2026, 12, 5), usuario="otro")

    respuesta = cliente_con_siped.get(reverse("dashboard"))

    numeros = [
        expediente.numero_expediente
        for expediente in respuesta.context["expedientes_recientes"]
    ]
    assert numeros == ["propio"]


def test_dashboard_solo_incluye_expedientes_privados(cliente_con_siped) -> None:
    _expediente("privado", date(2026, 12, 4))
    _expediente("publico", date(2026, 12, 5), origen="PUBLICO")

    respuesta = cliente_con_siped.get(reverse("dashboard"))

    numeros = [
        expediente.numero_expediente
        for expediente in respuesta.context["expedientes_recientes"]
    ]
    assert numeros == ["privado"]
    assert respuesta.context["total_expedientes"] == 1


def test_dashboard_ordena_por_fecha_y_deja_los_sin_fecha_al_final(
    cliente_con_siped,
) -> None:
    _expediente("sin-fecha", None)
    _expediente("viejo", date(2026, 1, 1))
    _expediente("nuevo", date(2026, 12, 4))

    respuesta = cliente_con_siped.get(reverse("dashboard"))

    numeros = [
        expediente.numero_expediente
        for expediente in respuesta.context["expedientes_recientes"]
    ]
    assert numeros == ["nuevo", "viejo", "sin-fecha"]


def test_dashboard_muestra_ocho_y_cuenta_todos(cliente_con_siped) -> None:
    cantidad = 10
    for dia in range(1, cantidad + 1):
        _expediente(f"{dia:02d}/2026", date(2026, 1, dia))

    respuesta = cliente_con_siped.get(reverse("dashboard"))

    assert len(respuesta.context["expedientes_recientes"]) == LIMITE_RECIENTES
    assert respuesta.context["total_expedientes"] == cantidad


def test_dashboard_sin_sesion_siped_no_muestra_expedientes(client, user) -> None:
    client.force_login(user)
    _expediente("privado", date(2026, 12, 4))

    respuesta = client.get(reverse("dashboard"))

    assert list(respuesta.context["expedientes_recientes"]) == []
    assert respuesta.context["total_expedientes"] == 0


def test_dashboard_con_expedientes_no_muestra_el_placeholder(
    cliente_con_siped,
) -> None:
    _expediente("10855/2026", date(2026, 12, 4))

    contenido = cliente_con_siped.get(reverse("dashboard")).content.decode()

    assert "Sincronice expedientes" not in contenido


def test_dashboard_sin_sesion_siped_invita_a_iniciar_sesion(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("dashboard")).content.decode()

    assert reverse("siped:login") in contenido


def test_dashboard_enlaza_ver_todas_con_el_listado_de_causas(
    cliente_con_siped,
) -> None:
    contenido = cliente_con_siped.get(reverse("dashboard")).content.decode()

    assert f'href="{reverse("core:causa_lista")}" class="f-link"' in contenido
