"""Pruebas de activación y desactivación de módulos (global, plan, estudio y .env)."""

from __future__ import annotations

from http import HTTPStatus
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import RequestFactory
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.funciones import CACHE_KEY_GLOBAL
from foros.core.funciones import _cache_key_estudio
from foros.core.funciones import establecer_funcion_estudio
from foros.core.funciones import establecer_funcion_global
from foros.core.funciones import establecer_plan_estudio
from foros.core.funciones import evaluar_funcion
from foros.core.funciones import funcion_activa
from foros.core.funciones import funciones_activas
from foros.core.funciones_catalogo import Funcion
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CuentaExterna
from foros.core.models import EstadoFuncionEstudio
from foros.core.models import EstadoFuncionGlobal
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.pjn.models import SesionPJN
from foros.pjn.polling import ejecutar_polling_usuario_pjn
from foros.pjn.polling import encolar_polling_pjn
from foros.siped.fases.polling_cambios import ejecutar_polling_usuario
from foros.siped.fases.polling_cambios import encolar_polling_cambios
from foros.siped.models import SesionSIPED
from foros.siped.push import enviar_resumen_push
from foros.users.adapters import AccountAdapter
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.services import crear_usuario_en_estudio
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _crear_estudio_y_roles(slug: str):
    estudio = EstudioFactory(slug=slug)
    admin = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    return estudio, admin, abogado


def _crear_superusuario(estudio):
    return UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ADMINISTRADOR),
        is_superuser=True,
        is_staff=True,
    )


def _crear_cliente(estudio):
    contacto = Contacto.objects.create(
        estudio=estudio,
        nombre="Cliente Portal",
        tipo=TipoContacto.CLIENTE,
    )
    return UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
    )


# ---------------------------------------------------------------------------
# Catálogo, defaults, dependencias y precedencia
# ---------------------------------------------------------------------------


def test_defaults_catalogo_y_registro_publico() -> None:
    with override_settings(ACCOUNT_ALLOW_REGISTRATION=False):
        activas = funciones_activas()
        assert Funcion.CAUSAS.value in activas
        assert Funcion.TABLERO.value in activas
        assert Funcion.AGENDA.value in activas
        assert Funcion.CONTACTOS.value in activas
        assert Funcion.SIPED.value in activas
        assert Funcion.PJN.value in activas
        assert Funcion.PORTAL_CLIENTES.value in activas
        assert Funcion.API_REST.value in activas
        assert Funcion.MFA.value in activas
        assert Funcion.REGISTRO_PUBLICO.value not in activas

    with override_settings(ACCOUNT_ALLOW_REGISTRATION=True):
        assert funcion_activa(Funcion.REGISTRO_PUBLICO.value) is True


def test_dependencias_transitivas_causas_y_contactos() -> None:
    estudio = EstudioFactory(slug="estudio-deps")

    establecer_funcion_estudio(estudio, Funcion.CAUSAS.value, activa=False)
    assert funcion_activa(Funcion.CAUSAS.value, estudio=estudio) is False
    assert funcion_activa(Funcion.TABLERO.value, estudio=estudio) is False
    assert funcion_activa(Funcion.PORTAL_CLIENTES.value, estudio=estudio) is False
    assert evaluar_funcion(
        Funcion.TABLERO.value,
        estudio=estudio,
    ).motivo_bloqueo == "dependencia"

    # No se puede activar tablero si causas está inactiva.
    with pytest.raises(ValidationError):
        establecer_funcion_estudio(estudio, Funcion.TABLERO.value, activa=True)

    # Reactivar causas rehabilita tablero y portal_clientes.
    establecer_funcion_estudio(estudio, Funcion.CAUSAS.value, activa=True)
    assert funcion_activa(Funcion.TABLERO.value, estudio=estudio) is True
    assert funcion_activa(Funcion.PORTAL_CLIENTES.value, estudio=estudio) is True

    # Desactivar contactos también apaga portal_clientes.
    establecer_funcion_estudio(estudio, Funcion.CONTACTOS.value, activa=False)
    assert funcion_activa(Funcion.PORTAL_CLIENTES.value, estudio=estudio) is False


