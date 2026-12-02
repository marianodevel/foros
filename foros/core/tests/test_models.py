from __future__ import annotations

import pytest
from django.db import IntegrityError
from django.db import transaction

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CausaUsuario
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno

pytestmark = pytest.mark.django_db


@pytest.fixture
def sistema() -> SistemaExterno:
    return SistemaExterno.objects.create(codigo="siped", nombre="SIPED")


def test_cuenta_externa_unica_por_sistema(user, sistema) -> None:
    CuentaExterna.objects.create(usuario=user, sistema=sistema, identificador="jperez")

    with pytest.raises(IntegrityError), transaction.atomic():
        CuentaExterna.objects.create(
            usuario=user,
            sistema=sistema,
            identificador="jperez",
        )


def test_mismo_identificador_en_otro_sistema_es_valido(user, sistema) -> None:
    otro = SistemaExterno.objects.create(codigo="pjn", nombre="PJN")
    CuentaExterna.objects.create(usuario=user, sistema=sistema, identificador="jperez")
    CuentaExterna.objects.create(usuario=user, sistema=otro, identificador="jperez")

    assert user.cuentas_externas.count() == 2  # noqa: PLR2004


def test_causa_de_sistema_no_se_duplica(sistema) -> None:
    Causa.objects.create(
        tipo=TipoCausa.JUDICIAL,
        sistema=sistema,
        referencia_externa="42",
        numero="42/2024",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        Causa.objects.create(
            tipo=TipoCausa.JUDICIAL,
            sistema=sistema,
            referencia_externa="42",
            numero="42/2024",
        )


def test_causas_administrativas_sin_sistema_no_chocan() -> None:
    Causa.objects.create(tipo=TipoCausa.ADMINISTRATIVA, numero="1/2024")
    Causa.objects.create(tipo=TipoCausa.ADMINISTRATIVA, numero="1/2024")

    assert Causa.objects.filter(tipo=TipoCausa.ADMINISTRATIVA).count() == 2  # noqa: PLR2004


def test_causa_vincula_varios_usuarios(user) -> None:
    causa = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2024")
    CausaUsuario.objects.create(causa=causa, usuario=user)

    with pytest.raises(IntegrityError), transaction.atomic():
        CausaUsuario.objects.create(causa=causa, usuario=user)


def test_causa_contacto_admite_roles_distintos() -> None:
    causa = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2024")
    abogado = Contacto.objects.create(tipo=TipoContacto.ABOGADO, nombre="Gómez, Ana")
    patrocinante = RolContacto.objects.create(nombre="Patrocinante")
    apoderado = RolContacto.objects.create(nombre="Apoderado")

    CausaContacto.objects.create(causa=causa, contacto=abogado, rol=patrocinante)
    CausaContacto.objects.create(causa=causa, contacto=abogado, rol=apoderado)

    assert causa.contactos.count() == 2  # noqa: PLR2004

    with pytest.raises(IntegrityError), transaction.atomic():
        CausaContacto.objects.create(causa=causa, contacto=abogado, rol=patrocinante)


def test_causa_guarda_quien_la_creo(user) -> None:
    causa = Causa.objects.create(
        tipo=TipoCausa.ADMINISTRATIVA,
        numero="1/2024",
        creado_por=user,
        actualizado_por=user,
    )

    assert causa.creado_por == user
    assert causa.actualizado_por == user
