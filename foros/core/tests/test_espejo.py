from __future__ import annotations

import importlib
from datetime import UTC
from datetime import date
from datetime import datetime

import pytest
from django.apps import apps
from django.core.management import call_command

from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import Secretaria
from foros.core.constants import ColorTablero
from foros.core.constants import TipoCausa
from foros.core.espejo import espejar_causa_externa
from foros.core.espejo import espejar_expediente
from foros.core.espejo import reasignar_causas_a_estudio
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CausaUsuario
from foros.core.models import CeldaTablero
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.core.sistemas import DatosCausaExterna
from foros.siped.models import Expediente
from foros.users.models import Estudio
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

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
        fecha_ult_mov=date(2026, 12, 4),
    )


def test_espeja_expediente_como_causa(expediente, sistema_siped) -> None:
    causa = espejar_expediente(expediente)

    assert causa.sistema == sistema_siped
    assert causa.referencia_externa == str(expediente.pk)
    assert causa.numero == "123/2024"
    assert causa.caratula == "Pérez c/ Estado Provincial"
    assert causa.estado == "En trámite"
    assert causa.fecha_ult_mov == date(2026, 12, 4)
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


def test_crear_la_cuenta_asigna_las_causas_ya_espejadas(
    expediente,
    sistema_siped,
    user,
) -> None:
    causa = espejar_expediente(expediente)
    assert not causa.usuarios.exists()

    CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema_siped,
        identificador="jperez",
    )

    assert causa.usuarios.filter(usuario=user).exists()


def test_crear_la_cuenta_espeja_expedientes_sin_causa(
    expediente,
    sistema_siped,
    user,
) -> None:
    Causa.objects.filter(referencia_externa=str(expediente.pk)).delete()

    CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema_siped,
        identificador="jperez",
    )

    assert Causa.objects.filter(referencia_externa=str(expediente.pk)).exists()


def test_crear_una_cuenta_inactiva_no_asigna(
    expediente,
    sistema_siped,
    user,
) -> None:
    causa = espejar_expediente(expediente)

    CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema_siped,
        identificador="jperez",
        activo=False,
    )

    assert not causa.usuarios.exists()


def test_crear_una_cuenta_de_otro_sistema_no_asigna(
    expediente,
    user,
) -> None:
    otro = SistemaExterno.objects.create(codigo="otro", nombre="Otro")
    causa = espejar_expediente(expediente)

    CuentaExterna.objects.create(
        usuario=user,
        sistema=otro,
        identificador="jperez",
    )

    assert not causa.usuarios.exists()


def test_guardar_la_cuenta_no_duplica_asignaciones(
    expediente,
    sistema_siped,
    user,
) -> None:
    causa = espejar_expediente(expediente)
    CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema_siped,
        identificador="jperez",
    )

    cuenta = CuentaExterna.objects.get()
    cuenta.save()

    assert causa.usuarios.filter(usuario=user).count() == 1


def test_espejo_actualiza_sin_duplicar(expediente) -> None:
    primera = espejar_expediente(expediente)
    expediente.caratula = "Pérez c/ Estado Provincial (ampliación)"
    expediente.save()

    segunda = espejar_expediente(expediente)

    assert primera.pk == segunda.pk
    assert Causa.objects.count() == 1
    assert segunda.caratula == "Pérez c/ Estado Provincial (ampliación)"


def test_espejo_actualiza_la_fecha_del_ultimo_movimiento(expediente) -> None:
    causa = espejar_expediente(expediente)
    expediente.fecha_ult_mov = date(2026, 12, 5)
    expediente.save()

    causa.refresh_from_db()

    assert causa.fecha_ult_mov == date(2026, 12, 5)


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


@pytest.mark.parametrize("origen", ["PUBLICO", "BUSQUEDA_AVANZADA"])
def test_expediente_no_privado_no_se_espeja(origen: str) -> None:
    exp = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="777/2026",
        caratula="Consulta pública",
        origen=origen,
        dependencia="Juzgado Público 1",
    )

    assert not Causa.objects.filter(referencia_externa=str(exp.pk)).exists()
    assert espejar_expediente(exp) is None
    assert not Causa.objects.filter(referencia_externa=str(exp.pk)).exists()
    assert not Contacto.objects.filter(nombre="Juzgado Público 1").exists()


