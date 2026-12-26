"""Pruebas del contrato neutral de sistemas externos en ``core``."""

from __future__ import annotations

import ast
from datetime import UTC
from datetime import date
from datetime import datetime
from http import HTTPStatus
from pathlib import Path

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.espejo import espejar_causa_externa
from foros.core.espejo import obtener_sistema
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.sistemas import AdjuntoExterno
from foros.core.sistemas import DatosCausaExterna
from foros.core.sistemas import DetalleExterno
from foros.core.sistemas import EstadoSistemaDashboard
from foros.core.sistemas import ItemMenuSistema
from foros.core.sistemas import MovimientoExterno
from foros.core.sistemas import desregistrar_proveedor
from foros.core.sistemas import registrar_proveedor
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

CODIGO_FAKE = "pjn_prueba"
NOMBRE_FAKE = "PJN Prueba"


class ProveedorFicticio:
    codigo = CODIGO_FAKE
    nombre = NOMBRE_FAKE

    def __init__(self) -> None:
        self.cuentas_reespejadas: list[CuentaExterna] = []
        self.estado: EstadoSistemaDashboard | None = EstadoSistemaDashboard(
            codigo=self.codigo,
            nombre=self.nombre,
            conectado=False,
            sesion_activa=False,
            url_indice="/pjn-prueba/",
            url_login="/pjn-prueba/login/",
            url_renovar="/pjn-prueba/login/?renovar=1",
            novedades_sin_ver=0,
        )

    def re_espejar_cuenta(self, cuenta: CuentaExterna) -> int:
        self.cuentas_reespejadas.append(cuenta)
        return 1

    def obtener_detalle_y_movimientos(
        self,
        causa: Causa,
    ) -> tuple[DetalleExterno | None, list[MovimientoExterno]]:
        detalle = DetalleExterno(
            sistema_codigo=self.codigo,
            sistema_nombre=self.nombre,
            numero=causa.numero,
            link_detalle=f"https://pjn.test/causa/{causa.referencia_externa}",
        )
        movs = [
            MovimientoExterno(
                id=f"pjn-{causa.referencia_externa}-1",
                tipo="FIRMA DESPACHO",
                estado="PUBLICADO",
                generado_por="Juzgado Federal",
                codigo_escrito="ESC-42",
                descripcion="Despacho neutral desde proveedor ficticio.",
                fecha_publicacion=datetime(2026, 12, 20, 14, 30, tzinfo=UTC),
                link_escrito="https://pjn.test/escrito/42",
                adjuntos=(
                    AdjuntoExterno(
                        nombre="despacho-42.pdf",
                        url_descarga="/pjn-prueba/pdf/42/",
                    ),
                ),
            ),
        ]
        return detalle, movs

    def estado_dashboard(self, request) -> EstadoSistemaDashboard | None:
        return self.estado

    def item_menu(self) -> ItemMenuSistema | None:
        return None


@pytest.fixture
def proveedor_fake():
    proveedor = ProveedorFicticio()
    registrar_proveedor(proveedor)
    try:
        yield proveedor
    finally:
        desregistrar_proveedor(CODIGO_FAKE)