def test_precedencia_estricta_env_global_plan_estudio() -> None:
    estudio = EstudioFactory(slug="estudio-prec")

    # 1. .env domina sobre todo
    with override_settings(FOROS_FUNCIONES_DESHABILITADAS=["agenda"]):
        estado = evaluar_funcion(Funcion.AGENDA.value, estudio=estudio)
        assert estado.activa is False
        assert estado.motivo_bloqueo == "entorno"
        assert estado.puede_editar_estudio is False
        with pytest.raises(ValidationError):
            establecer_funcion_global(Funcion.AGENDA.value, activa=True)
        with pytest.raises(ValidationError):
            establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=True)

    # 2. Global domina sobre plan y estudio
    establecer_funcion_global(Funcion.AGENDA.value, activa=False)
    estado = evaluar_funcion(Funcion.AGENDA.value, estudio=estudio)
    assert estado.activa is False
    assert estado.motivo_bloqueo == "global"
    assert estado.puede_editar_estudio is False
    with pytest.raises(ValidationError):
        establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=True)

    # 3. Plan del estudio domina sobre preferencia del estudio
    establecer_funcion_global(Funcion.AGENDA.value, activa=True)
    establecer_plan_estudio(estudio, Funcion.AGENDA.value, habilitada=False)
    estado = evaluar_funcion(Funcion.AGENDA.value, estudio=estudio)
    assert estado.activa is False
    assert estado.motivo_bloqueo == "plan"
    assert estado.puede_editar_estudio is False
    with pytest.raises(ValidationError):
        establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=True)

    # 4. Incluida en plan -> admin del estudio puede alternar
    establecer_plan_estudio(estudio, Funcion.AGENDA.value, habilitada=True)
    establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=False)
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio) is False
    establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=True)
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio) is True


def test_aislamiento_entre_estudios_y_preservacion_permisos_rol() -> None:
    estudio_a, _, abogado_a = _crear_estudio_y_roles("estudio-a")
    estudio_b = EstudioFactory(slug="estudio-b")
    permisos_antes = abogado_a.rol.permisos.copy()

    establecer_plan_estudio(estudio_a, Funcion.AGENDA.value, habilitada=False)
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio_a) is False
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio_b) is True

    # Los permisos del rol no se modifican al desactivar/reactivar.
    abogado_a.rol.refresh_from_db()
    assert abogado_a.rol.permisos == permisos_antes

    establecer_plan_estudio(estudio_a, Funcion.AGENDA.value, habilitada=True)
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio_a) is True
    abogado_a.rol.refresh_from_db()
    assert abogado_a.rol.permisos == permisos_antes


def test_cache_e_invalidacion_por_senales() -> None:
    estudio = EstudioFactory(slug="estudio-cache")
    assert funcion_activa(Funcion.TABLERO.value, estudio=estudio) is True
    assert cache.get(CACHE_KEY_GLOBAL) is not None
    assert cache.get(_cache_key_estudio(estudio.pk)) is not None

    # Edición directa vía ORM invalida caché automáticamente por señales.
    EstadoFuncionGlobal.objects.create(codigo=Funcion.TABLERO.value, activa=False)
    assert funcion_activa(Funcion.TABLERO.value, estudio=estudio) is False

    EstadoFuncionGlobal.objects.filter(codigo=Funcion.TABLERO.value).update(activa=True)
    EstadoFuncionGlobal.objects.get(codigo=Funcion.TABLERO.value).save()
    assert funcion_activa(Funcion.TABLERO.value, estudio=estudio) is True

    EstadoFuncionEstudio.objects.create(
        estudio=estudio,
        codigo=Funcion.TABLERO.value,
        habilitada_sistema=False,
    )
    assert funcion_activa(Funcion.TABLERO.value, estudio=estudio) is False


