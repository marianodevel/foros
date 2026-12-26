"""Pruebas de integración de PJN con ``core`` (espejo, vistas, API y permisos)."""

from __future__ import annotations

import time
from datetime import UTC
from datetime import datetime
from http import HTTPStatus
from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.espejo import obtener_sistema
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.pjn import services
from foros.pjn.constants import CODIGO_PJN
from foros.pjn.constants import NOMBRE_PJN
from foros.pjn.models import ActuacionPJN
from foros.pjn.models import ExpedientePJN
from foros.pjn.models import NovedadPJN
from foros.pjn.models import SesionPJN
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

CUIT = "20123456789"


def _crear_sesion_pjn() -> SesionPJN:
    return services.guardar_sesion_pjn(
        CUIT,
        {
            "access_token": "tok-1",
            "refresh_token": "ref-1",
            "expires_at": time.time() + 300,
            "cuit": CUIT,
            "nombre_usuario": "ABOGADO PRUEBA",
            "cookies": {},
        },
    )


def test_pjn_login_independiente_de_django(client) -> None:
    resp_redir = client.get(reverse("pjn:indice"))
    assert resp_redir.status_code == HTTPStatus.FOUND
    assert resp_redir.url == reverse("pjn:login")

    with patch("foros.pjn.views.autenticar_en_pjn") as mock_auth:
        mock_auth.return_value = {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
            "cuit": CUIT,
            "nombre_usuario": "ABOGADO PRUEBA",
            "cookies": {},
        }
        resp_login = client.post(
            reverse("pjn:login"),
            {"cuit": "20-12345678-9", "password": "clave"},
        )

    assert resp_login.status_code == HTTPStatus.FOUND
    assert resp_login.url == reverse("pjn:indice")
    assert client.session["pjn_cuit"] == CUIT
    assert SesionPJN.objects.filter(cuit=CUIT, estado=SesionPJN.Estado.ACTIVA).exists()

    # Accede al índice sin haber iniciado sesión en Django
    resp_idx = client.get(reverse("pjn:indice"))
    assert resp_idx.status_code == HTTPStatus.OK
    assert "ABOGADO PRUEBA" in resp_idx.content.decode()


