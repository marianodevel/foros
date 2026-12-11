from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db import transaction

from foros.contactos.constants import TIPOS_INSTITUCIONALES
from foros.contactos.constants import TipoContacto
from foros.contactos.constants import TipoDomicilio
from foros.contactos.constants import TipoMedio
from foros.contactos.models import Contacto
from foros.contactos.models import DatosCliente
from foros.contactos.models import DatosJuzgado
from foros.contactos.models import Domicilio
from foros.contactos.models import Matricula
from foros.contactos.models import MedioContacto
from foros.contactos.models import Secretaria

pytestmark = pytest.mark.django_db


def test_cliente_expone_su_detalle() -> None:
    cliente = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    DatosCliente.objects.create(contacto=cliente, dni="30111222")

    cliente.refresh_from_db()

    assert cliente.detalle is not None
    assert isinstance(cliente.detalle, DatosCliente)
    assert cliente.detalle.dni == "30111222"


def test_detalle_de_tipo_incorrecto_es_invalido() -> None:
    perito = Contacto.objects.create(tipo=TipoContacto.PERITO, nombre="Perito X")

    detalle = DatosCliente(contacto=perito)

    with pytest.raises(ValidationError):
        detalle.full_clean()


def test_contacto_conserva_el_detalle_al_cambiar_de_tipo() -> None:
    cliente = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    DatosCliente.objects.create(contacto=cliente, dni="30111222")

    cliente = Contacto.objects.get(pk=cliente.pk)
    cliente.tipo = TipoContacto.PERITO
    cliente.full_clean()
    cliente.save()

    assert cliente.detalle is None
    assert DatosCliente.objects.filter(contacto=cliente).exists()


def test_juzgado_no_admite_dos_denominaciones_iguales() -> None:
    Contacto.objects.create(tipo=TipoContacto.JUZGADO, nombre="Juzgado Civil 1")

    with pytest.raises(IntegrityError), transaction.atomic():
        Contacto.objects.create(tipo=TipoContacto.JUZGADO, nombre="Juzgado Civil 1")


def test_clientes_homonimos_son_permitidos() -> None:
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")

    assert Contacto.objects.filter(nombre="Pérez, Juan").count() == 2  # noqa: PLR2004


def test_secretaria_unica_por_juzgado() -> None:
    juzgado = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    Secretaria.objects.create(juzgado=juzgado, nombre="Secretaría 1")

    with pytest.raises(IntegrityError), transaction.atomic():
        Secretaria.objects.create(juzgado=juzgado, nombre="Secretaría 1")


def test_juzgado_guarda_instancia_y_fuero() -> None:
    juzgado = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    DatosJuzgado.objects.create(contacto=juzgado, instancia="Primera", fuero="Civil")

    juzgado.refresh_from_db()

    assert isinstance(juzgado.detalle, DatosJuzgado)
    assert juzgado.detalle.fuero == "Civil"


def test_matricula_guarda_tomo_y_folio() -> None:
    abogado = Contacto.objects.create(tipo=TipoContacto.ABOGADO, nombre="Gómez, Ana")
    Matricula.objects.create(
        abogado=abogado,
        colegio="Colegio de Abogados de Santa Cruz",
        jurisdiccion="Santa Cruz",
        tomo="IV",
        folio="123",
    )

    assert abogado.matriculas.get().tomo == "IV"
    assert abogado.matriculas.get().folio == "123"


def test_domicilio_y_medio_contacto_se_vinculan_al_contacto() -> None:
    cliente = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    Domicilio.objects.create(
        contacto=cliente,
        tipo=TipoDomicilio.REAL,
        calle="San Martín",
        numero="123",
        localidad="Río Gallegos",
    )
    MedioContacto.objects.create(
        contacto=cliente,
        tipo="telefono",
        valor="2966-123456",
    )

    assert cliente.domicilios.count() == 1
    assert cliente.medios.count() == 1


def test_contacto_inactivo_sigue_existiendo() -> None:
    cliente = Contacto.objects.create(
        tipo=TipoContacto.CLIENTE,
        nombre="Pérez, Juan",
        activo=False,
    )

    assert Contacto.objects.filter(pk=cliente.pk, activo=False).exists()


@pytest.mark.parametrize("tipo", TIPOS_INSTITUCIONALES)
def test_los_institucionales_siempre_quedan_activos(tipo) -> None:
    contacto = Contacto.objects.create(
        tipo=tipo,
        nombre=f"Institución {tipo}",
        activo=False,
    )

    contacto.refresh_from_db()
    assert contacto.activo is True


def test_la_base_no_permite_desactivar_un_institucional() -> None:
    juzgado = Contacto.objects.create(
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado 1",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        Contacto.objects.filter(pk=juzgado.pk).update(activo=False)


def test_los_domicilios_electronicos_son_domicilios() -> None:
    assert TipoDomicilio.ELECTRONICO in TipoDomicilio.values
    assert "domicilio_electronico" not in TipoMedio.values


def test_un_contacto_puede_tener_varios_domicilios_y_medios() -> None:
    cliente = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    Domicilio.objects.create(contacto=cliente, calle="San Martín", numero="123")
    Domicilio.objects.create(
        contacto=cliente,
        tipo=TipoDomicilio.ELECTRONICO,
        calle="DNI 30.111.222",
    )
    MedioContacto.objects.create(contacto=cliente, tipo=TipoMedio.TELEFONO, valor="123")
    MedioContacto.objects.create(
        contacto=cliente,
        tipo=TipoMedio.EMAIL,
        valor="juan@example.com",
    )

    assert cliente.domicilios.count() == 2  # noqa: PLR2004
    assert cliente.medios.count() == 2  # noqa: PLR2004
