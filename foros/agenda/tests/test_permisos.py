from __future__ import annotations

import pytest
from django.contrib.auth.models import AnonymousUser

from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.permisos import citas_visibles
from foros.core.permisos import eventos_visibles

pytestmark = pytest.mark.django_db


def test_anonimo_no_ve_actividades() -> None:
    assert eventos_visibles(AnonymousUser()).count() == 0
    assert citas_visibles(AnonymousUser()).count() == 0


def test_autenticado_ve_todo(user) -> None:
    causa = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia",
        inicio="2026-12-02T10:00-03:00",
    )
    Cita.objects.create(titulo="Reunión", inicio="2026-12-03T10:00-03:00")

    assert eventos_visibles(user).count() == 1
    assert citas_visibles(user).count() == 1