def test_espejar_causa_externa_crea_actualiza_y_conserva_notas() -> None:
    estudio = EstudioFactory(slug="estudio-pjn")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    sistema = obtener_sistema(CODIGO_FAKE, nombre=NOMBRE_FAKE)
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sistema,
        identificador="20-12345678-9",
    )

    datos = DatosCausaExterna(
        referencia_externa="CAF-100-2026",
        numero="CAF 100/2026",
        caratula="ACTOR C/ DEMANDADO S/ AMPARO",
        estado="EN LETRA",
        fecha_ult_mov=date(2026, 12, 18),
        juzgado_nombre="Juzgado Federal Nro 1",
        secretaria_nombre="Secretaría 3",
        organismo_nombre="ANSES",
        identificadores_cuenta=("20-12345678-9",),
    )

    causa = espejar_causa_externa(sistema, datos)

    assert causa.estudio == estudio
    assert causa.sistema == sistema
    assert causa.referencia_externa == "CAF-100-2026"
    assert causa.numero == "CAF 100/2026"
    assert causa.juzgado is not None
    assert causa.juzgado.nombre == "Juzgado Federal Nro 1"
    assert causa.secretaria is not None
    assert causa.secretaria.nombre == "Secretaría 3"
    assert causa.organismo is not None
    assert causa.organismo.nombre == "ANSES"
    assert causa.usuarios.filter(usuario=abogado).exists()

    causa.notas = "Nota manual protegida"
    causa.save(update_fields=["notas"])

    datos_actualizados = DatosCausaExterna(
        referencia_externa="CAF-100-2026",
        numero="CAF 100/2026",
        caratula="ACTOR C/ DEMANDADO S/ AMPARO (ACTUALIZADA)",
        estado="EN DESPACHO",
        fecha_ult_mov=date(2026, 12, 19),
        juzgado_nombre="Juzgado Federal Nro 1",
        secretaria_nombre="Secretaría 3",
        organismo_nombre="ANSES",
        identificadores_cuenta=("20-12345678-9",),
    )
    causa_act = espejar_causa_externa(sistema, datos_actualizados)

    assert causa_act.pk == causa.pk
    assert causa_act.caratula == "ACTOR C/ DEMANDADO S/ AMPARO (ACTUALIZADA)"
    assert causa_act.estado == "EN DESPACHO"
    assert causa_act.notas == "Nota manual protegida"


def test_guardar_cuenta_despacha_al_proveedor_registrado(
    proveedor_fake,
    user,
) -> None:
    sistema = obtener_sistema(CODIGO_FAKE, nombre=NOMBRE_FAKE)
    cuenta = CuentaExterna.objects.create(
        usuario=user,
        sistema=sistema,
        identificador="20-99999999-1",
    )

    assert proveedor_fake.cuentas_reespejadas == [cuenta]


def test_detalle_causa_usa_proveedor_neutral_y_restringe_cliente(
    proveedor_fake,
    client,
) -> None:
    estudio = EstudioFactory(slug="estudio-portal-pjn")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    contacto_cliente = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente PJN",
    )
    cliente_user = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_cliente,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
    )
    rol_actor, _ = RolContacto.objects.get_or_create(
        nombre="Cliente",
        defaults={"tipo_contacto": TipoContacto.CLIENTE},
    )
    sistema = obtener_sistema(CODIGO_FAKE, nombre=NOMBRE_FAKE)
    causa = espejar_causa_externa(
        sistema,
        DatosCausaExterna(
            referencia_externa="COM-555-2026",
            numero="COM 555/2026",
            caratula="PJN C/ PRUEBA",
        ),
        estudio=estudio,
    )
    CausaContacto.objects.create(
        causa=causa,
        contacto=contacto_cliente,
        rol=rol_actor,
        autorizado_portal=True,
        autorizado_por=abogado,
    )

    client.force_login(abogado)
    resp_abog = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_abog.status_code == HTTPStatus.OK
    assert resp_abog.context["tab_inicial"] == "movimientos"
    html_abog = resp_abog.content.decode()
    assert f"Movimientos de {NOMBRE_FAKE}" in html_abog
    assert "Despacho neutral desde proveedor ficticio." in html_abog
    assert "/pjn-prueba/pdf/42/" in html_abog
    assert "https://pjn.test/escrito/42" in html_abog
    assert "https://pjn.test/causa/COM-555-2026" in html_abog

    client.force_login(cliente_user)
    resp_cli = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_cli.status_code == HTTPStatus.OK
    html_cli = resp_cli.content.decode()
    assert "Despacho neutral desde proveedor ficticio." in html_cli
    assert "/pjn-prueba/pdf/42/" not in html_cli
    assert "https://pjn.test/escrito/42" not in html_cli
    assert "https://pjn.test/causa/COM-555-2026" not in html_cli