# ---------------------------------------------------------------------------
# Bloqueo HTTP 403 en vistas HTML y middleware
# ---------------------------------------------------------------------------


def test_vistas_html_responden_403_cuando_modulo_desactivado(client) -> None:
    estudio, admin, _ = _crear_estudio_y_roles("estudio-403")
    causa = Causa.objects.create(estudio=estudio, numero="EXP-1", caratula="Prueba")
    client.force_login(admin)

    establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=False)
    for url in (
        reverse("agenda:lista"),
        reverse("agenda:calendario"),
    ):
        resp = client.get(url)
        assert resp.status_code == HTTPStatus.FORBIDDEN
        assert "Agenda y calendario" in resp.content.decode()
    resp_imp = client.post(reverse("core:tablero_importar_eventos", args=[causa.pk]))
    assert resp_imp.status_code == HTTPStatus.FORBIDDEN

    establecer_funcion_estudio(estudio, Funcion.TABLERO.value, activa=False)
    resp = client.get(reverse("core:tablero_causas"))
    assert resp.status_code == HTTPStatus.FORBIDDEN
    assert "Tablero operativo" in resp.content.decode()

    establecer_funcion_estudio(estudio, Funcion.CONTACTOS.value, activa=False)
    assert client.get(reverse("contactos:lista")).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.get(reverse("estudio:roles_contacto_lista")).status_code
        == HTTPStatus.FORBIDDEN
    )

    establecer_funcion_estudio(estudio, Funcion.CAUSAS.value, activa=False)
    assert client.get(reverse("core:causa_lista")).status_code == HTTPStatus.FORBIDDEN

    establecer_funcion_estudio(estudio, Funcion.SIPED.value, activa=False)
    assert client.get(reverse("siped:indice")).status_code == HTTPStatus.FORBIDDEN
    assert client.get(reverse("siped:login")).status_code == HTTPStatus.FORBIDDEN
    assert client.get(reverse("siped:movel_index")).status_code == HTTPStatus.FORBIDDEN

    establecer_funcion_estudio(estudio, Funcion.PJN.value, activa=False)
    assert client.get(reverse("pjn:indice")).status_code == HTTPStatus.FORBIDDEN
    assert client.get(reverse("pjn:login")).status_code == HTTPStatus.FORBIDDEN

    # Si ambos sistemas externos están inactivos, /cuentas/ también da 403.
    assert client.get(reverse("core:cuentas")).status_code == HTTPStatus.FORBIDDEN

    establecer_funcion_estudio(estudio, Funcion.MFA.value, activa=False)
    assert client.get(reverse("mfa_index")).status_code == HTTPStatus.FORBIDDEN


def test_portal_clientes_bloquea_acceso_y_creacion_pero_permite_logout(client) -> None:
    estudio, admin, _ = _crear_estudio_y_roles("estudio-portal")
    cliente_user = _crear_cliente(estudio)
    causa = Causa.objects.create(estudio=estudio, numero="CLI-1", caratula="Cliente")
    rol_cli, _ = RolContacto.objects.get_or_create(
        nombre="Cliente",
        defaults={"tipo_contacto": TipoContacto.CLIENTE},
    )
    vinculo = CausaContacto.objects.create(
        causa=causa,
        contacto=cliente_user.contacto,
        rol=rol_cli,
    )

    establecer_funcion_estudio(estudio, Funcion.PORTAL_CLIENTES.value, activa=False)

    # Cliente existente no puede navegar, pero sí cerrar sesión.
    client.force_login(cliente_user)
    resp = client.get(reverse("core:causa_lista"))
    assert resp.status_code == HTTPStatus.FORBIDDEN
    assert "Portal de clientes" in resp.content.decode()
    assert client.post(reverse("account_logout")).status_code in {
        HTTPStatus.OK,
        HTTPStatus.FOUND,
    }

    # Admin no puede autorizar cliente ni crear un nuevo cliente.
    client.force_login(admin)
    resp_auth = client.post(
        reverse("core:causa_contacto_autorizar", args=[causa.pk, vinculo.pk]),
    )
    assert resp_auth.status_code == HTTPStatus.FORBIDDEN

    otro_contacto = Contacto.objects.create(
        estudio=estudio,
        nombre="Otro Cliente",
        tipo=TipoContacto.CLIENTE,
    )
    with pytest.raises(ValidationError):
        crear_usuario_en_estudio(
            estudio=estudio,
            username="nuevo_cli",
            name="Nuevo Cliente",
            email="nuevo@test.com",
            tipo=TipoUsuario.CLIENTE,
            contacto=otro_contacto,
        )


