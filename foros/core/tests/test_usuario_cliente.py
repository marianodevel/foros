from __future__ import annotations

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from http import HTTPStatus

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import ColorTablero
from foros.core.constants import TipoCausa
from foros.core.espejo import sistema_siped
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CeldaTablero
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.siped.models import Expediente
from foros.siped.models import Movimiento
from foros.users.adapters import AccountAdapter
from foros.users.models import TipoUsuario
from foros.users.models import User
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.permisos_catalogo import ROL_ASISTENTE
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.permisos_catalogo import ROL_LECTURA
from foros.users.permisos_catalogo import PermisoEstudio
from foros.users.services import purgar_clientes_expirados
from foros.users.tasks import purgar_clientes_expirados_task
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _crear_escenario_cliente():
    estudio = EstudioFactory(slug="est-portal")
    admin = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    asistente = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ASISTENTE),
    )
    lectura = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_LECTURA),
    )
    contacto_cliente = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Portal SA",
    )
    otro_contacto = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CONTRAPARTE,
        nombre="Contraparte SA",
    )
    rol_actor = RolContacto.objects.create(
        nombre="Actor portal",
        tipo_contacto=TipoContacto.CLIENTE,
    )
    cliente_user = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_cliente,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
    )
    return {
        "estudio": estudio,
        "admin": admin,
        "abogado": abogado,
        "asistente": asistente,
        "lectura": lectura,
        "contacto_cliente": contacto_cliente,
        "otro_contacto": otro_contacto,
        "rol_actor": rol_actor,
        "cliente_user": cliente_user,
    }


def _crear_causa_con_vinculo(datos, *, autorizado: bool = False):
    estudio = datos["estudio"]
    abogado = datos["abogado"]
    sistema = sistema_siped()
    CuentaExterna.objects.get_or_create(
        usuario=abogado,
        sistema=sistema,
        identificador="abog_portal",
        defaults={"activo": True},
    )
    expediente = Expediente.objects.create(
        usuario_asignado="abog_portal",
        numero_expediente="700/2026",
        caratula="Cliente Portal c/ Demanda",
    )
    Movimiento.objects.create(
        expediente=expediente,
        tipo="Providencia",
        descripcion="Traslado conferido al actor.",
        fecha_publicacion=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
        link_escrito="https://intranet.test/escrito/1",
    )
    causa = Causa.objects.get(
        estudio=estudio,
        sistema=sistema,
        referencia_externa=str(expediente.pk),
    )
    causa.notas = "NOTA INTERNA SECRETA DEL ESTUDIO"
    causa.save(update_fields=["notas"])

    Evento.objects.create(
        causa=causa,
        titulo="Audiencia conciliación",
        inicio="2026-12-28T10:00-03:00",
    )
    CeldaTablero.objects.create(
        causa=causa,
        titulo="PENDIENTE INTERNO TABLERO",
        color=ColorTablero.ROJO,
    )
    vinculo = CausaContacto.objects.create(
        causa=causa,
        contacto=datos["contacto_cliente"],
        rol=datos["rol_actor"],
        autorizado_portal=autorizado,
    )
    return causa, vinculo