def test_api_movimientos_usa_proveedor_neutral(
    proveedor_fake,
    user,
) -> None:
    sistema = obtener_sistema(CODIGO_FAKE, nombre=NOMBRE_FAKE)
    causa = espejar_causa_externa(
        sistema,
        DatosCausaExterna(
            referencia_externa="CIV-777-2026",
            numero="CIV 777/2026",
            caratula="API NEUTRAL",
        ),
        estudio=user.estudio,
    )
    api_client = APIClient()
    api_client.force_authenticate(user)

    resp = api_client.get(reverse("api:causa-movimientos", args=[causa.pk]))
    assert resp.status_code == HTTPStatus.OK
    assert len(resp.data["results"]) == 1
    item = resp.data["results"][0]
    assert item["id"] == "pjn-CIV-777-2026-1"
    assert item["descripcion"] == "Despacho neutral desde proveedor ficticio."
    assert item["codigo_escrito"] == "ESC-42"


def test_dashboard_renderiza_estados_de_todos_los_proveedores(
    proveedor_fake,
    client,
    user,
) -> None:
    client.force_login(user)

    # 1. Desconectado
    html = client.get(reverse("dashboard")).content.decode()
    assert f"Conectar {NOMBRE_FAKE}" in html
    assert "Conectar SIPED" in html

    # 2. Conectado con novedades
    proveedor_fake.estado = EstadoSistemaDashboard(
        codigo=CODIGO_FAKE,
        nombre=NOMBRE_FAKE,
        conectado=True,
        sesion_activa=True,
        url_indice="/pjn-prueba/",
        url_login="/pjn-prueba/login/",
        url_renovar="/pjn-prueba/login/?renovar=1",
        novedades_sin_ver=3,
    )
    html = client.get(reverse("dashboard")).content.decode()
    assert f"{NOMBRE_FAKE} activo" in html
    assert ">3</span>" in html

    # 3. Sesión vencida
    proveedor_fake.estado = EstadoSistemaDashboard(
        codigo=CODIGO_FAKE,
        nombre=NOMBRE_FAKE,
        conectado=True,
        sesion_activa=False,
        url_indice="/pjn-prueba/",
        url_login="/pjn-prueba/login/",
        url_renovar="/pjn-prueba/login/?renovar=1",
        novedades_sin_ver=0,
    )
    html = client.get(reverse("dashboard")).content.decode()
    assert f"Sesión {NOMBRE_FAKE} vencida — Renovar" in html


def _es_guarda_type_checking(node: ast.If) -> bool:
    test = node.test
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _imports_siped_en_runtime(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    encontrados: list[str] = []

    def visitar(node: ast.AST) -> None:
        if isinstance(node, ast.If) and _es_guarda_type_checking(node):
            for hijo in node.orelse:
                visitar(hijo)
            return
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "foros.siped" or node.module.startswith("foros.siped."):
                encontrados.append(node.module)
        elif isinstance(node, ast.Import):
            encontrados.extend(
                alias.name
                for alias in node.names
                if alias.name == "foros.siped" or alias.name.startswith("foros.siped.")
            )
        for hijo in ast.iter_child_nodes(node):
            visitar(hijo)

    visitar(tree)
    return encontrados


def test_core_no_importa_foros_siped_en_runtime() -> None:
    core_dir = Path(__file__).resolve().parent.parent
    excluidos = {
        core_dir / "management" / "commands" / "espejar_siped.py",
    }
    infracciones: dict[str, list[str]] = {}
    for py_file in sorted(core_dir.rglob("*.py")):
        if "tests" in py_file.parts or "migrations" in py_file.parts:
            continue
        if py_file in excluidos:
            continue
        hallazgos = _imports_siped_en_runtime(py_file)
        if hallazgos:
            infracciones[str(py_file.relative_to(core_dir))] = hallazgos

    assert infracciones == {}