def test_registro_publico_bloquea_signup_con_403(client) -> None:
    rf = RequestFactory()
    with override_settings(ACCOUNT_ALLOW_REGISTRATION=False):
        assert AccountAdapter().is_open_for_signup(rf.get("/accounts/signup/")) is False
        resp = client.get(reverse("account_signup"))
        assert resp.status_code == HTTPStatus.FORBIDDEN
        assert "Registro público" in resp.content.decode()

    establecer_funcion_global(Funcion.REGISTRO_PUBLICO.value, activa=True)
    assert AccountAdapter().is_open_for_signup(rf.get("/accounts/signup/")) is True
    assert client.get(reverse("account_signup")).status_code == HTTPStatus.OK


# ---------------------------------------------------------------------------
# API REST
# ---------------------------------------------------------------------------


def test_api_rest_y_modulos_responden_403_json() -> None:
    estudio = EstudioFactory(slug="estudio-api")
    superu = _crear_superusuario(estudio)
    superu.set_password("clave-segura-123")
    superu.save(update_fields=["password"])

    api = APIClient()
    api.force_authenticate(superu)

    # Desactivar api_rest para el estudio bloquea endpoints y auth-token.
    establecer_funcion_estudio(estudio, Funcion.API_REST.value, activa=False)
    for url in (
        reverse("api:causa-list"),
        reverse("api:user-list"),
        reverse("api-schema"),
    ):
        resp = api.get(url)
        assert resp.status_code == HTTPStatus.FORBIDDEN
        assert "API REST" in resp.data["detail"]

    resp_tok = APIClient().post(
        reverse("obtain_auth_token"),
        {"username": superu.username, "password": "clave-segura-123"},
    )
    assert resp_tok.status_code == HTTPStatus.FORBIDDEN

    # Reactivar api_rest y apagar solo causas -> causas da 403, users da 200.
    establecer_funcion_estudio(estudio, Funcion.API_REST.value, activa=True)
    establecer_funcion_estudio(estudio, Funcion.CAUSAS.value, activa=False)
    assert api.get(reverse("api:causa-list")).status_code == HTTPStatus.FORBIDDEN
    assert api.get(reverse("api:user-list")).status_code == HTTPStatus.OK


# ---------------------------------------------------------------------------
# Ocultamiento en UI y sincronización con SistemaExterno
# ---------------------------------------------------------------------------


