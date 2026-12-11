from __future__ import annotations

from datetime import date
from datetime import datetime
from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from foros.agenda.calendario import construir_dia
from foros.agenda.calendario import construir_mes
from foros.agenda.calendario import mes_desde
from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")


def _local(
    anio: int,
    mes: int,
    dia: int,
    hora: int = 10,
    minuto: int = 0,
) -> datetime:
    return datetime(
        anio,
        mes,
        dia,
        hora,
        minuto,
        tzinfo=timezone.get_current_timezone(),
    )


def test_mes_desde_parsea_y_cae_en_el_mes_actual() -> None:
    assert mes_desde("2026-12") == (2026, 12)
    assert mes_desde("cualquier cosa") == (
        timezone.localdate().year,
        timezone.localdate().month,
    )


def test_calendario_cuenta_eventos_y_citas_del_mes(user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia", inicio=_local(2026, 12, 10))
    Cita.objects.create(titulo="Reunión", inicio=_local(2026, 12, 10, hora=15))

    mes = construir_mes(2026, 12, user)
    celdas = {
        celda["fecha"].isoformat(): celda
        for semana in mes["semanas"]
        for celda in semana
    }

    assert celdas["2026-12-10"]["cantidad"] == 2  # noqa: PLR2004
    assert celdas["2026-12-10"]["titulos"] == ["Audiencia", "Reunión"]


def test_calendario_respeta_la_fecha_local(user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarde",
        inicio=_local(2026, 12, 2, hora=23),
    )

    mes = construir_mes(2026, 12, user)
    celdas = {
        celda["fecha"].isoformat(): celda
        for semana in mes["semanas"]
        for celda in semana
    }

    assert celdas["2026-12-02"]["cantidad"] == 1
    assert celdas["2026-12-03"]["cantidad"] == 0


def test_bordes_de_mes_y_navegacion(user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Primero", inicio=_local(2026, 12, 1))
    Evento.objects.create(causa=causa, titulo="Enero", inicio=_local(2027, 1, 1))

    diciembre = construir_mes(2026, 12, user)
    enero = construir_mes(2027, 1, user)

    assert diciembre["anterior"] == "2026-11"
    assert diciembre["siguiente"] == "2027-01"
    assert enero["anterior"] == "2026-12"
    assert any(
        celda["cantidad"] == 1 and celda["fecha"].isoformat() == "2026-12-01"
        for semana in diciembre["semanas"]
        for celda in semana
    )
    assert any(
        celda["cantidad"] == 1 and celda["fecha"].isoformat() == "2027-01-01"
        for semana in enero["semanas"]
        for celda in semana
    )


def test_calendario_anonimo_no_cuenta_actividades(causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia", inicio=_local(2026, 12, 10))

    mes = construir_mes(2026, 12, AnonymousUser())
    celdas = {
        celda["fecha"].isoformat(): celda
        for semana in mes["semanas"]
        for celda in semana
    }

    assert celdas["2026-12-10"]["cantidad"] == 0


def test_dashboard_muestra_el_mes_pedido(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia",
        inicio=_local(2026, 12, 10),
    )
    client.force_login(user)

    respuesta = client.get(reverse("dashboard"), {"mes": "2026-12"})

    contenido = respuesta.content.decode()
    assert 'data-fecha="2026-12-10"' in contenido
    assert "2026-11" in contenido
    assert "2027-01" in contenido


def test_calendario_htmx_devuelve_solo_el_widget(client, user) -> None:
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:calendario"),
        {"mes": "2026-12"},
        HTTP_HX_REQUEST="true",
    )

    contenido = respuesta.content.decode()
    assert 'id="calendario"' in contenido
    assert "<html" not in contenido


def test_el_numero_del_calendario_coincide_con_la_lista_del_dia(
    client,
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia",
        inicio=_local(2026, 12, 10),
    )
    Cita.objects.create(
        titulo="Cancelada",
        inicio=_local(2026, 12, 10, hora=15),
        estado="cancelado",
    )
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:lista"),
        {"desde": "2026-12-10", "hasta": "2026-12-10"},
    )

    contenido = respuesta.content.decode()
    assert "Audiencia" in contenido
    assert "Cancelada" in contenido

    mes = construir_mes(2026, 12, user)
    celdas = {
        celda["fecha"].isoformat(): celda
        for semana in mes["semanas"]
        for celda in semana
    }
    assert celdas["2026-12-10"]["cantidad"] == 2  # noqa: PLR2004

    tablero = client.get(reverse("dashboard"), {"mes": "2026-12"})
    assert 'data-fecha="2026-12-10"' in tablero.content.decode()
    assert 'data-cantidad="2"' in tablero.content.decode()


def test_dashboard_carga_htmx(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("dashboard")).content.decode()

    assert "htmx.org@1.9.10" in contenido


def test_paginas_de_la_app_cargan_htmx(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("agenda:lista")).content.decode()

    assert "htmx.org@1.9.10" in contenido


def test_ultimo_dia_del_mes_a_las_23_30_cuenta_en_diciembre(
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Nochevieja",
        inicio=_local(2026, 12, 31, hora=23, minuto=30),
    )

    diciembre = construir_mes(2026, 12, user)
    enero = construir_mes(2027, 1, user)
    celdas_diciembre = {
        celda["fecha"].isoformat(): celda
        for semana in diciembre["semanas"]
        for celda in semana
    }
    celdas_enero = {
        celda["fecha"].isoformat(): celda
        for semana in enero["semanas"]
        for celda in semana
    }

    assert celdas_diciembre["2026-12-31"]["cantidad"] == 1
    assert celdas_enero["2027-01-01"]["cantidad"] == 0


def test_navegacion_de_diciembre_a_enero_por_url(
    client,
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(causa=causa, titulo="Fin de año", inicio=_local(2026, 12, 31))
    client.force_login(user)

    diciembre = client.get(reverse("dashboard"), {"mes": "2026-12"})
    contenido = diciembre.content.decode()
    assert "?mes=2027-01" in contenido
    assert "Diciembre 2026" in contenido

    enero = client.get(reverse("dashboard"), {"mes": "2027-01"})
    assert "Enero 2027" in enero.content.decode()


def test_calendario_actualiza_la_url_al_navegar_con_htmx(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("dashboard"), {"mes": "2026-12"}).content.decode()
    anterior = f"{reverse('dashboard')}?mes=2026-11"
    siguiente = f"{reverse('dashboard')}?mes=2027-01"

    assert f'hx-push-url="{anterior}"' in contenido
    assert f'hx-push-url="{siguiente}"' in contenido


def test_dia_mezcla_eventos_y_citas_y_ordena_por_hora(user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarde",
        inicio=_local(2026, 12, 10, hora=15),
    )
    Cita.objects.create(titulo="Mañana", inicio=_local(2026, 12, 10, hora=9))

    dia = construir_dia(user, date(2026, 12, 10))

    assert [actividad.titulo for actividad in dia["actividades"]] == [
        "Mañana",
        "Tarde",
    ]
    assert dia["fecha"] == date(2026, 12, 10)
    assert dia["es_hoy"] is False
    assert dia["anterior"] == "2026-12-09"
    assert dia["siguiente"] == "2026-12-11"


def test_dia_respeta_la_fecha_local(user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarde",
        inicio=_local(2026, 12, 2, hora=23),
    )

    assert len(construir_dia(user, date(2026, 12, 2))["actividades"]) == 1
    assert construir_dia(user, date(2026, 12, 3))["actividades"] == []


def test_dashboard_muestra_la_agenda_del_dia(client, user, causa: Causa) -> None:
    hoy = timezone.localdate()
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia de hoy",
        inicio=_local(hoy.year, hoy.month, hoy.day, hora=9),
    )
    Cita.objects.create(
        titulo="Reunión de hoy",
        inicio=_local(hoy.year, hoy.month, hoy.day, hora=15),
    )
    client.force_login(user)

    contenido = client.get(reverse("dashboard")).content.decode()

    assert 'id="agenda-dia"' in contenido
    assert "Audiencia de hoy" in contenido
    assert "Reunión de hoy" in contenido
    assert 'class="btn-group btn-group-sm"' in contenido
    assert "list-group-item" in contenido


def test_dashboard_respeta_la_fecha_pedida(client, user, causa: Causa) -> None:
    del_diez = Evento.objects.create(
        causa=causa,
        titulo="Evento del 10",
        inicio=_local(2026, 12, 10, hora=9),
    )
    del_once = Evento.objects.create(
        causa=causa,
        titulo="Evento del 11",
        inicio=_local(2026, 12, 11, hora=9),
    )
    client.force_login(user)

    contenido = client.get(
        reverse("dashboard"),
        {"fecha": "2026-12-10"},
    ).content.decode()

    assert reverse("agenda:evento_detalle", args=[del_diez.pk]) in contenido
    assert reverse("agenda:evento_detalle", args=[del_once.pk]) not in contenido


def test_calendario_cambia_el_dia_del_widget(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("dashboard"), {"mes": "2026-12"}).content.decode()

    assert reverse("agenda:dia") in contenido
    assert 'hx-target="#agenda-dia"' in contenido


def test_dashboard_muestra_el_estado_vacio_de_la_agenda(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("dashboard")).content.decode()

    assert "No hay actividades para este día." in contenido


def test_dia_marca_hoy_ayer_y_manana(user) -> None:
    hoy = timezone.localdate()

    assert construir_dia(user, hoy)["etiqueta"] == "HOY"
    assert construir_dia(user, hoy - timedelta(days=1))["etiqueta"] == "AYER"
    assert construir_dia(user, hoy + timedelta(days=1))["etiqueta"] == "MAÑANA"
    assert construir_dia(user, hoy + timedelta(days=2))["etiqueta"] is None


def test_encabezado_usa_la_fecha_en_espanol_capitalizada(client, user) -> None:
    client.force_login(user)
    esperado = date_format(timezone.localdate(), r"l j \d\e F").capitalize()

    contenido = client.get(reverse("dashboard")).content.decode()

    assert "HOY" in contenido
    assert esperado in contenido


def test_fragmento_dia_muestra_ayer_y_manana(client, user) -> None:
    client.force_login(user)
    hoy = timezone.localdate()

    ayer = client.get(
        reverse("agenda:dia"),
        {"fecha": (hoy - timedelta(days=1)).isoformat()},
    ).content.decode()
    manana = client.get(
        reverse("agenda:dia"),
        {"fecha": (hoy + timedelta(days=1)).isoformat()},
    ).content.decode()

    assert "AYER" in ayer
    assert "MAÑANA" in manana


def test_encabezado_sigue_en_espanol_con_el_navegador_en_ingles(client, user) -> None:
    client.force_login(user)
    esperado = date_format(timezone.localdate(), r"l j \d\e F").capitalize()

    contenido = client.get(
        reverse("dashboard"),
        headers={"accept-language": "en-US,en;q=0.9"},
    ).content.decode()

    assert esperado in contenido
