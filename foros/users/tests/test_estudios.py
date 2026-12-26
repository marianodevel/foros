from __future__ import annotations

from http import HTTPStatus

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.core.exceptions import ValidationError
from django.urls import reverse

from foros.users.adapters import AccountAdapter
from foros.users.models import Estudio
from foros.users.models import RolEstudio
from foros.users.models import TipoUsuario
from foros.users.models import User
from foros.users.permisos_catalogo import PERMISOS_VALIDOS
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.permisos_catalogo import ROL_ASISTENTE
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.permisos_catalogo import ROL_LECTURA
from foros.users.permisos_catalogo import PermisoEstudio
from foros.users.services import cambiar_estado_usuario
from foros.users.services import eliminar_rol_estudio
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_estudio_crea_roles_predefinidos() -> None:
    estudio = EstudioFactory(slug="estudio-alpha", nombre="Estudio Alpha")
    nombres = set(estudio.roles.values_list("nombre", flat=True))
    assert nombres == {
        ROL_ADMINISTRADOR,
        ROL_ABOGADO,
        ROL_ASISTENTE,
        ROL_LECTURA,
        ROL_CLIENTE,
    }
    rol_admin = estudio.roles.get(nombre=ROL_ADMINISTRADOR)
    rol_abogado = estudio.roles.get(nombre=ROL_ABOGADO)
    rol_asistente = estudio.roles.get(nombre=ROL_ASISTENTE)
    rol_cliente = estudio.roles.get(nombre=ROL_CLIENTE)

    assert rol_admin.es_administrador is True
    assert estudio.roles.filter(es_predefinido=True).count() == 5  # noqa: PLR2004
    assert PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value in rol_admin.permisos
    assert PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value in rol_abogado.permisos
    assert PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value not in rol_asistente.permisos
    assert rol_cliente.permisos == [PermisoEstudio.CAUSAS_VER.value]


def test_usuario_sin_estudio_ni_rol_explicito_recibe_defaults() -> None:
    usuario = User.objects.create_user(username="nuevo_abogado", password="x")  # noqa: S106
    assert usuario.estudio.slug == Estudio.SLUG_POR_DEFECTO
    assert usuario.rol.nombre == ROL_ABOGADO


def test_permisos_efectivos_calcula_extra_denegados_superuser_e_inactivo() -> None:
    estudio = EstudioFactory(slug="estudio-perm")
    rol_lectura = estudio.roles.get(nombre=ROL_LECTURA)

    usuario = UserFactory(
        estudio=estudio,
        rol=rol_lectura,
        permisos_extra=[PermisoEstudio.CAUSAS_CREAR.value],
        permisos_denegados=[PermisoEstudio.CONTACTOS_VER.value],
    )
    efectivos = usuario.permisos_efectivos()
    assert PermisoEstudio.CAUSAS_VER.value in efectivos
    assert PermisoEstudio.CAUSAS_CREAR.value in efectivos
    assert PermisoEstudio.CONTACTOS_VER.value not in efectivos

    usuario.is_active = False
    assert usuario.permisos_efectivos() == frozenset()

    admin_sup = UserFactory(estudio=estudio, rol=rol_lectura, is_superuser=True)
    assert admin_sup.permisos_efectivos() == PERMISOS_VALIDOS


def test_rol_de_otro_estudio_es_rechazado() -> None:
    est_a = EstudioFactory(slug="est-a")
    est_b = EstudioFactory(slug="est-b")
    rol_b = est_b.roles.get(nombre=ROL_ABOGADO)

    with pytest.raises(ValidationError):
        UserFactory(estudio=est_a, rol=rol_b)


