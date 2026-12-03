from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from foros.agenda.constants import EstadoActividad
from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")


def _en_dias(dias: int, hora: int = 10):
    fecha = timezone.localtime() + timedelta(days=dias)
    return fecha.replace(hour=hora, minute=0, second=0, microsecond=0)


def test_anonimo_es_redirigido_al_login(client) -> None:
    respuesta = client.get(reverse("agenda:lista"))

    assert respuesta.status_code == 302  # noqa: PLR2004
    assert reverse("account_login") in respuesta["Location"]


def test_lista_agrupa_por_dia(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia del lunes", inicio=_en_dias(1))
    Cita.objects.create(titulo="Reunión del lunes", inicio=_en_dias(1, hora=15))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"))

    contenido = respuesta.content.decode()
    fecha = timezone.localtime(_en_dias(1)).date().isoformat()
    assert f'data-fecha="{fecha}"' in contenido
    assert contenido.count(f'data-fecha="{fecha}"') == 1
    assert "Audiencia del lunes" in contenido
    assert "Reunión del lunes" in contenido


def test_por_defecto_muestra_vencidos_pendientes_y_esconde_cumplidos(
    client,
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(
        causa=causa, titulo="Vencido sin cumplir", inicio=_en_dias(-2),
    )
    Evento.objects.create(causa=causa, titulo="Evento futuro", inicio=_en_dias(2))
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"))

    contenido = respuesta.content.decode()
    assert contenido.index("Vencido sin cumplir") < contenido.index("Evento futuro")
    assert "Tarea ya cumplida" not in contenido


def test_rango_todas_muestra_los_cumplidos(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"rango": "todas"})

    assert "Tarea ya cumplida" in respuesta.content.decode()


def test_filtra_por_tipo(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia del lunes", inicio=_en_dias(1))
    Cita.objects.create(titulo="Reunión del lunes", inicio=_en_dias(1, hora=15))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"tipo": "citas"})

    contenido = respuesta.content.decode()
    assert "Reunión del lunes" in contenido
    assert "Audiencia del lunes" not in contenido


def test_filtra_por_causa(client, user, causa: Causa) -> None:
    otra = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="2/2026")
    Evento.objects.create(causa=causa, titulo="De la causa uno", inicio=_en_dias(1))
    Evento.objects.create(causa=otra, titulo="De la causa dos", inicio=_en_dias(1))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"causa": causa.pk})

    contenido = respuesta.content.decode()
    assert "De la causa uno" in contenido
    assert "De la causa dos" not in contenido


def test_filtra_por_estado(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:lista"),
        {"rango": "todas", "estado": EstadoActividad.CUMPLIDO},
    )

    assert "Tarea ya cumplida" in respuesta.content.decode()


def test_rango_de_un_dia_del_calendario(client, user, causa: Causa) -> None:
    objetivo = _en_dias(3)
    Evento.objects.create(causa=causa, titulo="Ese día", inicio=objetivo)
    Evento.objects.create(causa=causa, titulo="Otro día", inicio=_en_dias(4))
    client.force_login(user)
    fecha = timezone.localtime(objetivo).date().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {"desde": fecha, "hasta": fecha},
    )

    contenido = respuesta.content.decode()
    assert "Ese día" in contenido
    assert "Otro día" not in contenido


def test_htmx_devuelve_solo_la_tabla(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia del lunes", inicio=_en_dias(1))
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:lista"),
        HTTP_HX_REQUEST="true",
    )

    contenido = respuesta.content.decode()
    assert respuesta.status_code == 200  # noqa: PLR2004
    assert "Audiencia del lunes" in contenido
    assert "<html" not in contenido