def test_ui_oculta_enlaces_widgets_y_tabs_desactivados(client) -> None:
    estudio, admin, _ = _crear_estudio_y_roles("estudio-ui")
    causa = Causa.objects.create(estudio=estudio, numero="UI-1", caratula="Visible")
    client.force_login(admin)

    establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=False)
    establecer_funcion_estudio(estudio, Funcion.TABLERO.value, activa=False)
    establecer_funcion_estudio(estudio, Funcion.CONTACTOS.value, activa=False)
    establecer_funcion_estudio(estudio, Funcion.SIPED.value, activa=False)
    establecer_funcion_estudio(estudio, Funcion.PJN.value, activa=False)
    establecer_funcion_estudio(estudio, Funcion.MFA.value, activa=False)

    html_dash = client.get(reverse("dashboard")).content.decode()
    assert "Agenda del día" not in html_dash
    assert "Pendientes del Tablero" not in html_dash
    assert "Calendario" not in html_dash
    assert "Conectar SIPED" not in html_dash
    assert "Causas recientes" in html_dash

    html_causa = client.get(
        reverse("core:causa_detalle", args=[causa.pk]),
    ).content.decode()
    assert 'id="tab-btn-eventos"' not in html_causa
    assert 'id="tab-btn-pendientes"' not in html_causa
    assert 'id="tab-btn-contactos"' not in html_causa
    assert 'id="tab-btn-movimientos"' not in html_causa

    html_perfil = client.get(
        reverse("users:detail", args=[admin.username]),
    ).content.decode()
    assert "Cuentas externas" not in html_perfil
    assert reverse("mfa_index") not in html_perfil


def test_sincronizacion_bidireccional_sistema_externo(client) -> None:
    estudio = EstudioFactory(slug="estudio-sis")
    superu = _crear_superusuario(estudio)
    sistema, _ = SistemaExterno.objects.get_or_create(
        codigo="siped",
        defaults={"nombre": "SIPED", "activo": True},
    )

    establecer_funcion_global(Funcion.SIPED.value, activa=False, actor=superu)
    sistema.refresh_from_db()
    assert sistema.activo is False

    # Desde /sistema/sistemas-externos/ se reactiva y actualiza EstadoFuncionGlobal.
    client.force_login(superu)
    client.post(reverse("sistema:sistema_cambiar_estado", args=[sistema.pk]))
    sistema.refresh_from_db()
    assert sistema.activo is True
    assert funcion_activa(Funcion.SIPED.value) is True


# ---------------------------------------------------------------------------
# Tareas Celery (polling y push)
# ---------------------------------------------------------------------------


def test_polling_y_push_se_omiten_cuando_modulo_esta_desactivado() -> None:
    estudio = EstudioFactory(slug="estudio-celery")
    user = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    sis_siped, _ = SistemaExterno.objects.get_or_create(
        codigo="siped",
        defaults={"nombre": "SIPED", "activo": True},
    )
    sis_pjn, _ = SistemaExterno.objects.get_or_create(
        codigo="pjn",
        defaults={"nombre": "PJN", "activo": True},
    )
    CuentaExterna.objects.create(
        usuario=user,
        sistema=sis_siped,
        identificador="abogado_siped",
    )
    CuentaExterna.objects.create(
        usuario=user,
        sistema=sis_pjn,
        identificador="20123456789",
    )
    SesionSIPED.objects.create(
        username_intranet="abogado_siped",
        cookies_cifradas="enc",
        estado=SesionSIPED.Estado.ACTIVA,
    )
    SesionPJN.objects.create(
        cuit="20123456789",
        tokens_cifrados="enc",
        estado=SesionPJN.Estado.ACTIVA,
    )

    # Desactivado por estudio -> se omite polling y push
    establecer_funcion_estudio(estudio, Funcion.SIPED.value, activa=False)
    establecer_funcion_estudio(estudio, Funcion.PJN.value, activa=False)
    with patch("foros.siped.fases.polling_cambios.current_app.send_task") as m_siped:
        assert encolar_polling_cambios() == 0
        m_siped.assert_not_called()
    assert "desactivado" in ejecutar_polling_usuario("abogado_siped").lower()
    assert enviar_resumen_push("abogado_siped", 1, 2)["omitido"] is True

    with patch("foros.pjn.polling.current_app.send_task") as m_pjn:
        assert encolar_polling_pjn() == 0
        m_pjn.assert_not_called()
    assert ejecutar_polling_usuario_pjn("20123456789")["omitido"] == 1

    # Desactivado globalmente -> retorno inmediato
    establecer_funcion_global(Funcion.SIPED.value, activa=False)
    establecer_funcion_global(Funcion.PJN.value, activa=False)
    assert encolar_polling_cambios() == 0
    assert encolar_polling_pjn() == 0


