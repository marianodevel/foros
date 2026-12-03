from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from foros.agenda.constants import EstadoActividad
from foros.agenda.constants import TipoEvento
from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")


def test_evento_cuelga_de_una_causa(causa: Causa) -> None:
    evento = Evento.objects.create(
        causa=causa,
        tipo=TipoEvento.AUDIENCIA,
        titulo="Audiencia inicial",
        inicio=timezone.now(),
    )

    assert evento.tipo_registro == "evento"
    assert causa.eventos.get() == evento
    assert str(evento) == "Audiencia inicial"


def test_fin_anterior_al_inicio_es_invalido(causa: Causa) -> None:
    inicio = timezone.now()
    evento = Evento(
        causa=causa,
        titulo="Mal cargado",
        inicio=inicio,
        fin=inicio - timedelta(hours=1),
    )

    with pytest.raises(ValidationError):
        evento.full_clean()


def test_cita_puede_no_tener_contacto() -> None:
    cita = Cita.objects.create(titulo="Reunión interna", inicio=timezone.now())

    assert cita.tipo_registro == "cita"
    assert cita.contacto is None
    assert cita.estado == EstadoActividad.PENDIENTE


def test_cita_puede_mencionar_un_contacto() -> None:
    contacto = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    cita = Cita.objects.create(
        titulo="Entrevista",
        inicio=timezone.now(),
        contacto=contacto,
    )

    assert contacto.citas.get() == cita


def test_orden_por_inicio(causa: Causa) -> None:
    ahora = timezone.now()
    Evento.objects.create(
        causa=causa,
        titulo="Después",
        inicio=ahora + timedelta(days=1),
    )
    Evento.objects.create(causa=causa, titulo="Antes", inicio=ahora)

    assert list(Evento.objects.values_list("titulo", flat=True)) == ["Antes", "Después"]


def test_todo_el_dia_no_altera_la_fecha(causa: Causa) -> None:
    inicio = timezone.now().replace(hour=15, minute=30, second=0, microsecond=0)
    evento = Evento.objects.create(
        causa=causa,
        titulo="Vencimiento",
        inicio=inicio,
        todo_el_dia=True,
    )

    evento.refresh_from_db()
    assert evento.inicio == inicio