def test_crear_usuario_cliente_desde_panel_estudio(client) -> None:
    estudio = EstudioFactory(slug="est-alta-cli")
    est_b = EstudioFactory(slug="est-alta-cli-b")
    admin = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    contacto_ok = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Gómez, María",
    )
    contacto_otro_tipo = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.ABOGADO,
        nombre="Otro Tipo",
    )
    contacto_otro_estudio = Contacto.objects.create(
        estudio=est_b,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Estudio B",
    )
    client.force_login(admin)

    resp_sin = client.post(
        reverse("estudio:usuario_crear"),
        {
            "tipo": TipoUsuario.CLIENTE,
            "username": "cli_sin_contacto",
            "email": "sin@cliente.test",
            "password": "ClaveSegura#2026!",
        },
    )
    assert resp_sin.status_code == HTTPStatus.OK
    assert not User.objects.filter(username="cli_sin_contacto").exists()

    for contacto_malo in (contacto_otro_tipo, contacto_otro_estudio):
        resp_bad = client.post(
            reverse("estudio:usuario_crear"),
            {
                "tipo": TipoUsuario.CLIENTE,
                "username": f"cli_malo_{contacto_malo.pk}",
                "contacto": contacto_malo.pk,
                "password": "ClaveSegura#2026!",
            },
        )
        assert resp_bad.status_code == HTTPStatus.OK
        assert not User.objects.filter(
            username=f"cli_malo_{contacto_malo.pk}",
        ).exists()

    resp_ok = client.post(
        reverse("estudio:usuario_crear"),
        {
            "tipo": TipoUsuario.CLIENTE,
            "username": "cli_maria",
            "name": "María Gómez",
            "email": "maria@cliente.test",
            "contacto": contacto_ok.pk,
            "password": "ClaveSegura#2026!",
            "permisos_extra": [PermisoEstudio.CAUSAS_ELIMINAR.value],
        },
    )
    assert resp_ok.status_code == HTTPStatus.FOUND
    creado = User.objects.get(username="cli_maria")
    assert creado.es_cliente is True
    assert creado.contacto == contacto_ok
    assert creado.rol.nombre == ROL_CLIENTE
    assert creado.permisos_efectivos() == frozenset({PermisoEstudio.CAUSAS_VER.value})


def test_cliente_no_puede_escalar_privilegios() -> None:
    datos = _crear_escenario_cliente()
    estudio = datos["estudio"]
    cliente = datos["cliente_user"]

    cliente.rol = estudio.roles.get(nombre=ROL_ADMINISTRADOR)
    with pytest.raises(ValidationError):
        cliente.save()
    cliente.refresh_from_db()

    cliente.is_superuser = True
    with pytest.raises(ValidationError):
        cliente.save()
    cliente.refresh_from_db()

    cliente.rol = estudio.roles.get(nombre=ROL_ABOGADO)
    cliente.permisos_extra = [
        PermisoEstudio.CAUSAS_ELIMINAR.value,
        PermisoEstudio.ADMINISTRAR_USUARIOS.value,
    ]
    cliente.save()
    assert cliente.permisos_efectivos() == frozenset({PermisoEstudio.CAUSAS_VER.value})
    assert cliente.es_administrador_estudio() is False