# ---------------------------------------------------------------------------
# Paneles de administración (/sistema/ y /estudio/)
# ---------------------------------------------------------------------------


def test_panel_sistema_y_plan_por_estudio(client) -> None:
    estudio, admin, abogado = _crear_estudio_y_roles("estudio-panel")
    superu = _crear_superusuario(estudio)

    # Solo superusuario accede a /sistema/funciones/
    client.force_login(admin)
    assert (
        client.get(reverse("sistema:funciones_lista")).status_code
        == HTTPStatus.FORBIDDEN
    )

    client.force_login(superu)
    resp = client.get(reverse("sistema:funciones_lista"))
    assert resp.status_code == HTTPStatus.OK
    assert "Tablero operativo" in resp.content.decode()

    # Toggle global desde panel
    client.post(
        reverse("sistema:funcion_cambiar_estado", args=[Funcion.AGENDA.value]),
    )
    assert funcion_activa(Funcion.AGENDA.value) is False

    # Bloqueado por .env no puede activarse desde panel
    with override_settings(FOROS_FUNCIONES_DESHABILITADAS=["agenda"]):
        resp_env = client.post(
            reverse("sistema:funcion_cambiar_estado", args=[Funcion.AGENDA.value]),
            follow=True,
        )
        assert resp_env.status_code == HTTPStatus.OK
        assert funcion_activa(Funcion.AGENDA.value) is False
        assert "entorno" in resp_env.content.decode().lower()

    # Reactivar global y excluir del plan del estudio
    client.post(
        reverse("sistema:funcion_cambiar_estado", args=[Funcion.AGENDA.value]),
    )
    assert funcion_activa(Funcion.AGENDA.value) is True

    client.post(
        reverse(
            "sistema:estudio_funcion_cambiar_plan",
            args=[estudio.pk, Funcion.AGENDA.value],
        ),
    )
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio) is False

    # Abogado no accede a /estudio/funciones/
    client.force_login(abogado)
    assert (
        client.get(reverse("estudio:funciones_lista")).status_code
        == HTTPStatus.FORBIDDEN
    )

    # Admin del estudio accede, pero NO puede activar módulo excluido del plan
    client.force_login(admin)
    html_est = client.get(reverse("estudio:funciones_lista")).content.decode()
    assert "No incluida en el plan del estudio" in html_est
    client.post(
        reverse("estudio:funcion_cambiar_estado", args=[Funcion.AGENDA.value]),
    )
    assert funcion_activa(Funcion.AGENDA.value, estudio=estudio) is False

    # Sí puede desactivar/reactivar módulo incluido en su plan
    client.post(
        reverse("estudio:funcion_cambiar_estado", args=[Funcion.CONTACTOS.value]),
    )
    assert funcion_activa(Funcion.CONTACTOS.value, estudio=estudio) is False
    client.post(
        reverse("estudio:funcion_cambiar_estado", args=[Funcion.CONTACTOS.value]),
    )
    assert funcion_activa(Funcion.CONTACTOS.value, estudio=estudio) is True


# ---------------------------------------------------------------------------
# Endurecimiento hermético de SIPED y PJN
# ---------------------------------------------------------------------------