def test_invariante_ultimo_administrador_activo() -> None:
    estudio = EstudioFactory(slug="est-unico-admin")
    rol_admin = estudio.roles.get(nombre=ROL_ADMINISTRADOR)
    rol_abogado = estudio.roles.get(nombre=ROL_ABOGADO)
    unico_admin = UserFactory(estudio=estudio, rol=rol_admin)

    # No puede quitarse el rol de admin
    unico_admin.rol = rol_abogado
    with pytest.raises(ValidationError):
        unico_admin.save()
    unico_admin.refresh_from_db()

    # No puede denegarse administrar_usuarios
    unico_admin.permisos_denegados = [PermisoEstudio.ADMINISTRAR_USUARIOS.value]
    with pytest.raises(ValidationError):
        unico_admin.save()
    unico_admin.refresh_from_db()

    # No puede desactivarse ni borrarse
    unico_admin.is_active = False
    with pytest.raises(ValidationError):
        unico_admin.save()
    unico_admin.refresh_from_db()

    with pytest.raises(ValidationError):
        unico_admin.delete()

    # No puede quitarse es_administrador ni permisos de admin al rol único
    rol_admin.es_administrador = False
    rol_admin.permisos = [PermisoEstudio.CAUSAS_VER.value]
    with pytest.raises(ValidationError):
        rol_admin.save()
    rol_admin.refresh_from_db()

    # Con un segundo admin activo, el primero sí puede cambiar de rol o desactivarse
    segundo_admin = UserFactory(estudio=estudio, rol=rol_admin)
    cambiar_estado_usuario(actor=segundo_admin, objetivo=unico_admin, activo=False)
    unico_admin.refresh_from_db()
    assert not unico_admin.is_active


def test_registro_publico_deshabilitado_por_defecto(rf) -> None:
    request = rf.get("/accounts/signup/")
    assert AccountAdapter().is_open_for_signup(request) is False


def test_panel_estudio_flujo_usuarios_con_clave_e_invitacion(client) -> None:
    estudio = EstudioFactory(slug="est-panel")
    rol_admin = estudio.roles.get(nombre=ROL_ADMINISTRADOR)
    rol_asistente = estudio.roles.get(nombre=ROL_ASISTENTE)
    admin = UserFactory(estudio=estudio, rol=rol_admin)
    client.force_login(admin)

    # Listado y acceso a nuevo
    assert client.get(reverse("estudio:inicio")).status_code == HTTPStatus.FOUND
    assert client.get(reverse("estudio:usuarios_lista")).status_code == HTTPStatus.OK

    # Crear con contraseña inicial
    resp_clave = client.post(
        reverse("estudio:usuario_crear"),
        {
            "tipo": TipoUsuario.MIEMBRO,
            "username": "asistente_clave",
            "name": "Ana Clave",
            "email": "ana@estudio.test",
            "rol": rol_asistente.pk,
            "password": "ClaveSegura#2026!",
        },
    )
    assert resp_clave.status_code == HTTPStatus.FOUND
    creado_clave = User.objects.get(username="asistente_clave")
    assert creado_clave.estudio == estudio
    assert creado_clave.check_password("ClaveSegura#2026!")
    assert EmailAddress.objects.filter(
        user=creado_clave,
        email="ana@estudio.test",
        verified=True,
    ).exists()

    # Crear sin contraseña -> envía correo de configuración/reset
    mail.outbox.clear()
    resp_inv = client.post(
        reverse("estudio:usuario_crear"),
        {
            "tipo": TipoUsuario.MIEMBRO,
            "username": "asistente_mail",
            "name": "Luis Mail",
            "email": "luis@estudio.test",
            "rol": rol_asistente.pk,
            "password": "",
            "permisos_extra": [PermisoEstudio.CAUSAS_ELIMINAR.value],
        },
    )
    assert resp_inv.status_code == HTTPStatus.FOUND
    creado_mail = User.objects.get(username="asistente_mail")
    assert not creado_mail.has_usable_password()
    assert PermisoEstudio.CAUSAS_ELIMINAR.value in creado_mail.permisos_efectivos()
    assert EmailAddress.objects.filter(
        user=creado_mail,
        email="luis@estudio.test",
        verified=True,
    ).exists()
    assert len(mail.outbox) == 1

    # No puede auto-desactivarse
    client.post(reverse("estudio:usuario_cambiar_estado", args=[admin.pk]))
    admin.refresh_from_db()
    assert admin.is_active is True

    # Baja lógica y reactivación de otro usuario
    client.post(reverse("estudio:usuario_cambiar_estado", args=[creado_clave.pk]))
    creado_clave.refresh_from_db()
    assert creado_clave.is_active is False

    client.post(reverse("estudio:usuario_cambiar_estado", args=[creado_clave.pk]))
    creado_clave.refresh_from_db()
    assert creado_clave.is_active is True


