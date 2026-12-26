from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus

import pytest
from django.urls import reverse
from django.utils import timezone

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.users.models import Estudio
from foros.users.models import TipoUsuario
from foros.users.models import User
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _superuser():
    est = Estudio.obtener_por_defecto()
    return UserFactory(
        estudio=est,
        rol=est.roles.get(nombre=ROL_ADMINISTRADOR),
        is_superuser=True,
        is_staff=True,
    )


def test_acceso_restringido_solo_superusuario(client) -> None:
    est = EstudioFactory(slug="sis-acc")
    admin_estudio = UserFactory(
        estudio=est,
        rol=est.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    staff_no_super = UserFactory(
        estudio=est,
        rol=est.roles.get(nombre=ROL_ADMINISTRADOR),
        is_staff=True,
        is_superuser=False,
    )
    abogado = UserFactory(estudio=est, rol=est.roles.get(nombre=ROL_ABOGADO))
    contacto = Contacto.objects.create(
        estudio=est,
        tipo=TipoContacto.CLIENTE,
        nombre="Cli Sistema",
    )
    cliente = UserFactory(
        estudio=est,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto,
        rol=est.roles.get(nombre=ROL_CLIENTE),
    )
    superu = _superuser()

    rutas = (
        reverse("sistema:resumen"),
        reverse("sistema:estudios_lista"),
        reverse("sistema:usuarios_lista"),
        reverse("sistema:causas_lista"),
        reverse("sistema:sistemas_lista"),
        reverse("sistema:roles_contacto_lista"),
    )

    # Anónimo -> redirect a login
    for ruta in rutas:
        resp = client.get(ruta)
        assert resp.status_code == HTTPStatus.FOUND
        assert reverse("account_login") in resp.url

    # Autenticados no superusuarios -> 403
    for usuario in (admin_estudio, staff_no_super, abogado, cliente):
        client.force_login(usuario)
        for ruta in rutas:
            assert client.get(ruta).status_code == HTTPStatus.FORBIDDEN
        assert (
            client.post(
                reverse("sistema:causas_reasignar"),
                {"estudio_destino": est.pk, "causas": []},
            ).status_code
            == HTTPStatus.FORBIDDEN
        )

    # Navbar no muestra /sistema/ a admin de estudio ni abogado
    client.force_login(admin_estudio)
    dash = client.get(reverse("dashboard"))
    assert f'href="{reverse("sistema:resumen")}"'.encode() not in dash.content

    # Superusuario -> 200 OK y enlace visible en navbar
    client.force_login(superu)
    for ruta in rutas:
        assert client.get(ruta).status_code == HTTPStatus.OK
    dash_su = client.get(reverse("dashboard"))
    assert f'href="{reverse("sistema:resumen")}"'.encode() in dash_su.content


def test_resumen_y_gestion_de_estudios(client) -> None:
    superu = _superuser()
    client.force_login(superu)

    # Crear estudio con slug automático y primer administrador
    resp_crear = client.post(
        reverse("sistema:estudio_crear"),
        {
            "nombre": "Estudio Norte",
            "slug": "",
            "activo": "on",
            "admin_username": "admin_norte",
            "admin_name": "Carlos Norte",
            "admin_email": "carlos@norte.test",
            "admin_password": "ClaveSegura#2026!",
        },
    )
    assert resp_crear.status_code == HTTPStatus.FOUND
    norte = Estudio.objects.get(slug="estudio-norte")
    admin_norte = User.objects.get(username="admin_norte")
    assert admin_norte.estudio == norte
    assert admin_norte.rol.nombre == ROL_ADMINISTRADOR
    assert admin_norte.es_administrador_estudio() is True

    # Detalle y edición
    assert (
        client.get(reverse("sistema:estudio_detalle", args=[norte.pk])).status_code
        == HTTPStatus.OK
    )
    resp_edit = client.post(
        reverse("sistema:estudio_editar", args=[norte.pk]),
        {"nombre": "Estudio Norte SA", "slug": "estudio-norte", "activo": "on"},
    )
    assert resp_edit.status_code == HTTPStatus.FOUND
    norte.refresh_from_db()
    assert norte.nombre == "Estudio Norte SA"

    # Desactivar y reactivar estudio
    client.post(reverse("sistema:estudio_cambiar_estado", args=[norte.pk]))
    norte.refresh_from_db()
    assert norte.activo is False

    # No se puede desactivar el único estudio activo
    principal = superu.estudio
    client.post(reverse("sistema:estudio_cambiar_estado", args=[principal.pk]))
    principal.refresh_from_db()
    assert principal.activo is True

    client.post(reverse("sistema:estudio_cambiar_estado", args=[norte.pk]))
    norte.refresh_from_db()
    assert norte.activo is True


def test_gestion_usuarios_globales_purga_y_ultimo_superusuario(client) -> None:
    superu = _superuser()
    est_b = EstudioFactory(slug="sis-usr-b", nombre="Estudio Beta")
    contacto_b = Contacto.objects.create(
        estudio=est_b,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Beta",
    )
    client.force_login(superu)

    # Crear miembro en otro estudio
    resp_m = client.post(
        reverse("sistema:usuario_crear"),
        {
            "estudio": est_b.pk,
            "tipo": TipoUsuario.MIEMBRO,
            "username": "beta_abogado",
            "name": "Laura Beta",
            "email": "laura@beta.test",
            "rol": est_b.roles.get(nombre=ROL_ABOGADO).pk,
            "password": "ClaveSegura#2026!",
        },
    )
    assert resp_m.status_code == HTTPStatus.FOUND
    assert User.objects.filter(username="beta_abogado", estudio=est_b).exists()

    # Crear cliente temporal expirable en otro estudio
    resp_c = client.post(
        reverse("sistema:usuario_crear"),
        {
            "estudio": est_b.pk,
            "tipo": TipoUsuario.CLIENTE,
            "username": "beta_cliente",
            "contacto": contacto_b.pk,
            "duracion_horas": 12,
            "password": "ClaveSegura#2026!",
        },
    )
    assert resp_c.status_code == HTTPStatus.FOUND
    cli_b = User.objects.get(username="beta_cliente")
    assert cli_b.es_cliente is True

    # Filtros del listado global
    resp_filtro = client.get(
        reverse("sistema:usuarios_lista"),
        {"estudio": est_b.pk, "tipo": TipoUsuario.MIEMBRO, "q": "laura"},
    )
    assert resp_filtro.status_code == HTTPStatus.OK
    usernames = [u.username for u in resp_filtro.context["pagina"]]
    assert usernames == ["beta_abogado"]

    # Expirar cliente y purgar desde /sistema/
    cli_b.expira_en = timezone.now() - timedelta(minutes=5)
    cli_b.save(update_fields=["expira_en"])
    resp_resumen = client.get(reverse("sistema:resumen"))
    assert resp_resumen.context["clientes_expirados"] == 1
    resp_purga = client.post(
        reverse("sistema:purgar_clientes"),
        {"next": reverse("sistema:resumen")},
    )
    assert resp_purga.status_code == HTTPStatus.FOUND
    assert not User.objects.filter(pk=cli_b.pk).exists()

    # No puede auto-desactivarse ni quitarse is_superuser siendo único superusuario
    client.post(reverse("sistema:usuario_cambiar_estado", args=[superu.pk]))
    superu.refresh_from_db()
    assert superu.is_active is True

    client.post(
        reverse("sistema:usuario_editar", args=[superu.pk]),
        {
            "estudio": superu.estudio_id,
            "tipo": TipoUsuario.MIEMBRO,
            "name": superu.name,
            "email": superu.email,
            "rol": superu.rol_id,
            "is_active": "on",
            # sin is_superuser
        },
    )
    superu.refresh_from_db()
    assert superu.is_superuser is True

    # Con un segundo superusuario activo sí se permite quitar is_superuser al primero
    superu2 = UserFactory(
        estudio=est_b,
        rol=est_b.roles.get(nombre=ROL_ADMINISTRADOR),
        is_superuser=True,
        is_staff=True,
    )
    client.force_login(superu2)
    client.post(
        reverse("sistema:usuario_editar", args=[superu.pk]),
        {
            "estudio": superu.estudio_id,
            "tipo": TipoUsuario.MIEMBRO,
            "name": superu.name,
            "email": superu.email,
            "rol": superu.rol_id,
            "is_active": "on",
        },
    )
    superu.refresh_from_db()
    assert superu.is_superuser is False


def test_catalogos_globales_sistemas_y_roles_contacto(client) -> None:
    superu = _superuser()
    client.force_login(superu)

    # SistemaExterno CRUD + toggle activo
    resp_sis = client.post(
        reverse("sistema:sistema_crear"),
        {"codigo": "pjn", "nombre": "PJN Federal", "activo": "on"},
    )
    assert resp_sis.status_code == HTTPStatus.FOUND
    sis = SistemaExterno.objects.get(codigo="pjn")

    client.post(
        reverse("sistema:sistema_editar", args=[sis.pk]),
        {"codigo": "pjn", "nombre": "PJN Nación", "activo": "on"},
    )
    sis.refresh_from_db()
    assert sis.nombre == "PJN Nación"

    client.post(reverse("sistema:sistema_cambiar_estado", args=[sis.pk]))
    sis.refresh_from_db()
    assert sis.activo is False

    # RolContacto CRUD + protección si está en uso
    resp_rol = client.post(
        reverse("sistema:rol_contacto_crear"),
        {"nombre": "Perito de parte", "tipo_contacto": TipoContacto.PERITO},
    )
    assert resp_rol.status_code == HTTPStatus.FOUND
    rol = RolContacto.objects.get(nombre="Perito de parte")

    client.post(
        reverse("sistema:rol_contacto_editar", args=[rol.pk]),
        {"nombre": "Perito oficial", "tipo_contacto": TipoContacto.PERITO},
    )
    rol.refresh_from_db()
    assert rol.nombre == "Perito oficial"

    # En uso -> no se elimina
    causa = Causa.objects.create(estudio=superu.estudio, numero="S-1/2026")
    contacto = Contacto.objects.create(
        estudio=superu.estudio,
        tipo=TipoContacto.PERITO,
        nombre="Dr. Perito",
    )
    vinculo = CausaContacto.objects.create(causa=causa, contacto=contacto, rol=rol)
    client.post(reverse("sistema:rol_contacto_eliminar", args=[rol.pk]))
    assert RolContacto.objects.filter(pk=rol.pk).exists()

    # Sin uso -> se elimina
    vinculo.delete()
    client.post(reverse("sistema:rol_contacto_eliminar", args=[rol.pk]))
    assert not RolContacto.objects.filter(pk=rol.pk).exists()


def test_causas_lista_filtros_y_reasignacion_masiva(client) -> None:
    superu = _superuser()
    client.force_login(superu)

    est_a = EstudioFactory(slug="causas-est-a")
    est_b = EstudioFactory(slug="causas-est-b")
    sis = SistemaExterno.objects.create(codigo="pjn-ui", nombre="PJN UI")

    c_ext = Causa.objects.create(
        estudio=est_a,
        sistema=sis,
        referencia_externa="9901",
        numero="FCR 9901/2026",
        caratula="ALFA c/ BETA",
    )
    c_dup_a = Causa.objects.create(
        estudio=est_a,
        sistema=sis,
        referencia_externa="9902",
        numero="FCR 9902/2026",
        caratula="DUP EN A",
    )
    Causa.objects.create(
        estudio=est_b,
        sistema=sis,
        referencia_externa="9902",
        numero="FCR 9902/2026",
        caratula="DUP EN B",
    )
    c_manual = Causa.objects.create(
        estudio=est_a,
        numero="MAN-1/2026",
        caratula="CAUSA MANUAL",
    )

    # Filtro por estudio
    html_a = client.get(
        reverse("sistema:causas_lista"),
        {"estudio": est_a.pk},
    ).content.decode()
    assert "FCR 9901/2026" in html_a
    assert "MAN-1/2026" in html_a
    assert "DUP EN B" not in html_a

    # Filtro por sistema manual
    html_man = client.get(
        reverse("sistema:causas_lista"),
        {"sistema": "manual"},
    ).content.decode()
    assert "MAN-1/2026" in html_man
    assert "FCR 9901/2026" not in html_man

    # Filtro por sistema externo y búsqueda q
    html_q = client.get(
        reverse("sistema:causas_lista"),
        {"sistema": sis.pk, "q": "ALFA"},
    ).content.decode()
    assert "FCR 9901/2026" in html_q
    assert "DUP EN A" not in html_q

    # Reasignación masiva con un duplicado omitido y filtros preservados
    resp = client.post(
        reverse("sistema:causas_reasignar"),
        {
            "estudio_destino": est_b.pk,
            "causas": [c_ext.pk, c_dup_a.pk, c_manual.pk],
            "estudio": str(est_a.pk),
            "q": "FCR",
        },
        follow=True,
    )
    assert resp.status_code == HTTPStatus.OK
    assert f"estudio={est_a.pk}" in resp.redirect_chain[0][0]
    assert "q=FCR" in resp.redirect_chain[0][0]

    c_ext.refresh_from_db()
    c_dup_a.refresh_from_db()
    c_manual.refresh_from_db()
    assert c_ext.estudio == est_b
    assert c_manual.estudio == est_b
    assert c_dup_a.estudio == est_a

    html_resp = resp.content.decode()
    assert "Se asignaron 2 causa(s)" in html_resp
    assert "Se omitieron 1 causa(s)" in html_resp