def test_crear_cuenta_solo_espeja_expedientes_privados(
    expediente,
    sistema_siped,
    user,
) -> None:
    pub = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="800/2026",
        caratula="Público",
        origen="PUBLICO",
    )
    busq = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="801/2026",
        caratula="Búsqueda avanzada",
        origen="BUSQUEDA_AVANZADA",
    )
    Causa.objects.all().delete()

    CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema_siped,
        identificador="jperez",
    )

    assert Causa.objects.filter(referencia_externa=str(expediente.pk)).exists()
    assert not Causa.objects.filter(referencia_externa=str(pub.pk)).exists()
    assert not Causa.objects.filter(referencia_externa=str(busq.pk)).exists()


def test_comando_espejar_siped_ignora_no_privados(expediente) -> None:
    Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="802/2026",
        caratula="Público",
        origen="PUBLICO",
    )
    Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="803/2026",
        caratula="Búsqueda",
        origen="BUSQUEDA_AVANZADA",
    )
    Causa.objects.all().delete()

    call_command("espejar_siped")

    assert list(Causa.objects.values_list("referencia_externa", flat=True)) == [
        str(expediente.pk),
    ]


def test_migracion_limpia_causas_no_privadas_y_protege_datos_manuales(
    expediente,
    sistema_siped,
) -> None:
    modulo = importlib.import_module(
        "foros.core.migrations.0008_eliminar_causas_siped_no_privadas",
    )
    limpiar = modulo.eliminar_causas_siped_no_privadas

    def _crear_causa_espejada(exp: Expediente) -> Causa:
        return Causa.objects.create(
            sistema=sistema_siped,
            referencia_externa=str(exp.pk),
            tipo=TipoCausa.JUDICIAL,
            numero=exp.numero_expediente,
            caratula=exp.caratula,
        )

    pub_limpia = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="900/2026",
        caratula="Pública limpia",
        origen="PUBLICO",
    )
    busq_limpia = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="901/2026",
        caratula="Búsqueda limpia",
        origen="BUSQUEDA_AVANZADA",
    )
    pub_con_nota = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="902/2026",
        caratula="Pública con nota",
        origen="PUBLICO",
    )
    pub_con_celda = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="903/2026",
        caratula="Pública con celda",
        origen="PUBLICO",
    )
    pub_con_evento = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="904/2026",
        caratula="Pública con evento",
        origen="PUBLICO",
    )
    pub_con_contacto = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="905/2026",
        caratula="Pública con contacto",
        origen="PUBLICO",
    )

    c_pub_limpia = _crear_causa_espejada(pub_limpia)
    c_busq_limpia = _crear_causa_espejada(busq_limpia)
    c_nota = _crear_causa_espejada(pub_con_nota)
    c_nota.notas = "Nota manual"
    c_nota.save(update_fields=["notas"])

    c_celda = _crear_causa_espejada(pub_con_celda)
    CeldaTablero.objects.create(causa=c_celda, titulo="Tarea", color=ColorTablero.ROJO)

    c_evento = _crear_causa_espejada(pub_con_evento)
    Evento.objects.create(
        causa=c_evento,
        titulo="Audiencia",
        inicio=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )

    c_contacto = _crear_causa_espejada(pub_con_contacto)
    contacto = Contacto.objects.create(
        estudio=c_contacto.estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Test",
    )
    rol, _ = RolContacto.objects.get_or_create(
        nombre="Cliente",
        defaults={"tipo_contacto": TipoContacto.CLIENTE},
    )
    CausaContacto.objects.create(causa=c_contacto, contacto=contacto, rol=rol)

    limpiar(apps, None)

    assert not Causa.objects.filter(pk=c_pub_limpia.pk).exists()
    assert not Causa.objects.filter(pk=c_busq_limpia.pk).exists()
    assert Causa.objects.filter(referencia_externa=str(expediente.pk)).exists()
    assert Causa.objects.filter(pk=c_nota.pk).exists()
    assert Causa.objects.filter(pk=c_celda.pk).exists()
    assert Causa.objects.filter(pk=c_evento.pk).exists()
    assert Causa.objects.filter(pk=c_contacto.pk).exists()


