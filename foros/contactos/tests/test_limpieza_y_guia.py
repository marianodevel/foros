"""Pruebas de limpieza de contactos mal scrapeados y de la Guía Judicial SC."""

from __future__ import annotations

import importlib
from unittest.mock import patch

import pytest
from django.apps import apps
from django.core.management import call_command

from foros.contactos.constants import TipoContacto
from foros.contactos.constants import TipoMedio
from foros.contactos.guia_judicial import DetalleAgenteGuia
from foros.contactos.guia_judicial import agrupar_dependencias
from foros.contactos.guia_judicial import clasificar_dependencia
from foros.contactos.guia_judicial import importar_dependencias_guia
from foros.contactos.guia_judicial import normalizar_localidad
from foros.contactos.guia_judicial import parsear_detalle_agente
from foros.contactos.guia_judicial import parsear_listado_guia
from foros.contactos.guia_judicial import separar_dependencia_y_secretaria
from foros.contactos.models import Contacto
from foros.contactos.models import DatosJuzgado
from foros.contactos.models import Domicilio
from foros.contactos.models import MedioContacto
from foros.contactos.models import Secretaria
from foros.core.constants import TipoCausa
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import RolContacto
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_migracion_limpieza_elimina_basura_y_protege_registros_reales() -> None:
    estudio = EstudioFactory(slug="est-limpieza")
    abogado = UserFactory(estudio=estudio)
    rol_cli, _ = RolContacto.objects.get_or_create(
        nombre="Cliente",
        defaults={"tipo_contacto": TipoContacto.CLIENTE},
    )

    juz_en_uso = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado En Uso",
    )
    sec_en_uso = Secretaria.objects.create(juzgado=juz_en_uso, nombre="Sec 1")
    causa = Causa.objects.create(
        estudio=estudio,
        tipo=TipoCausa.JUDICIAL,
        numero="100/2026",
        caratula="Causa real",
        juzgado=juz_en_uso,
        secretaria=sec_en_uso,
    )

    sec_como_juz = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.JUZGADO,
        nombre="SECRETARIA N° 2",
    )
    dep_huerfana = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Sin Causas",
    )
    sec_huerfana = Secretaria.objects.create(juzgado=dep_huerfana, nombre="Sec X")

    juz_manual = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Manual",
        creado_por=abogado,
    )

    parte_basura = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.ORGANISMO,
        nombre="PERSONA MAL CLASIFICADA",
    )
    CausaContacto.objects.create(causa=causa, contacto=parte_basura, rol=rol_cli)

    cliente_portal = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Portal",
    )
    UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=cliente_portal,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
    )

    parte_con_nota = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.TERCERO,
        nombre="Tercero Con Nota",
        notas="Dato manual",
    )

    modulo = importlib.import_module(
        "foros.contactos.migrations.0005_limpiar_contactos_escrapeados",
    )
    modulo.limpiar_contactos_escrapeados(apps, None)

    assert Contacto.objects.filter(pk=juz_en_uso.pk).exists()
    assert Secretaria.objects.filter(pk=sec_en_uso.pk).exists()
    assert Contacto.objects.filter(pk=juz_manual.pk).exists()
    assert Contacto.objects.filter(pk=cliente_portal.pk).exists()
    assert Contacto.objects.filter(pk=parte_con_nota.pk).exists()

    assert not Contacto.objects.filter(pk=sec_como_juz.pk).exists()
    assert not Contacto.objects.filter(pk=dep_huerfana.pk).exists()
    assert not Secretaria.objects.filter(pk=sec_huerfana.pk).exists()
    assert not Contacto.objects.filter(pk=parte_basura.pk).exists()
    assert not CausaContacto.objects.filter(contacto_id=parte_basura.pk).exists()