def test_permisos_para_autorizar_y_validar_tipo_contacto(client) -> None:
    datos = _crear_escenario_cliente()
    causa, vinculo = _crear_causa_con_vinculo(datos, autorizado=False)
    api = APIClient()

    for sin_permiso in (datos["asistente"], datos["lectura"]):
        client.force_login(sin_permiso)
        assert (
            client.post(
                reverse("core:causa_contacto_autorizar", args=[causa.pk, vinculo.pk]),
            ).status_code
            == HTTPStatus.FORBIDDEN
        )
        api.force_authenticate(sin_permiso)
        assert (
            api.post(
                reverse("api:causa-contacto-autorizar", args=[vinculo.pk]),
                {"autorizado": True},
                format="json",
            ).status_code
            == HTTPStatus.FORBIDDEN
        )

    vinculo_contra = CausaContacto.objects.create(
        causa=causa,
        contacto=datos["otro_contacto"],
        rol=datos["rol_actor"],
    )
    api.force_authenticate(datos["abogado"])
    assert (
        api.post(
            reverse("api:causa-contacto-autorizar", args=[vinculo_contra.pk]),
            {"autorizado": True},
            format="json",
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )


def test_flujo_vinculo_autorizacion_y_revocacion_cliente(client) -> None:
    datos = _crear_escenario_cliente()
    abogado = datos["abogado"]
    cliente = datos["cliente_user"]
    causa, vinculo = _crear_causa_con_vinculo(datos, autorizado=False)
    api = APIClient()

    # Sin autorización expresa: NO ve la causa en web ni API
    client.force_login(cliente)
    lista_resp = client.get(reverse("core:causa_lista"))
    assert lista_resp.status_code == HTTPStatus.OK
    assert b"700/2026" not in lista_resp.content
    assert (
        client.get(reverse("core:causa_detalle", args=[causa.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    api.force_authenticate(cliente)
    assert api.get(reverse("api:causa-list")).json()["results"] == []
    assert (
        api.get(reverse("api:causa-movimientos", args=[causa.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )

    # Abogado autoriza vía web
    client.force_login(abogado)
    resp_auth = client.post(
        reverse("core:causa_contacto_autorizar", args=[causa.pk, vinculo.pk]),
    )
    assert resp_auth.status_code == HTTPStatus.FOUND
    vinculo.refresh_from_db()
    assert vinculo.autorizado_portal is True
    assert vinculo.autorizado_por == abogado
    assert vinculo.autorizado_en is not None

    # Ahora SÍ ve datos generales, movimientos y eventos, sin info interna
    client.force_login(cliente)
    detalle = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert detalle.status_code == HTTPStatus.OK
    cuerpo = detalle.content.decode()
    assert "700/2026" in cuerpo
    assert "Traslado conferido al actor." in cuerpo
    assert "Audiencia conciliación" in cuerpo
    assert "NOTA INTERNA SECRETA DEL ESTUDIO" not in cuerpo
    assert "PENDIENTE INTERNO TABLERO" not in cuerpo
    assert "tab-contactos" not in cuerpo
    assert "tab-pendientes" not in cuerpo
    assert "https://intranet.test/escrito/1" not in cuerpo

    causas_api = api.get(reverse("api:causa-list")).json()["results"]
    assert len(causas_api) == 1
    assert "notas" not in causas_api[0]
    assert "sistema" not in causas_api[0]
    assert "referencia_externa" not in causas_api[0]
    movs_api = api.get(reverse("api:causa-movimientos", args=[causa.pk])).json()
    assert len(movs_api["results"]) == 1

    # Revocar acceso vía API corta el acceso inmediatamente
    api.force_authenticate(abogado)
    resp_rev = api.post(
        reverse("api:causa-contacto-autorizar", args=[vinculo.pk]),
        {"autorizado": False},
        format="json",
    )
    assert resp_rev.status_code == HTTPStatus.OK
    assert resp_rev.json()["autorizado_portal"] is False
    assert (
        client.get(reverse("core:causa_detalle", args=[causa.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )


def test_cliente_redirecciones_bloqueos_y_aislamiento_entre_estudios(client) -> None:
    datos = _crear_escenario_cliente()
    cliente = datos["cliente_user"]
    client.force_login(cliente)

    resp_home = client.get(reverse("home"))
    assert resp_home.status_code == HTTPStatus.FOUND
    assert resp_home.url == reverse("core:causa_lista")

    resp_dash = client.get(reverse("dashboard"))
    assert resp_dash.status_code == HTTPStatus.FOUND
    assert resp_dash.url == reverse("core:causa_lista")

    for url_name in (
        "core:tablero_causas",
        "agenda:lista",
        "contactos:lista",
        "estudio:inicio",
        "core:causa_crear",
    ):
        assert client.get(reverse(url_name)).status_code == HTTPStatus.FORBIDDEN

    api = APIClient()
    api.force_authenticate(cliente)
    for api_name in (
        "api:tablero-celda-list",
        "api:contacto-list",
        "api:evento-list",
        "api:cita-list",
        "api:causa-contacto-list",
    ):
        assert api.get(reverse(api_name)).status_code == HTTPStatus.FORBIDDEN

    est_b = EstudioFactory(slug="est-portal-b")
    causa_b = Causa.objects.create(
        estudio=est_b,
        tipo=TipoCausa.JUDICIAL,
        numero="B-99/2026",
    )
    assert (
        client.get(reverse("core:causa_detalle", args=[causa_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )


def test_cliente_ttl_por_defecto_y_personalizado(client) -> None:
    datos = _crear_escenario_cliente()
    estudio = datos["estudio"]
    cliente = datos["cliente_user"]
    miembro = datos["abogado"]

    assert miembro.expira_en is None
    assert cliente.expira_en is not None
    margen = cliente.expira_en - timezone.now()
    assert timedelta(hours=23, minutes=55) < margen < timedelta(hours=24, minutes=5)

    contacto_48 = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente 48h",
    )
    client.force_login(datos["admin"])
    resp = client.post(
        reverse("estudio:usuario_crear"),
        {
            "tipo": TipoUsuario.CLIENTE,
            "username": "cli_48h",
            "contacto": contacto_48.pk,
            "duracion_horas": 48,
            "password": "ClaveSegura#2026!",
        },
    )
    assert resp.status_code == HTTPStatus.FOUND
    cli_48 = User.objects.get(username="cli_48h")
    margen_48 = cli_48.expira_en - timezone.now()
    assert (
        timedelta(hours=47, minutes=55) < margen_48 < timedelta(hours=48, minutes=5)
    )


def test_purga_clientes_expirados_servicio_tarea_comando_y_panel(client) -> None:
    datos = _crear_escenario_cliente()
    estudio = datos["estudio"]
    causa, vinculo = _crear_causa_con_vinculo(datos, autorizado=True)
    cliente_vencido = datos["cliente_user"]
    cliente_vencido.expira_en = timezone.now() - timedelta(minutes=5)
    cliente_vencido.save(update_fields=["expira_en"])

    contacto_vigente = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Vigente SA",
    )
    cliente_vigente = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_vigente,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
    )

    # Servicio purga solo clientes expirados y conserva dominio
    assert purgar_clientes_expirados() == 1
    assert not User.objects.filter(pk=cliente_vencido.pk).exists()
    assert User.objects.filter(pk=cliente_vigente.pk).exists()
    assert User.objects.filter(pk=datos["abogado"].pk).exists()
    assert Contacto.objects.filter(pk=datos["contacto_cliente"].pk).exists()
    assert Causa.objects.filter(pk=causa.pk).exists()
    assert CausaContacto.objects.filter(pk=vinculo.pk).exists()

    # Tarea Celery y comando de management
    cliente_vigente.expira_en = timezone.now() - timedelta(minutes=1)
    cliente_vigente.save(update_fields=["expira_en"])
    assert purgar_clientes_expirados_task() == 1
    assert not User.objects.filter(pk=cliente_vigente.pk).exists()

    otro_contacto = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Comando SA",
    )
    cli_cmd = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=otro_contacto,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
        expira_en=timezone.now() - timedelta(minutes=2),
    )
    call_command("purgar_clientes_expirados")
    assert not User.objects.filter(pk=cli_cmd.pk).exists()

    # Listado /estudio/usuarios/ purga al instante
    contacto_panel = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Panel SA",
    )
    cli_panel = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_panel,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
        expira_en=timezone.now() - timedelta(minutes=2),
    )
    client.force_login(datos["admin"])
    resp_lista = client.get(reverse("estudio:usuarios_lista"))
    assert resp_lista.status_code == HTTPStatus.OK
    assert not User.objects.filter(pk=cli_panel.pk).exists()


def test_cliente_expirado_bloqueo_middleware_login_y_api(client) -> None:
    datos = _crear_escenario_cliente()
    estudio = datos["estudio"]
    cliente = datos["cliente_user"]
    cliente.set_password("ClaveCliente#2026!")
    cliente.save()

    # Middleware: cierra sesión, elimina usuario y redirige al login
    client.force_login(cliente)
    cliente.expira_en = timezone.now() - timedelta(minutes=1)
    cliente.save(update_fields=["expira_en"])
    resp = client.get(reverse("core:causa_lista"))
    assert resp.status_code == HTTPStatus.FOUND
    assert resp.url == reverse("account_login")
    assert not User.objects.filter(pk=cliente.pk).exists()

    # Login (AccountAdapter.authenticate): rechaza y elimina cuenta expirada
    contacto_login = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Login Exp SA",
    )
    cli_login = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_login,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
        expira_en=timezone.now() - timedelta(minutes=1),
    )
    cli_login.set_password("ClaveCliente#2026!")
    cli_login.save()
    rf = RequestFactory()
    request = rf.post(reverse("account_login"))
    autenticado = AccountAdapter().authenticate(
        request,
        username=cli_login.username,
        password="ClaveCliente#2026!",  # noqa: S106
    )
    assert autenticado is None
    assert not User.objects.filter(pk=cli_login.pk).exists()

    # API con Token DRF antes de la purga: 403 Forbidden
    contacto_api = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="API Exp SA",
    )
    cli_api = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_api,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
        expira_en=timezone.now() - timedelta(minutes=1),
    )
    token = Token.objects.create(user=cli_api)
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    assert api.get(reverse("api:causa-list")).status_code == HTTPStatus.FORBIDDEN