def test_panel_estudio_roles_y_aislamiento_entre_estudios(client) -> None:
    est_a = EstudioFactory(slug="est-roles-a")
    est_b = EstudioFactory(slug="est-roles-b")
    admin_a = UserFactory(
        estudio=est_a,
        rol=est_a.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    usuario_b = UserFactory(
        estudio=est_b,
        rol=est_b.roles.get(nombre=ROL_ABOGADO),
    )
    rol_b = RolEstudio.objects.create(
        estudio=est_b,
        nombre="Externo B",
        permisos=[PermisoEstudio.CAUSAS_VER.value],
    )
    client.force_login(admin_a)

    # Crear rol personalizado en estudio A
    resp_crear = client.post(
        reverse("estudio:rol_crear"),
        {
            "nombre": "Procurador",
            "descripcion": "Seguimiento de causas",
            "permisos": [
                PermisoEstudio.CAUSAS_VER.value,
                PermisoEstudio.TABLERO_VER.value,
            ],
        },
    )
    assert resp_crear.status_code == HTTPStatus.FOUND
    procurador = est_a.roles.get(nombre="Procurador")

    # No se puede eliminar rol predefinido
    with pytest.raises(ValidationError):
        eliminar_rol_estudio(est_a.roles.get(nombre=ROL_LECTURA))

    # Se puede eliminar rol personalizado sin usuarios
    resp_del = client.post(reverse("estudio:rol_eliminar", args=[procurador.pk]))
    assert resp_del.status_code == HTTPStatus.FOUND
    assert not est_a.roles.filter(pk=procurador.pk).exists()

    # Aislamiento: admin A no puede editar/desactivar usuarios ni roles de estudio B
    assert (
        client.get(reverse("estudio:usuario_editar", args=[usuario_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.post(
            reverse("estudio:usuario_cambiar_estado", args=[usuario_b.pk]),
        ).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.get(reverse("estudio:rol_editar", args=[rol_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.post(reverse("estudio:rol_eliminar", args=[rol_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )


def test_usuario_sin_permiso_no_accede_a_panel_estudio(client) -> None:
    estudio = EstudioFactory(slug="est-sin-perm")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    client.force_login(abogado)

    assert client.get(reverse("estudio:inicio")).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.get(reverse("estudio:usuarios_lista")).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.get(reverse("estudio:roles_lista")).status_code == HTTPStatus.FORBIDDEN
    )
    assert (
        client.get(reverse("estudio:roles_contacto_lista")).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.get(reverse("estudio:rol_contacto_crear")).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_roles_contacto_base_y_alta_por_admin_estudio(client) -> None:
    from rest_framework.test import APIClient  # noqa: PLC0415

    from foros.contactos.constants import TipoContacto  # noqa: PLC0415
    from foros.core.models import RolContacto  # noqa: PLC0415

    nombres = set(RolContacto.objects.values_list("nombre", flat=True))
    assert set(TipoContacto.labels).issubset(nombres)
    for sucio in (
        "ACTOR/A",
        "DEMANDADA/O",
        "Fiscalia",
        "Otros",
        "Defensoría ante Camara",
        "Apoderado - Demandada",
    ):
        assert sucio not in nombres

    estudio = EstudioFactory(slug="est-rc")
    admin = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ADMINISTRADOR),
    )
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )

    client.force_login(admin)
    assert (
        client.get(reverse("estudio:roles_contacto_lista")).status_code
        == HTTPStatus.OK
    )
    resp = client.post(
        reverse("estudio:rol_contacto_crear"),
        {"nombre": "Patrocinante", "tipo_contacto": TipoContacto.ABOGADO},
    )
    assert resp.status_code == HTTPStatus.FOUND
    assert RolContacto.objects.filter(
        nombre="Patrocinante",
        tipo_contacto=TipoContacto.ABOGADO,
    ).exists()

    api = APIClient()
    api.force_authenticate(abogado)
    assert api.get(reverse("api:rol-contacto-list")).status_code == HTTPStatus.OK
    assert (
        api.post(
            reverse("api:rol-contacto-list"),
            {"nombre": "No permitido"},
            format="json",
        ).status_code
        == HTTPStatus.FORBIDDEN
    )

    api.force_authenticate(admin)
    assert (
        api.post(
            reverse("api:rol-contacto-list"),
            {"nombre": "Apoderado"},
            format="json",
        ).status_code
        == HTTPStatus.CREATED
    )
