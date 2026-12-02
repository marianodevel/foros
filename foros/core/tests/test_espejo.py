from __future__ import annotations

import pytest
from django.core.management import call_command

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import Secretaria
from foros.core.espejo import espejar_expediente
from foros.core.models import Causa
from foros.core.models import CuentaExterna
from foros.core.models import SistemaExterno
from foros.siped.models import Expediente

pytestmark = pytest.mark.django_db


@pytest.fixture
def sistema_siped() -> SistemaExterno:
    sistema, _ = SistemaExterno.objects.get_or_create(
        codigo="siped",
        defaults={"nombre": "SIPED"},
    )
    return sistema


@pytest.fixture
def expediente() -> Expediente:
    return Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="123/2024",
        caratula="Pérez c/ Estado Provincial",
        estado="En trámite",
        dependencia="Juzgado Civil 1",
        secretaria="Secretaría 2",
    )


def test_espeja_expediente_como_causa(expediente, sistema_siped) -> None:
    causa = espejar_expediente(expediente)

    assert causa.sistema == sistema_siped
    assert causa.referencia_externa == str(expediente.pk)
    assert causa.numero == "123/2024"
    assert causa.caratula == "Pérez c/ Estado Provincial"
    assert causa.estado == "En trámite"
    assert causa.juzgado is not None
    assert causa.juzgado.nombre == "Juzgado Civil 1"
    assert causa.juzgado.tipo == TipoContacto.JUZGADO
    assert causa.secretaria is not None
    assert causa.secretaria.nombre == "Secretaría 2"


def test_asigna_la_causa_al_usuario_con_cuenta_externa(
    expediente,
    sistema_siped,
    user,
) -> None:
    CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema_siped,
        identificador="jperez",
    )

    causa = espejar_expediente(expediente)

    assert causa.usuarios.filter(usuario=user).exists()


def test_expediente_sin_cuenta_externa_no_asigna_usuario(expediente) -> None:
    causa = espejar_expediente(expediente)

    assert not causa.usuarios.exists()


def test_espejo_actualiza_sin_duplicar(expediente) -> None:
    primera = espejar_expediente(expediente)
    expediente.caratula = "Pérez c/ Estado Provincial (ampliación)"
    expediente.save()

    segunda = espejar_expediente(expediente)

    assert primera.pk == segunda.pk
    assert Causa.objects.count() == 1
    assert segunda.caratula == "Pérez c/ Estado Provincial (ampliación)"


def test_espejo_conserva_las_notas_manuales(expediente) -> None:
    causa = espejar_expediente(expediente)
    causa.notas = "Nota escrita por el estudio"
    causa.save()

    espejar_expediente(expediente)

    causa.refresh_from_db()
    assert causa.notas == "Nota escrita por el estudio"


def test_guardar_un_expediente_dispara_el_espejo(expediente) -> None:
    assert Causa.objects.filter(referencia_externa=str(expediente.pk)).exists()


def test_juzgado_y_secretaria_se_reutilizan(expediente) -> None:
    espejar_expediente(expediente)
    otro = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="124/2024",
        caratula="Gómez c/ Municipalidad",
        dependencia="Juzgado Civil 1",
        secretaria="Secretaría 2",
    )

    causa = espejar_expediente(otro)

    assert Contacto.objects.filter(tipo=TipoContacto.JUZGADO).count() == 1
    assert Secretaria.objects.count() == 1
    original = Causa.objects.get(referencia_externa=str(expediente.pk))
    assert causa.juzgado_id == original.juzgado_id


def test_expediente_sin_dependencia_queda_sin_juzgado(expediente) -> None:
    expediente.dependencia = ""
    expediente.secretaria = ""
    expediente.save()

    causa = espejar_expediente(expediente)

    assert causa.juzgado is None
    assert causa.secretaria is None


def test_comando_reconstruye_las_causas_espejadas(expediente) -> None:
    Causa.objects.all().delete()

    call_command("espejar_siped")

    assert Causa.objects.filter(referencia_externa=str(expediente.pk)).exists()


def test_comando_filtra_por_usuario_de_intranet(expediente) -> None:
    Expediente.objects.create(
        usuario_asignado="otro",
        numero_expediente="999/2024",
        caratula="Otro expediente",
    )
    Causa.objects.all().delete()

    call_command("espejar_siped", usuario="jperez")

    assert Causa.objects.count() == 1
    assert Causa.objects.get().numero == "123/2024"