def test_parseo_listado_y_detalle_con_names_desfasados() -> None:
    html_listado = """
    <table><tbody>
      <tr>
        <td>
          <button onclick="location.replace('mostrar.php?id=360');">Ver +</button>
        </td>
        <td>Grupal Empleados</td>
        <td>02902-482118 / 2966659131</td>
        <td>Juzgado de Paz</td>
        <td>28 de Noviembre</td>
      </tr>
    </tbody></table>
    """
    filas = parsear_listado_guia(html_listado)
    assert len(filas) == 1
    assert filas[0].agente_id == 360  # noqa: PLR2004
    assert filas[0].localidad == "28 de Noviembre"

    html_detalle = """
    <table>
      <tr>
        <td><b>Apel. Nomb.:</b></td>
        <td><input name='$ape_nom' value='Grupal Empleados'></td>
      </tr>
      <tr>
        <td><b>Telefono:</b></td>
        <td><input name='$tip_doc' value='02902-482118 / 2966659131'></td>
      </tr>
      <tr>
        <td><b>Direccion:</b></td>
        <td><input name='$estado' value='Río Negro Nº306'></td>
      </tr>
      <tr>
        <td><b>E-Mail:</b></td>
        <td><input name='$localidad' value='jpaz-28@jussantacruz.gob.ar'></td>
      </tr>
      <tr>
        <td><b>Localidad:</b></td>
        <td><input name='$dependencia' value='28 de Noviembre'></td>
      </tr>
      <tr>
        <td><b>Dependencia:</b></td>
        <td><input name='$dependencia' value='Juzgado de Paz'></td>
      </tr>
      <tr>
        <td><b>Cargo:</b></td>
        <td><input name='$sector' value='Grupal Empleados'></td>
      </tr>
      <tr>
        <td><b>Circunscripcion:</b></td>
        <td><input name='$cargo' value='Primera'></td>
      </tr>
    </table>
    """
    det = parsear_detalle_agente(html_detalle, 360)
    assert det.email == "jpaz-28@jussantacruz.gob.ar"
    assert det.direccion == "Río Negro Nº306"
    assert det.localidad == "28 de Noviembre"
    assert det.dependencia == "Juzgado de Paz"
    assert det.circunscripcion == "Primera"


def test_normalizacion_clasificacion_y_agrupacion() -> None:
    assert normalizar_localidad("Rio Gallegos") == "Río Gallegos"
    assert normalizar_localidad("Canadon Seco") == "Cañadón Seco"

    base, sec = separar_dependencia_y_secretaria(
        "Juzgado de Primera Instancia de la Familia Nº 2 - Sec. Nº1",
    )
    assert base == "Juzgado de Primera Instancia de la Familia Nº 2"
    assert sec == "Secretaría Nº 1"

    assert clasificar_dependencia("Automotores T.S.J.") is None
    assert (
        clasificar_dependencia("Automotores T.S.J.", incluir_administrativas=True)
        == TipoContacto.ORGANISMO
    )
    assert clasificar_dependencia("Juzgado de Paz") == TipoContacto.JUZGADO
    assert clasificar_dependencia("Secretaria de Familia") == TipoContacto.JUZGADO
    assert (
        clasificar_dependencia("Secretaria de Violencia Doméstica")
        == TipoContacto.JUZGADO
    )
    assert clasificar_dependencia("Secretaria Civil") == TipoContacto.JUZGADO
    assert clasificar_dependencia("Fiscalía Nº 1") == TipoContacto.ORGANISMO

    agentes = [
        DetalleAgenteGuia(
            agente_id=1,
            nombre="Juan Pérez",
            telefono="02966-420001 / 02966-420002",
            direccion="Av. Kirchner 100",
            email="juz1@jussantacruz.gob.ar",
            localidad="Rio Gallegos",
            dependencia="Juzgado de Primera Instancia Nº1 - Sec. Nº1",
            cargo="Juez",
            circunscripcion="Primera",
        ),
        DetalleAgenteGuia(
            agente_id=2,
            nombre="Grupal Empleados",
            telefono="02966-420001",
            direccion="Av. Kirchner 100",
            email="SEC1@jussantacruz.gob.ar",
            localidad="Río Gallegos",
            dependencia="Juzgado de Primera Instancia Nº 1 - Sec Nº 1",
            cargo="Grupal Empleados",
            circunscripcion="Primera",
        ),
    ]
    grupos = agrupar_dependencias(agentes)
    assert len(grupos) == 1
    g = grupos[0]
    assert g.localidad == "Río Gallegos"
    assert g.tipo == TipoContacto.JUZGADO
    assert len(g.secretarias) == 1
    assert g.secretarias[0].nombre == "Secretaría Nº 1"
    assert g.telefonos == ["02966-420001", "02966-420002"]
    assert g.emails == ["juz1@jussantacruz.gob.ar", "sec1@jussantacruz.gob.ar"]
    assert g.secretarias[0].referentes == ["Juan Pérez (Juez)"]


