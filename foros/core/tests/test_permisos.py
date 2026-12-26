from __future__ import annotations

from typing import TYPE_CHECKING
from typing import cast

import pytest
from django.contrib.auth.models import AnonymousUser

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaUsuario
from foros.core.permisos import causas_visibles
from foros.core.permisos import contactos_visibles
from foros.core.permisos import mis_causas
from foros.core.permisos import puede_administrar_usuarios
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.tests.factories import UserFactory

if TYPE_CHECKING:
    from foros.users.models import User

pytestmark = pytest.mark.django_db


def test_anonimo_no_ve_causas() -> None:
    assert not causas_visibles(AnonymousUser()).exists()


def test_el_estudio_comparte_todas_las_causas(user) -> None:
    Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2024")
    Causa.objects.create(tipo=TipoCausa.ADMINISTRATIVA, numero="2/2024")

    assert causas_visibles(user).count() == 2  # noqa: PLR2004


def test_mis_causas_solo_devuelve_las_asignadas(user) -> None:
    propia = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2024")
    ajena = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="2/2024")
    CausaUsuario.objects.create(causa=propia, usuario=user)

    assert list(mis_causas(user)) == [propia]
    assert ajena not in mis_causas(user)


def test_el_estudio_comparte_los_contactos(user) -> None:
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")

    assert contactos_visibles(user).count() == 1
    assert not contactos_visibles(AnonymousUser()).exists()


def test_solo_superusuarios_o_admins_de_estudio_administran_usuarios(user) -> None:
    assert not puede_administrar_usuarios(user)
    assert not puede_administrar_usuarios(AnonymousUser())
    assert puede_administrar_usuarios(cast("User", UserFactory(is_superuser=True)))
    admin_estudio = UserFactory(
        estudio=user.estudio,
        rol=user.estudio.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    assert puede_administrar_usuarios(cast("User", admin_estudio))
