from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.models import Causa
from foros.core.models import CausaUsuario
from foros.core.permisos import objetos_citables_accesibles
from foros.core.permisos import puede_acceder_objeto_citable
from foros.fuentes import permisos as fuentes_permisos
from foros.fuentes import services
from foros.fuentes import views as fuentes_views
from foros.fuentes.adapters import datos_jus
from foros.fuentes.adapters import infoleg
from foros.fuentes.adapters import juridica
from foros.fuentes.adapters import legalize
from foros.fuentes.adapters import microjuris
from foros.fuentes.adapters import tsj_sc
from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.admin import CitaAdmin
from foros.fuentes.admin import DocumentoAdmin
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento
from foros.users.models import TipoUsuario
from foros.users.models import User
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_modelos_str_y_admin(client) -> None:
    causa = Causa.objects.create(numero="500/2026", caratula="Admin Test")
    doc = Documento.objects.create(
        fuente="infoleg",
        id_externo="500",
        titulo="X" * 120,
    )
    ct = ContentType.objects.get_for_model(Causa)
    cita = Cita.objects.create(
        documento=doc,
        content_type=ct,
        object_id=str(causa.pk),
        titulo_citado="Y" * 120,
    )

    assert str(doc).startswith("infoleg: ")
    assert str(cita).startswith(f"Cita #{cita.pk}: ")

    doc_admin = DocumentoAdmin(Documento, MagicMock())
    cita_admin = CitaAdmin(Cita, MagicMock())
    assert len(doc_admin.titulo_corto(doc)) == 80  # noqa: PLR2004
    assert len(cita_admin.titulo_corto(cita)) == 80  # noqa: PLR2004

    admin_user = UserFactory(is_superuser=True, is_staff=True)
    client.force_login(admin_user)
    assert (
        client.get(reverse("admin:fuentes_documento_changelist")).status_code
        == HTTPStatus.OK
    )
    assert (
        client.get(reverse("admin:fuentes_cita_changelist")).status_code
        == HTTPStatus.OK
    )


def test_permisos_desacoplados_y_usuarios_invalidos(settings, user) -> None:
    causa = Causa.objects.create(estudio=user.estudio, numero="501/2026")

    assert not fuentes_permisos.puede_acceder_objeto(user, None)
    assert not puede_acceder_objeto_citable(user, user)
    assert not objetos_citables_accesibles(user, User).exists()

    settings.FUENTES_VERIFICADOR_PERMISOS = ""
    settings.FUENTES_CONSULTOR_OBJETOS_CITABLES = ""
    assert not fuentes_permisos.puede_acceder_objeto(user, causa)
    assert not fuentes_permisos.objetos_accesibles(user, Causa).exists()

    inactivo = UserFactory(estudio=user.estudio, is_active=False)
    assert not fuentes_permisos.es_miembro_autenticado(inactivo)
    assert not puede_acceder_objeto_citable(inactivo, causa)

    contacto = Contacto.objects.create(
        estudio=user.estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Expirado",
    )
    expirado = UserFactory(
        estudio=user.estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto,
        rol=user.estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE),
        expira_en=timezone.now() - timedelta(hours=2),
    )
    assert not fuentes_permisos.es_miembro_autenticado(expirado)
    assert not puede_acceder_objeto_citable(expirado, causa)
    assert not objetos_citables_accesibles(expirado, Causa).exists()