def test_espejo_no_crea_secretaria_como_juzgado() -> None:
    exp = Expediente.objects.create(
        usuario_asignado="jperez",
        numero_expediente="999/2026",
        caratula="Con secretaría como dependencia",
        dependencia="SECRETARIA NRO. 1",
    )

    causa = espejar_expediente(exp)

    assert causa is not None
    assert causa.juzgado is None
    assert not Contacto.objects.filter(nombre="SECRETARIA NRO. 1").exists()


def test_reasignar_causas_a_estudio_remapea_contactos_y_limpia_vinculos() -> None:
    est_origen = EstudioFactory(slug="origen-reasig")
    est_destino = EstudioFactory(slug="destino-reasig")
    usr_origen = UserFactory(estudio=est_origen)
    usr_destino = UserFactory(estudio=est_destino)

    juzgado_orig = Contacto.objects.create(
        estudio=est_origen,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Federal 1",
    )
    sec_orig = Secretaria.objects.create(
        juzgado=juzgado_orig,
        nombre="Secretaría Civil",
    )
    org_orig = Contacto.objects.create(
        estudio=est_origen,
        tipo=TipoContacto.ORGANISMO,
        nombre="Organismo X",
    )
    cli_orig = Contacto.objects.create(
        estudio=est_origen,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Origen",
    )
    cli_dest = Contacto.objects.create(
        estudio=est_destino,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Destino",
    )
    rol, _ = RolContacto.objects.get_or_create(
        nombre="Cliente",
        defaults={"tipo_contacto": TipoContacto.CLIENTE},
    )

    causa = Causa.objects.create(
        estudio=est_origen,
        numero="FCR 10/2026",
        caratula="Caso con vínculos",
        notas="Nota importante",
        juzgado=juzgado_orig,
        secretaria=sec_orig,
        organismo=org_orig,
    )
    CausaUsuario.objects.create(causa=causa, usuario=usr_origen)
    CausaUsuario.objects.create(causa=causa, usuario=usr_destino)
    CausaContacto.objects.create(causa=causa, contacto=cli_orig, rol=rol)
    CausaContacto.objects.create(causa=causa, contacto=cli_dest, rol=rol)
    evento = Evento.objects.create(
        causa=causa,
        titulo="Audiencia",
        inicio=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    celda = CeldaTablero.objects.create(
        causa=causa,
        titulo="Pendiente",
        color=ColorTablero.ROJO,
    )

    resultado = reasignar_causas_a_estudio([causa], est_destino)

    assert resultado == {
        "reasignadas": 1,
        "omitidas_mismo_estudio": 0,
        "omitidas_duplicadas": 0,
    }
    causa.refresh_from_db()
    assert causa.estudio == est_destino
    assert causa.notas == "Nota importante"
    assert causa.juzgado is not None
    assert causa.juzgado.estudio == est_destino
    assert causa.juzgado.nombre == "Juzgado Federal 1"
    assert causa.secretaria is not None
    assert causa.secretaria.juzgado_id == causa.juzgado_id
    assert causa.secretaria.nombre == "Secretaría Civil"
    assert causa.organismo is not None
    assert causa.organismo.estudio == est_destino
    assert causa.organismo.nombre == "Organismo X"
    assert list(causa.usuarios.values_list("usuario_id", flat=True)) == [usr_destino.pk]
    assert list(causa.contactos.values_list("contacto_id", flat=True)) == [cli_dest.pk]
    assert Evento.objects.filter(pk=evento.pk, causa=causa).exists()
    assert CeldaTablero.objects.filter(pk=celda.pk, causa=causa).exists()


def test_reasignar_causas_a_estudio_omite_duplicadas_y_mismo_estudio() -> None:
    est_origen = EstudioFactory(slug="origen-dup")
    est_destino = EstudioFactory(slug="destino-dup")
    sistema = SistemaExterno.objects.create(codigo="ext-dup", nombre="Externo Dup")

    c_misma = Causa.objects.create(estudio=est_destino, numero="M-1/2026")
    c_dup_origen = Causa.objects.create(
        estudio=est_origen,
        sistema=sistema,
        referencia_externa="REF-DUP",
        numero="D-1/2026",
    )
    Causa.objects.create(
        estudio=est_destino,
        sistema=sistema,
        referencia_externa="REF-DUP",
        numero="D-1/2026",
    )
    c_ok = Causa.objects.create(
        estudio=est_origen,
        sistema=sistema,
        referencia_externa="REF-OK",
        numero="OK-1/2026",
    )

    resultado = reasignar_causas_a_estudio([c_misma, c_dup_origen, c_ok], est_destino)

    assert resultado == {
        "reasignadas": 1,
        "omitidas_mismo_estudio": 1,
        "omitidas_duplicadas": 1,
    }
    c_dup_origen.refresh_from_db()
    c_ok.refresh_from_db()
    assert c_dup_origen.estudio == est_origen
    assert c_ok.estudio == est_destino


def test_espejar_causa_externa_migra_huerfana_desde_estudio_por_defecto() -> None:
    est_defecto = Estudio.obtener_por_defecto()
    est_destino = EstudioFactory(slug="estudio-migra")
    abogado = UserFactory(estudio=est_destino)
    sistema = SistemaExterno.objects.create(codigo="ext-migra", nombre="Externo Migra")

    datos = DatosCausaExterna(
        referencia_externa="EXP-100",
        numero="FCR 100/2026",
        caratula="Original sin cuenta",
        juzgado_nombre="Juzgado 1",
        secretaria_nombre="Secretaría A",
        identificadores_cuenta=("20999888777",),
    )

    huerfana = espejar_causa_externa(sistema, datos)
    assert huerfana.estudio == est_defecto
    assert not huerfana.usuarios.exists()

    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sistema,
        identificador="20999888777",
    )

    datos_actualizados = DatosCausaExterna(
        referencia_externa="EXP-100",
        numero="FCR 100/2026",
        caratula="Actualizado con cuenta",
        juzgado_nombre="Juzgado 1",
        secretaria_nombre="Secretaría A",
        identificadores_cuenta=("20999888777",),
    )
    migrada = espejar_causa_externa(sistema, datos_actualizados)

    assert migrada.pk == huerfana.pk
    assert migrada.estudio == est_destino
    assert migrada.caratula == "Actualizado con cuenta"
    assert migrada.usuarios.filter(usuario=abogado).exists()
    assert (
        Causa.objects.filter(sistema=sistema, referencia_externa="EXP-100").count() == 1
    )


def test_espejar_causa_externa_sin_cuenta_respeta_estudio_asignado() -> None:
    est_destino = EstudioFactory(slug="estudio-asignado")
    sistema = SistemaExterno.objects.create(codigo="ext-asig", nombre="Externo Asig")

    datos = DatosCausaExterna(
        referencia_externa="EXP-200",
        numero="FCR 200/2026",
        caratula="Inicial",
        identificadores_cuenta=("20111222333",),
    )
    causa = espejar_causa_externa(sistema, datos)
    reasignar_causas_a_estudio([causa], est_destino)

    datos_sync = DatosCausaExterna(
        referencia_externa="EXP-200",
        numero="FCR 200/2026",
        caratula="Sincronizada luego",
        identificadores_cuenta=("20111222333",),
    )
    actualizada = espejar_causa_externa(sistema, datos_sync)

    assert actualizada.pk == causa.pk
    assert actualizada.estudio == est_destino
    assert actualizada.caratula == "Sincronizada luego"
    assert (
        Causa.objects.filter(sistema=sistema, referencia_externa="EXP-200").count() == 1
    )