def test_siped_y_pjn_bloquean_bypass_sin_sesion_django(client) -> None:
    from foros.pjn.models import ActuacionPJN  # noqa: PLC0415
    from foros.pjn.models import ExpedientePJN  # noqa: PLC0415

    estudio, _, abogado = _crear_estudio_y_roles("estudio-hermetico")
    sis_siped, _ = SistemaExterno.objects.get_or_create(
        codigo="siped",
        defaults={"nombre": "SIPED", "activo": True},
    )
    sis_pjn, _ = SistemaExterno.objects.get_or_create(
        codigo="pjn",
        defaults={"nombre": "PJN", "activo": True},
    )
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sis_siped,
        identificador="siped_plan_off",
    )
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sis_pjn,
        identificador="20999999999",
    )
    exp = ExpedientePJN.objects.create(
        cuit_usuario="20999999999",
        pjn_id=777,
        clave="CAF 777/2026",
        caratula="TEST",
    )
    act = ActuacionPJN.objects.create(
        expediente=exp,
        pjn_id=888,
        detalle="Actuación prueba",
    )

    establecer_plan_estudio(estudio, Funcion.SIPED.value, habilitada=False)
    establecer_plan_estudio(estudio, Funcion.PJN.value, habilitada=False)

    # Usuario ANÓNIMO intentando login en SIPED con cuenta de estudio sin plan
    with patch("foros.siped.session_manager.autenticar_en_siped") as m_siped_auth:
        resp = client.post(
            reverse("siped:login"),
            {"username": "siped_plan_off", "password": "secret"},
        )
        assert resp.status_code == HTTPStatus.FORBIDDEN
        m_siped_auth.assert_not_called()

    # Usuario ANÓNIMO con sesión previa en PWA móvil SIPED
    session = client.session
    session["siped_cookies"] = {"JSESSIONID": "abc"}
    session["siped_username"] = "siped_plan_off"
    session.save()
    assert client.get(reverse("siped:movel_index")).status_code == HTTPStatus.FORBIDDEN

    # Usuario ANÓNIMO intentando login en PJN con CUIT de estudio sin plan
    with patch("foros.pjn.views.autenticar_en_pjn") as m_pjn_auth:
        resp = client.post(
            reverse("pjn:login"),
            {"cuit": "20-99999999-9", "password": "secret"},
        )
        assert resp.status_code == HTTPStatus.FORBIDDEN
        m_pjn_auth.assert_not_called()

    # Descarga de PDF de actuación PJN bloqueada por CUIT sin plan
    session = client.session
    session["pjn_cuit"] = "20999999999"
    session.save()
    resp_pdf = client.get(reverse("pjn:descargar_pdf_actuacion", args=[act.pk]))
    assert resp_pdf.status_code == HTTPStatus.FORBIDDEN


def test_tareas_manuales_siped_y_pjn_se_omiten_si_estan_desactivadas() -> None:
    from foros.pjn.tasks import descargar_pdfs_expediente_pjn_task  # noqa: PLC0415
    from foros.pjn.tasks import sincronizar_actuaciones_pjn_task  # noqa: PLC0415
    from foros.pjn.tasks import sincronizar_expedientes_pjn_task  # noqa: PLC0415
    from foros.siped.tasks import sincronizacion_publica_task  # noqa: PLC0415
    from foros.siped.tasks import sincronizar_expedientes_task  # noqa: PLC0415

    estudio, _, abogado = _crear_estudio_y_roles("estudio-tasks")
    sis_siped, _ = SistemaExterno.objects.get_or_create(
        codigo="siped",
        defaults={"nombre": "SIPED", "activo": True},
    )
    sis_pjn, _ = SistemaExterno.objects.get_or_create(
        codigo="pjn",
        defaults={"nombre": "PJN", "activo": True},
    )
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sis_siped,
        identificador="user_task_siped",
    )
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sis_pjn,
        identificador="20888888888",
    )

    establecer_plan_estudio(estudio, Funcion.SIPED.value, habilitada=False)
    establecer_plan_estudio(estudio, Funcion.PJN.value, habilitada=False)

    with patch("foros.siped.tasks.ejecutar_sincronizacion_expedientes") as m_s1:
        res = sincronizar_expedientes_task({}, "user_task_siped")
        assert "desactivado" in res.lower()
        m_s1.assert_not_called()

    with patch("foros.siped.tasks.ejecutar_sincronizacion_publica") as m_s2:
        res = sincronizacion_publica_task({}, "user_task_siped")
        assert res["omitido"] is True
        m_s2.assert_not_called()

    with patch("foros.pjn.tasks.sincronizar_expedientes_pjn") as m_p1:
        assert sincronizar_expedientes_pjn_task("20-88888888-8")["omitido"] == 1
        m_p1.assert_not_called()

    with patch("foros.pjn.tasks.sincronizar_todas_las_actuaciones") as m_p2:
        assert sincronizar_actuaciones_pjn_task("20888888888")["omitido"] == 1
        m_p2.assert_not_called()

    with patch("foros.pjn.tasks.descargar_pdfs_de_expediente") as m_p3:
        assert descargar_pdfs_expediente_pjn_task("20888888888", 1)["omitido"] == 1
        m_p3.assert_not_called()