def test_validaciones_servicios_y_drf_citas(user) -> None:
    causa = Causa.objects.create(estudio=user.estudio, numero="502/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)
    doc = Documento.objects.create(fuente="infoleg", id_externo="502", titulo="Ley")
    ct = ContentType.objects.get_for_model(Causa)
    Cita.objects.create(
        documento=doc,
        content_type=ct,
        object_id=str(causa.pk),
        titulo_citado=doc.titulo,
    )

    with pytest.raises(ValueError, match="no admite citas"):
        services.resolver_objeto_citable("users.user", user.pk)
    with pytest.raises(ValueError, match="no admite citas"):
        services.resolver_objeto_citable("sin_punto", 1)
    with pytest.raises(LookupError):
        services.resolver_objeto_citable("core.causa", "no-es-numero")
    with pytest.raises(ValueError, match="Indicá el modelo"):
        services.citas_accesibles_para_usuario(user, object_id=str(causa.pk))
    with pytest.raises(ValueError, match="no admite citas"):
        services.citas_accesibles_para_usuario(user, modelo="users.user")

    api_client = APIClient()
    api_client.force_authenticate(user)
    url = reverse("fuentes_api:cita-lista")

    assert (
        api_client.post(
            url,
            {
                "documento": doc.pk,
                "modelo": "users.user",
                "object_id": str(user.pk),
            },
            format="json",
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api_client.post(
            url,
            {
                "documento": doc.pk,
                "modelo": "core.causa",
                "object_id": "999999",
            },
            format="json",
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api_client.get(url, {"object_id": str(causa.pk)}).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api_client.get(url, {"modelo": "users.user"}).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api_client.get(
            url,
            {"modelo": "core.causa", "object_id": "999999"},
        ).status_code
        == HTTPStatus.NOT_FOUND
    )
    resp_modelo = api_client.get(url, {"modelo": "core.causa"})
    assert resp_modelo.status_code == HTTPStatus.OK
    assert len(resp_modelo.json()["results"]) == 1


def test_infoleg_y_datos_jus_lotes_fechas_y_command_errors(
    tmp_path: Path,
    monkeypatch,
) -> None:
    assert infoleg._fecha("invalida") is None  # noqa: SLF001
    assert datos_jus._fecha("invalida") is None  # noqa: SLF001
    assert datos_jus._extraer_id("   /  ") == ""  # noqa: SLF001
    assert datos_jus._normalizar_url("") == ""  # noqa: SLF001
    assert (
        datos_jus._normalizar_url("https://www.saij.gob.ar/LPZ1")  # noqa: SLF001
        == "https://www.saij.gob.ar/LPZ1"
    )

    monkeypatch.setattr(infoleg, "LOTE", 2)
    assert infoleg.importar(FIXTURES_DIR / "infoleg_muestreo.csv") == 3  # noqa: PLR2004

    monkeypatch.setattr(datos_jus, "LOTE", 2)
    csv_extra = tmp_path / "datos_jus_extra.csv"
    csv_extra.write_text(
        (FIXTURES_DIR / "datos_jus_provincial.csv").read_text(encoding="utf-8")
        + "Santa Cruz,Ley,99,Vigente,2020-01-01,2020-01-02,LEY 99,Res,Sum,,,78\n",
        encoding="utf-8",
    )
    assert datos_jus.importar(csv_extra) == 3  # noqa: PLR2004

    malo = tmp_path / "malo.csv"
    malo.write_text("col_a,col_b\n1,2\n", encoding="utf-8")
    with pytest.raises(CommandError, match="columnas"):
        call_command("importar_infoleg", str(malo))
    with pytest.raises(CommandError, match="columnas"):
        call_command("importar_datos_jus", str(malo))


def test_adaptadores_fechas_errores_y_fallbacks(settings, monkeypatch) -> None:
    assert juridica._fecha("no-fecha") is None  # noqa: SLF001
    assert legalize._fecha("no-fecha") is None  # noqa: SLF001
    assert legalize._url_http("no-es-url") == ""  # noqa: SLF001
    assert tsj_sc._fecha("no-fecha") is None  # noqa: SLF001
    assert microjuris._fecha("") is None  # noqa: SLF001
    assert microjuris._fecha("fecha-invalida") is None  # noqa: SLF001

    settings.LEGALIZE_API_KEY = "k"
    monkeypatch.setattr(
        "foros.fuentes.adapters.legalize.requests.get",
        MagicMock(side_effect=requests.Timeout("timeout")),
    )
    with pytest.raises(FuenteError, match="Legalize"):
        legalize.LegalizeAdapter().buscar("amparo")
    with pytest.raises(FuenteError, match="Legalize"):
        legalize.LegalizeAdapter().obtener("ley-1")

    monkeypatch.setattr(
        "foros.fuentes.adapters.tsj_sc.requests.post",
        MagicMock(side_effect=requests.Timeout("timeout")),
    )
    with pytest.raises(FuenteError, match="TSJ Santa Cruz"):
        tsj_sc.TsjSantaCruzAdapter().buscar("amparo")

    xml_edge = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item><title>Sin ID</title></item>
      <item><title>Con GUID</title><guid>guid-1</guid><link>https://x.test/1</link></item>
      <item><title>Corte limite</title><link>https://x.test/2</link></item>
    </channel></rss>"""
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.content = xml_edge
    monkeypatch.setattr(
        "foros.fuentes.adapters.microjuris.requests.get",
        MagicMock(return_value=resp),
    )
    res = microjuris.MicrojurisAdapter().buscar("amparo", limite=1)
    assert len(res) == 1
    assert res[0].id_externo == "guid-1"


def test_vistas_web_casos_borde_y_seguridad_redirect(client, user) -> None:
    assert fuentes_views._parsear_limite("abc") == 20  # noqa: PLR2004, SLF001
    assert fuentes_views._parsear_limite("999") == 25  # noqa: PLR2004, SLF001
    assert fuentes_views._parsear_limite("-5") == 1  # noqa: SLF001
    assert fuentes_views._formatear_datos_extra(None) == []  # noqa: SLF001

    datos_fmt = fuentes_views._formatear_datos_extra(  # noqa: SLF001
        {
            "vacio": "",
            "nulo": None,
            "lista_vacia": [],
            "has_pdf": False,
            "campo_custom": "valor",
        },
    )
    assert {d["etiqueta"]: d["valor"] for d in datos_fmt} == {
        "PDF disponible": "No",
        "Campo custom": "valor",
    }

    rf = RequestFactory()
    req = rf.post("/fuentes/citas/crear/", {"next": "https://evil.example/phish"})
    redir = fuentes_views._redirigir_seguro(req, "/fuentes/")  # noqa: SLF001
    assert redir.url == "/fuentes/"

    doc = Documento.objects.create(fuente="infoleg", id_externo="503", titulo="Ley")
    client.force_login(user)

    resp_desconocida = client.get(
        reverse("fuentes:buscar"),
        {"q": "amparo", "fuente": "no-existe"},
    )
    assert "no existe" in resp_desconocida.content.decode()

    resp_corta = client.get(reverse("fuentes:buscar"), {"q": "a"})
    assert "entre 2 y 200 caracteres" in resp_corta.content.decode()

    assert (
        client.post(
            reverse("fuentes:cita_crear"),
            {"documento": "abc"},
        ).status_code
        == HTTPStatus.FOUND
    )
    assert (
        client.post(
            reverse("fuentes:cita_crear"),
            {"documento": str(doc.pk), "object_id": ""},
        ).status_code
        == HTTPStatus.FOUND
    )
    assert (
        client.post(
            reverse("fuentes:cita_crear"),
            {
                "documento": str(doc.pk),
                "modelo": "core.causa",
                "object_id": "999999",
            },
        ).status_code
        == HTTPStatus.FOUND
    )
    assert not Cita.objects.filter(documento=doc).exists()
