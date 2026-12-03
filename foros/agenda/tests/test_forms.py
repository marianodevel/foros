from __future__ import annotations

import pytest

from foros.agenda.forms import CitaForm
from foros.agenda.forms import EventoForm
from foros.agenda.models import Evento
from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")


def _datos_evento(causa: Causa, **cambios: str) -> dict[str, str]:
    datos = {
        "causa": str(causa.pk),
        "tipo": "audiencia",
        "titulo": "Audiencia inicial",
        "inicio": "2026-12-02T10:00",
        "fin": "2026-12-02T11:00",
        "estado": "pendiente",
        "notas": "",
    }
    datos.update(cambios)
    return datos


def test_evento_form_rechaza_fin_anterior(causa: Causa) -> None:
    form = EventoForm(data=_datos_evento(causa, fin="2026-12-02T09:00"))

    assert not form.is_valid()
    assert "fin" in form.errors


def test_evento_form_guarda_la_causa(causa: Causa) -> None:
    form = EventoForm(data=_datos_evento(causa))

    assert form.is_valid(), form.errors
    evento = form.save()
    assert isinstance(evento, Evento)
    assert evento.causa == causa


def test_cita_form_sin_contacto_es_valida() -> None:
    form = CitaForm(
        data={
            "titulo": "Reunión interna",
            "inicio": "2026-12-02T10:00",
            "fin": "",
            "lugar": "Estudio",
            "estado": "pendiente",
            "notas": "",
        },
    )

    assert form.is_valid(), form.errors
    assert form.save().contacto is None