def test_creacion_y_espejo_respetan_estado_siped_y_pjn() -> None:
    from foros.core.espejo import espejar_expedientes_de_cuenta  # noqa: PLC0415

    # Aunque PJN no existiera en SistemaExterno, establecer_funcion_global lo crea.
    SistemaExterno.objects.filter(codigo="pjn").delete()
    establecer_funcion_global(Funcion.PJN.value, activa=False)
    sistema_pjn = SistemaExterno.objects.get(codigo="pjn")
    assert sistema_pjn.activo is False

    estudio, _, abogado = _crear_estudio_y_roles("estudio-espejo")
    cuenta = CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sistema_pjn,
        identificador="20777777777",
    )
    assert espejar_expedientes_de_cuenta(cuenta) == 0

    # Si se reactiva globalmente pero se apaga por estudio, tampoco re-espeja.
    establecer_funcion_global(Funcion.PJN.value, activa=True)
    establecer_plan_estudio(estudio, Funcion.PJN.value, habilitada=False)
    cuenta.refresh_from_db()
    with patch("foros.core.espejo.obtener_proveedor") as m_prov:
        assert espejar_expedientes_de_cuenta(cuenta) == 0
        m_prov.assert_not_called()


def test_causa_siped_oculta_tab_movimientos_y_sistemas_lista_env(client) -> None:
    estudio, admin, _ = _crear_estudio_y_roles("estudio-tab-sis")
    superu = _crear_superusuario(estudio)
    sis_siped, _ = SistemaExterno.objects.get_or_create(
        codigo="siped",
        defaults={"nombre": "SIPED", "activo": True},
    )
    SistemaExterno.objects.get_or_create(
        codigo="pjn",
        defaults={"nombre": "PJN", "activo": True},
    )
    causa = Causa.objects.create(
        estudio=estudio,
        numero="SIP-1",
        caratula="Causa SIPED",
        sistema=sis_siped,
        referencia_externa="999",
    )

    # Apagamos solo SIPED (PJN sigue activo): la causa SIPED oculta Movimientos.
    establecer_funcion_estudio(estudio, Funcion.SIPED.value, activa=False)
    client.force_login(admin)
    html_causa = client.get(
        reverse("core:causa_detalle", args=[causa.pk]),
    ).content.decode()
    assert 'id="tab-btn-movimientos"' not in html_causa

    # Sistemas externos aparece como primera categoría en /sistema/funciones/.
    client.force_login(superu)
    html_fun = client.get(reverse("sistema:funciones_lista")).content.decode()
    assert html_fun.index("Sistemas externos") < html_fun.index("Núcleo del estudio")

    # /sistema/sistemas-externos/ refleja bloqueo por .env.
    with override_settings(FOROS_FUNCIONES_DESHABILITADAS=["siped", "pjn"]):
        html_sis = client.get(reverse("sistema:sistemas_lista")).content.decode()
        assert "Desactivado por entorno (.env)" in html_sis
        assert "Bloqueado por .env" in html_sis