def test_espejo_pjn_detalle_causa_api_y_bloqueo_cliente(client) -> None:
    estudio = EstudioFactory(slug="est-pjn-int")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    contacto_cli = Contacto.objects.create(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente PJN",
    )
    cliente_user = UserFactory(
        estudio=estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_cli,
        rol=estudio.roles.get(nombre=ROL_CLIENTE),
    )
    rol_cli, _ = RolContacto.objects.get_or_create(
        nombre="Cliente",
        defaults={"tipo_contacto": TipoContacto.CLIENTE},
    )
    sistema_pjn = obtener_sistema(CODIGO_PJN, nombre=NOMBRE_PJN)
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sistema_pjn,
        identificador=CUIT,
    )

    exp = ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=900001,
        clave="FCR 1234/2026",
        caratula="PEREZ c/ DEMANDADO",
        situacion="EN LETRA",
        fecha_ult_actuacion=datetime(2026, 8, 18, 15, 15, tzinfo=UTC),
        oficina_descripcion="JUZGADO FEDERAL NRO 1 - SECRETARIA CIVIL",
    )
    act = ActuacionPJN.objects.create(
        expediente=exp,
        pjn_id=800001,
        fecha_actuacion=datetime(2026, 8, 18, 15, 15, tzinfo=UTC),
        tipo="FIRMA DESPACHO",
        detalle="ADMITE ACCION DE AMPARO",
        oficina="JUZGADO FEDERAL NRO 1 - SECRETARIA CIVIL",
        foja_inicial=62,
        cantidad_fojas=5,
        tiene_documento=True,
    )

    causa = Causa.objects.get(
        sistema=sistema_pjn,
        referencia_externa="900001",
    )
    assert causa.estudio == estudio
    assert causa.numero == "FCR 1234/2026"
    assert causa.juzgado is not None
    assert causa.juzgado.nombre == "JUZGADO FEDERAL NRO 1"
    assert causa.secretaria is not None
    assert causa.secretaria.nombre == "SECRETARIA CIVIL"
    assert causa.usuarios.filter(usuario=abogado).exists()

    # Abogado ve movimientos de PJN y link al PDF en causa_detalle
    client.force_login(abogado)
    resp_abog = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_abog.status_code == HTTPStatus.OK
    html_abog = resp_abog.content.decode()
    assert "Movimientos de PJN" in html_abog
    assert "ADMITE ACCION DE AMPARO" in html_abog
    assert reverse("pjn:descargar_pdf_actuacion", args=[act.pk]) in html_abog

    # API REST devuelve actuaciones del PJN
    api = APIClient()
    api.force_authenticate(abogado)
    resp_api = api.get(reverse("api:causa-movimientos", args=[causa.pk]))
    assert resp_api.status_code == HTTPStatus.OK
    assert len(resp_api.data["results"]) == 1
    assert resp_api.data["results"][0]["descripcion"] == "ADMITE ACCION DE AMPARO"

    # Cliente autorizado ve la actuación pero NO el PDF ni el link externo
    CausaContacto.objects.create(
        causa=causa,
        contacto=contacto_cli,
        rol=rol_cli,
        autorizado_portal=True,
        autorizado_por=abogado,
    )
    client.force_login(cliente_user)
    resp_cli = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_cli.status_code == HTTPStatus.OK
    html_cli = resp_cli.content.decode()
    assert "ADMITE ACCION DE AMPARO" in html_cli
    assert reverse("pjn:descargar_pdf_actuacion", args=[act.pk]) not in html_cli
    assert "scw-beta.pjn.gov.ar" not in html_cli

    # Cliente bloqueado en /pjn/ y en descarga de PDF
    assert client.get(reverse("pjn:login")).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.get(reverse("pjn:descargar_pdf_actuacion", args=[act.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_dashboard_muestra_estado_pjn_y_novedades(client, user) -> None:
    _crear_sesion_pjn()
    exp = ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=999,
        clave="FCR 999/2026",
        caratula="TEST",
    )
    NovedadPJN.objects.create(
        cuit_usuario=CUIT,
        expediente=exp,
        tipo=NovedadPJN.Tipo.EXPEDIENTE_NUEVO,
        vista=False,
    )
    sesion = client.session
    sesion["pjn_cuit"] = CUIT
    sesion.save()
    client.force_login(user)

    html = client.get(reverse("dashboard")).content.decode()
    assert "PJN activo" in html
    assert "SIPED" in html
    assert ">1</span>" in html


def test_descarga_pdf_por_sesion_pjn_y_por_causa_abogado(
    client,
    settings,
    tmp_path,
) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    _crear_sesion_pjn()
    exp = ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=555,
        clave="FCR 555/2026",
        caratula="PDF TEST",
    )
    act = ActuacionPJN.objects.create(
        expediente=exp,
        pjn_id=777,
        tipo="FIRMA DESPACHO",
        detalle="CON PDF",
        tiene_documento=True,
    )

    with patch("foros.pjn.services.crear_cliente_desde_sesion") as mock_cli:
        mock_cli.return_value.descargar_pdf_actuacion.return_value = (
            b"%PDF-1.4 hola",
            "doc.pdf",
            3,
        )
        # Sin sesión PJN ni usuario Django -> 403
        assert (
            client.get(
                reverse("pjn:descargar_pdf_actuacion", args=[act.pk]),
            ).status_code
            == HTTPStatus.FORBIDDEN
        )
        # Con sesión PJN -> 200 PDF
        sesion = client.session
        sesion["pjn_cuit"] = CUIT
        sesion.save()
        resp = client.get(reverse("pjn:descargar_pdf_actuacion", args=[act.pk]))
        assert resp.status_code == HTTPStatus.OK
        assert resp["Content-Type"] == "application/pdf"
        assert b"".join(resp.streaming_content) == b"%PDF-1.4 hola"


def test_pjn_login_autovincula_cuenta_para_usuario_django_no_cliente(client) -> None:
    estudio = EstudioFactory(slug="est-pjn-autolink")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    sistema_pjn = obtener_sistema(CODIGO_PJN, nombre=NOMBRE_PJN)
    ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=905001,
        clave="FCR 5001/2026",
        caratula="HUERFANA EN PRINCIPAL",
    )
    causa = Causa.objects.get(sistema=sistema_pjn, referencia_externa="905001")
    assert causa.estudio != estudio
    assert not CuentaExterna.objects.filter(
        sistema=sistema_pjn,
        identificador=CUIT,
    ).exists()

    client.force_login(abogado)
    with patch("foros.pjn.views.autenticar_en_pjn") as mock_auth:
        mock_auth.return_value = {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
            "cuit": CUIT,
            "nombre_usuario": "ABOGADO PRUEBA",
            "cookies": {},
        }
        resp = client.post(
            reverse("pjn:login"),
            {"cuit": "20-12345678-9", "password": "clave"},
        )

    assert resp.status_code == HTTPStatus.FOUND
    cuenta = CuentaExterna.objects.get(sistema=sistema_pjn, identificador=CUIT)
    assert cuenta.usuario == abogado
    causa.refresh_from_db()
    assert causa.estudio == estudio
    assert causa.usuarios.filter(usuario=abogado).exists()
    assert (
        Causa.objects.filter(sistema=sistema_pjn, referencia_externa="905001").count()
        == 1
    )


def test_pjn_login_anonimo_no_crea_cuenta_externa(client) -> None:
    sistema_pjn = obtener_sistema(CODIGO_PJN, nombre=NOMBRE_PJN)
    with patch("foros.pjn.views.autenticar_en_pjn") as mock_auth:
        mock_auth.return_value = {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
            "cuit": CUIT,
            "nombre_usuario": "ABOGADO PRUEBA",
            "cookies": {},
        }
        resp = client.post(
            reverse("pjn:login"),
            {"cuit": "20-12345678-9", "password": "clave"},
        )

    assert resp.status_code == HTTPStatus.FOUND
    assert not CuentaExterna.objects.filter(
        sistema=sistema_pjn,
        identificador=CUIT,
    ).exists()
