"""Pruebas del orden del listado de causas."""

from __future__ import annotations

from datetime import date

import pytest
from django.urls import reverse

from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


def _causa(
    numero: str,
    fecha: date | None,
    *,
    caratula: str = "",
    estado: str = "",
) -> Causa:
    return Causa.objects.create(
        tipo=TipoCausa.JUDICIAL,
        numero=numero,
        caratula=caratula or f"Causa {numero}",
        estado=estado,
        fecha_ult_mov=fecha,
    )


def _numeros(respuesta) -> list[str]:
    return [causa.numero for causa in respuesta.context["pagina"].object_list]


def test_lista_ordena_por_ultimo_movimiento_y_deja_sin_fecha_al_final(
    client,
    user,
) -> None:
    client.force_login(user)
    _causa("vieja", date(2026, 1, 1))
    _causa("sin-fecha", None)
    _causa("nueva", date(2026, 12, 4))

    respuesta = client.get(reverse("core:causa_lista"))

    assert _numeros(respuesta) == ["nueva", "vieja", "sin-fecha"]


def test_empate_de_fecha_desempata_por_id_descendente(client, user) -> None:
    client.force_login(user)
    _causa("primera", date(2026, 12, 4))
    _causa("segunda", date(2026, 12, 4))

    respuesta = client.get(reverse("core:causa_lista"))

    assert _numeros(respuesta) == ["segunda", "primera"]


def test_ordena_por_ultimo_movimiento_ascendente(client, user) -> None:
    client.force_login(user)
    _causa("vieja", date(2026, 1, 1))
    _causa("sin-fecha", None)
    _causa("nueva", date(2026, 12, 4))

    respuesta = client.get(reverse("core:causa_lista"), {"orden": "movimiento_asc"})

    assert _numeros(respuesta) == ["vieja", "nueva", "sin-fecha"]


def test_ordena_por_numero(client, user) -> None:
    client.force_login(user)
    _causa("100/2026", None)
    _causa("20/2026", None)
    _causa("3/2026", None)

    ascendente = client.get(reverse("core:causa_lista"), {"orden": "numero_asc"})
    descendente = client.get(reverse("core:causa_lista"), {"orden": "numero_desc"})

    assert _numeros(ascendente) == ["100/2026", "20/2026", "3/2026"]
    assert _numeros(descendente) == ["3/2026", "20/2026", "100/2026"]


def test_ordena_por_caratula(client, user) -> None:
    client.force_login(user)
    _causa("1", None, caratula="Zeta")
    _causa("2", None, caratula="Alfa")
    _causa("3", None, caratula="Beta")

    ascendente = client.get(reverse("core:causa_lista"), {"orden": "caratula_asc"})
    descendente = client.get(reverse("core:causa_lista"), {"orden": "caratula_desc"})

    assert _numeros(ascendente) == ["2", "3", "1"]
    assert _numeros(descendente) == ["1", "3", "2"]


def test_ordena_por_estado(client, user) -> None:
    client.force_login(user)
    _causa("1", None, estado="En trámite")
    _causa("2", None, estado="Archivada")
    _causa("3", None, estado="Iniciada")

    respuesta = client.get(reverse("core:causa_lista"), {"orden": "estado_asc"})

    assert _numeros(respuesta) == ["2", "1", "3"]


def test_orden_invalido_vuelve_al_orden_por_defecto(client, user) -> None:
    client.force_login(user)
    _causa("vieja", date(2026, 1, 1))
    _causa("nueva", date(2026, 12, 4))

    respuesta = client.get(
        reverse("core:causa_lista"),
        {"orden": "numero; drop table"},
    )

    assert respuesta.context["orden"] == "movimiento_desc"
    assert _numeros(respuesta) == ["nueva", "vieja"]


def test_el_orden_se_conserva_con_los_filtros(client, user) -> None:
    client.force_login(user)
    _causa("123/2026", date(2026, 1, 1))
    _causa("999/2026", date(2026, 12, 4))

    respuesta = client.get(
        reverse("core:causa_lista"),
        {"q": "2026", "orden": "numero_asc"},
    )

    assert respuesta.context["orden"] == "numero_asc"
    assert _numeros(respuesta) == ["123/2026", "999/2026"]


def test_lista_muestra_la_fecha_del_ultimo_movimiento(client, user) -> None:
    client.force_login(user)
    _causa("con-fecha", date(2026, 12, 4))
    _causa("sin-fecha", None)

    contenido = client.get(reverse("core:causa_lista")).content.decode()

    assert "Último movimiento" in contenido
    assert "04/12/2026" in contenido
    assert "—" in contenido


def test_selector_de_orden_muestra_la_opcion_elegida(client, user) -> None:
    client.force_login(user)

    contenido = client.get(
        reverse("core:causa_lista"),
        {"orden": "numero_asc"},
    ).content.decode()

    assert 'value="numero_asc" selected' in contenido