def test_importar_dependencias_guia_es_idempotente() -> None:
    estudio = EstudioFactory(slug="est-guia")
    deps = agrupar_dependencias(
        [
            DetalleAgenteGuia(
                agente_id=10,
                nombre="Dra. Ana Gómez",
                telefono="02902-482118",
                direccion="Río Negro 306",
                email="jpaz-28@jussantacruz.gob.ar",
                localidad="28 de Noviembre",
                dependencia="Juzgado de Paz - Sec. Nº1",
                cargo="Jueza",
                circunscripcion="Primera",
            ),
            DetalleAgenteGuia(
                agente_id=11,
                nombre="Fiscalía Demo",
                telefono="02966-430000",
                direccion="Maipú 10",
                email="fiscalia@jussantacruz.gob.ar",
                localidad="Río Gallegos",
                dependencia="Fiscalía Nº 1",
                cargo="Fiscal",
                circunscripcion="Primera",
            ),
        ],
    )

    res1 = importar_dependencias_guia(deps, estudio=estudio)
    assert res1["creados"] == 2  # noqa: PLR2004
    assert res1["secretarias"] == 1
    assert res1["domicilios"] == 2  # noqa: PLR2004
    assert res1["medios"] == 4  # noqa: PLR2004

    juz = Contacto.objects.get(
        estudio=estudio,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado de Paz (28 de Noviembre)",
    )
    assert DatosJuzgado.objects.filter(
        contacto=juz,
        instancia="Juzgado de Paz",
    ).exists()
    assert Secretaria.objects.filter(juzgado=juz, nombre="Secretaría Nº 1").exists()
    assert Domicilio.objects.filter(contacto=juz, provincia="Santa Cruz").exists()
    assert MedioContacto.objects.filter(contacto=juz, tipo=TipoMedio.EMAIL).count() == 1

    # Segunda corrida: no duplica nada
    res2 = importar_dependencias_guia(deps, estudio=estudio)
    assert res2["creados"] == 0
    assert res2["actualizados"] == 2  # noqa: PLR2004
    assert res2["secretarias"] == 0
    assert res2["domicilios"] == 0
    assert res2["medios"] == 0


def test_comando_importa_en_todos_los_estudios_activos_o_uno_especifico() -> None:
    estudio_a = EstudioFactory(slug="estudio-a", activo=True)
    estudio_b = EstudioFactory(slug="estudio-b", activo=True)
    estudio_inactivo = EstudioFactory(slug="estudio-off", activo=False)
    agentes_mock = [
        DetalleAgenteGuia(
            agente_id=1,
            nombre="Grupal",
            telefono="02966-420001",
            direccion="Calle 1",
            email="juz@jussantacruz.gob.ar",
            localidad="Río Gallegos",
            dependencia="Juzgado de Paz",
            cargo="Grupal",
            circunscripcion="Primera",
        ),
    ]

    with patch(
        "foros.contactos.management.commands.importar_guia_judicial_sc.obtener_agentes_guia",
        return_value=agentes_mock,
    ):
        call_command("importar_guia_judicial_sc")

    assert Contacto.objects.filter(
        estudio=estudio_a,
        nombre="Juzgado de Paz (Río Gallegos)",
    ).exists()
    assert Contacto.objects.filter(
        estudio=estudio_b,
        nombre="Juzgado de Paz (Río Gallegos)",
    ).exists()
    assert not Contacto.objects.filter(
        estudio=estudio_inactivo,
        nombre="Juzgado de Paz (Río Gallegos)",
    ).exists()

    Contacto.objects.filter(nombre="Juzgado de Paz (Río Gallegos)").delete()
    with patch(
        "foros.contactos.management.commands.importar_guia_judicial_sc.obtener_agentes_guia",
        return_value=agentes_mock,
    ):
        call_command("importar_guia_judicial_sc", estudio="estudio-a")

    assert Contacto.objects.filter(
        estudio=estudio_a,
        nombre="Juzgado de Paz (Río Gallegos)",
    ).exists()
    assert not Contacto.objects.filter(
        estudio=estudio_b,
        nombre="Juzgado de Paz (Río Gallegos)",
    ).exists()
