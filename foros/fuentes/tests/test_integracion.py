from __future__ import annotations

import io
import json
import zipfile
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from config.celery_app import app as celery_app
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CausaUsuario
from foros.core.models import RolContacto
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento
from foros.fuentes.tasks import actualizar_datos_jus
from foros.fuentes.tasks import actualizar_infoleg
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_ASISTENTE
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.permisos_catalogo import ROL_LECTURA
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def _mock_stream_response(data: bytes) -> MagicMock:
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.iter_content.return_value = [data]
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


def test_integracion_ingesta_dual_celery_busqueda_cita_e_inmutabilidad(
    client,
    user,
    settings,
    monkeypatch,
) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "infoleg.csv",
            (FIXTURES_DIR / "infoleg_muestreo.csv").read_bytes(),
        )
    infoleg_zip = buf.getvalue()
    datos_jus_csv = (FIXTURES_DIR / "datos_jus_provincial.csv").read_bytes()

    def fake_get(url, **kwargs):
        if "infoleg" in url:
            return _mock_stream_response(infoleg_zip)
        return _mock_stream_response(datos_jus_csv)

    settings.INFOLEG_ZIP_URL = "https://mock.datos.test/infoleg.zip"
    settings.DATOS_JUS_CSV_URL = "https://mock.datos.test/datos_jus.csv"
    monkeypatch.setattr("foros.fuentes.tasks.requests.get", fake_get)

    res_infoleg = actualizar_infoleg.apply()
    res_prov = actualizar_datos_jus.apply()
    assert res_infoleg.get() == 3  # noqa: PLR2004
    assert res_prov.get() == 3  # noqa: PLR2004
    assert Documento.objects.count() == 6  # noqa: PLR2004

    mock_vivo = MagicMock()
    monkeypatch.setattr("foros.fuentes.services.buscar_en_vivo", mock_vivo)
    api = APIClient()
    api.force_authenticate(user)

    resp_local = api.get(reverse("fuentes_api:buscar"), {"q": "constitución"})
    assert resp_local.status_code == HTTPStatus.OK
    resultados = resp_local.json()["resultados"]
    assert len(resultados) == 2  # noqa: PLR2004
    mock_vivo.assert_not_called()

    doc_id = next(r["id"] for r in resultados if r["organismo"] == "Santa Cruz")
    causa = Causa.objects.create(estudio=user.estudio, numero="900/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)

    resp_cita = api.post(
        reverse("fuentes_api:cita-lista"),
        {
            "documento": doc_id,
            "modelo": "core.causa",
            "object_id": str(causa.pk),
        },
        format="json",
    )
    assert resp_cita.status_code == HTTPStatus.CREATED
    titulo_original = resp_cita.json()["titulo_citado"]

    resp_lista = api.get(
        reverse("fuentes_api:cita-lista"),
        {"modelo": "core.causa", "object_id": str(causa.pk)},
    )
    assert resp_lista.status_code == HTTPStatus.OK
    assert len(resp_lista.json()["results"]) == 1

    client.force_login(user)
    resp_web = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_web.status_code == HTTPStatus.OK
    assert "Citas jurídicas" in resp_web.content.decode()
    assert titulo_original in resp_web.content.decode()

    # Reimportar con título modificado no duplica ni altera la copia citada
    doc = Documento.objects.get(pk=doc_id)
    doc.titulo = "Título modificado externamente"
    doc.save(update_fields=["titulo"])
    actualizar_infoleg.apply()
    actualizar_datos_jus.apply()
    assert Documento.objects.count() == 6  # noqa: PLR2004
    cita = Cita.objects.get(object_id=str(causa.pk))
    assert cita.titulo_citado == titulo_original


def test_integracion_flujo_completo_legalize_rf7_drf_y_web(
    client,
    user,
    settings,
    monkeypatch,
) -> None:
    settings.LEGALIZE_API_KEY = "leg_int_key"
    settings.LEGALIZE_API_BASE_URL = "https://mock.legalize.test/api/v1/ar"
    laws_payload = json.loads(
        (FIXTURES_DIR / "legalize_laws.json").read_text(encoding="utf-8"),
    )
    detail_payload = json.loads(
        (FIXTURES_DIR / "legalize_law_detail.json").read_text(encoding="utf-8"),
    )
    llamadas = {"list": 0, "detail": 0}

    def fake_get(url, **kwargs):
        resp = MagicMock()
        resp.status_code = HTTPStatus.OK
        resp.raise_for_status.return_value = None
        if url.endswith("/laws"):
            llamadas["list"] += 1
            resp.json.return_value = laws_payload
        else:
            llamadas["detail"] += 1
            resp.json.return_value = detail_payload
        return resp

    monkeypatch.setattr("foros.fuentes.adapters.legalize.requests.get", fake_get)

    causa = Causa.objects.create(estudio=user.estudio, numero="901/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)

    api = APIClient()
    api.force_authenticate(user)
    resp_buscar = api.get(
        reverse("fuentes_api:buscar"),
        {"q": "consumidor", "fuente": "legalize"},
    )
    assert resp_buscar.status_code == HTTPStatus.OK
    item = resp_buscar.json()["resultados"][0]
    assert "texto" not in item
    doc_id = item["id"]

    # Detalle web dispara obtener() y persiste content_md
    client.force_login(user)
    resp_det_web = client.get(
        reverse("fuentes:documento_detalle", args=[doc_id]),
        {"causa": str(causa.pk)},
    )
    assert resp_det_web.status_code == HTTPStatus.OK
    assert "defensa del consumidor" in resp_det_web.content.decode()
    assert llamadas == {"list": 1, "detail": 1}

    # Detalle DRF reutiliza el texto persistido sin otro pedido externo
    resp_det_api = api.get(reverse("fuentes_api:documento-detalle", args=[doc_id]))
    assert resp_det_api.status_code == HTTPStatus.OK
    assert "defensa del consumidor" in resp_det_api.json()["texto"]
    assert llamadas == {"list": 1, "detail": 1}

    # Citar desde la web guarda el texto completo
    resp_citar = client.post(
        reverse("fuentes:cita_crear"),
        {
            "documento": str(doc_id),
            "modelo": "core.causa",
            "object_id": str(causa.pk),
            "next": f"{reverse('core:causa_detalle', args=[causa.pk])}#citas",
        },
    )
    assert resp_citar.status_code == HTTPStatus.FOUND
    cita = Cita.objects.get(documento_id=doc_id, object_id=str(causa.pk))
    assert "Artículo 1°" in cita.texto_citado

    # Eliminar cita desde la web
    resp_del = client.post(
        reverse("fuentes:cita_eliminar", args=[cita.pk]),
        {"next": f"{reverse('core:causa_detalle', args=[causa.pk])}#citas"},
    )
    assert resp_del.status_code == HTTPStatus.FOUND
    assert not Cita.objects.filter(pk=cita.pk).exists()


def test_integracion_redis_cache_real_tsj_sc_y_microjuris(
    user,
    settings,
    monkeypatch,
) -> None:
    redis_cache = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": settings.REDIS_URL,
            "KEY_PREFIX": "pytest-fuentes-int",
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
                "IGNORE_EXCEPTIONS": False,
            },
        },
    }
    tsj_payload = json.loads(
        (FIXTURES_DIR / "tsj_sc_hybrid_search.json").read_text(encoding="utf-8"),
    )
    mj_xml = (FIXTURES_DIR / "microjuris_search_rss.xml").read_bytes()

    tsj_resp = MagicMock()
    tsj_resp.raise_for_status.return_value = None
    tsj_resp.json.return_value = tsj_payload
    tsj_mock = MagicMock(return_value=tsj_resp)

    mj_resp = MagicMock()
    mj_resp.raise_for_status.return_value = None
    mj_resp.content = mj_xml
    mj_mock = MagicMock(return_value=mj_resp)

    monkeypatch.setattr("foros.fuentes.adapters.tsj_sc.requests.post", tsj_mock)
    monkeypatch.setattr("foros.fuentes.adapters.microjuris.requests.get", mj_mock)

    with override_settings(CACHES=redis_cache):
        cache.delete_pattern("fuentes:*")
        try:
            api = APIClient()
            api.force_authenticate(user)

            r_tsj_1 = api.get(
                reverse("fuentes_api:buscar"),
                {"q": "amparo", "fuente": "tsj_sc"},
            )
            r_tsj_2 = api.get(
                reverse("fuentes_api:buscar"),
                {"q": "  Amparo ", "fuente": "tsj_sc"},
            )
            assert r_tsj_1.status_code == HTTPStatus.OK
            assert r_tsj_2.status_code == HTTPStatus.OK
            assert tsj_mock.call_count == 1
            assert (
                "/pdf/TSJI-20260417020035-DEMO0001"
                in r_tsj_1.json()["resultados"][0]["url"]
            )

            r_mj_1 = api.get(
                reverse("fuentes_api:buscar"),
                {"q": "amparo", "fuente": "microjuris"},
            )
            r_mj_2 = api.get(
                reverse("fuentes_api:buscar"),
                {"q": "AMPARO", "fuente": "microjuris"},
            )
            assert r_mj_1.status_code == HTTPStatus.OK
            assert r_mj_2.status_code == HTTPStatus.OK
            assert mj_mock.call_count == 1
            assert len(r_mj_1.json()["resultados"]) == 2  # noqa: PLR2004
        finally:
            cache.delete_pattern("fuentes:*")


def test_integracion_matriz_permisos_multi_estudio_y_token_drf() -> None:
    estudio_a = EstudioFactory()
    estudio_b = EstudioFactory()

    abogado_a = UserFactory(estudio=estudio_a)
    no_asignado_a = UserFactory(estudio=estudio_a)
    asistente_a = UserFactory(
        estudio=estudio_a,
        rol=estudio_a.obtener_o_crear_rol_predefinido(ROL_ASISTENTE),
    )
    lectura_a = UserFactory(
        estudio=estudio_a,
        rol=estudio_a.obtener_o_crear_rol_predefinido(ROL_LECTURA),
    )
    abogado_b = UserFactory(estudio=estudio_b)

    causa_a = Causa.objects.create(estudio=estudio_a, numero="A-1/2026")
    CausaUsuario.objects.create(causa=causa_a, usuario=abogado_a)
    CausaUsuario.objects.create(causa=causa_a, usuario=asistente_a)
    CausaUsuario.objects.create(causa=causa_a, usuario=lectura_a)

    contacto_cli = Contacto.objects.create(
        estudio=estudio_a,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Autorizado",
    )
    rol_cli = RolContacto.objects.create(nombre="Actor")
    CausaContacto.objects.create(
        causa=causa_a,
        contacto=contacto_cli,
        rol=rol_cli,
        autorizado_portal=True,
    )
    cliente_a = UserFactory(
        estudio=estudio_a,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_cli,
        rol=estudio_a.obtener_o_crear_rol_predefinido(ROL_CLIENTE),
    )

    doc = Documento.objects.create(fuente="infoleg", id_externo="mat-1", titulo="Ley")
    url_citas = reverse("fuentes_api:cita-lista")

    def _client_token(u):
        token, _ = Token.objects.get_or_create(user=u)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return c

    # Abogado y asistente asignados pueden crear y ver
    c_abog_a = _client_token(abogado_a)
    r_create = c_abog_a.post(
        url_citas,
        {"documento": doc.pk, "modelo": "core.causa", "object_id": str(causa_a.pk)},
        format="json",
    )
    assert r_create.status_code == HTTPStatus.CREATED
    cita_id = r_create.json()["id"]

    c_asis_a = _client_token(asistente_a)
    assert (
        c_asis_a.get(
            url_citas,
            {"modelo": "core.causa", "object_id": str(causa_a.pk)},
        ).status_code
        == HTTPStatus.OK
    )

    # Lectura asignado: ve pero no crea ni borra
    c_lec_a = _client_token(lectura_a)
    assert (
        c_lec_a.get(
            url_citas,
            {"modelo": "core.causa", "object_id": str(causa_a.pk)},
        ).status_code
        == HTTPStatus.OK
    )
    assert (
        c_lec_a.delete(reverse("fuentes_api:cita-detalle", args=[cita_id])).status_code
        == HTTPStatus.FORBIDDEN
    )

    # No asignado, otro estudio y cliente autorizado en portal: todos 403
    for usuario_denegado in (no_asignado_a, abogado_b, cliente_a):
        c_den = _client_token(usuario_denegado)
        assert (
            c_den.get(
                url_citas,
                {"modelo": "core.causa", "object_id": str(causa_a.pk)},
            ).status_code
            == HTTPStatus.FORBIDDEN
        )
        assert (
            c_den.post(
                url_citas,
                {
                    "documento": doc.pk,
                    "modelo": "core.causa",
                    "object_id": str(causa_a.pk),
                },
                format="json",
            ).status_code
            == HTTPStatus.FORBIDDEN
        )


def test_integracion_openapi_schema_y_celery_beat_schedule(settings) -> None:
    admin_user = UserFactory(is_superuser=True, is_staff=True)
    api = APIClient()
    api.force_authenticate(admin_user)

    resp = api.get(reverse("api-schema"), {"format": "json"})
    assert resp.status_code == HTTPStatus.OK
    schema = resp.json()
    paths = schema["paths"]
    for ruta in (
        "/api/fuentes/",
        "/api/fuentes/buscar/",
        "/api/fuentes/documentos/{id}/",
        "/api/fuentes/citas/",
        "/api/fuentes/citas/{id}/",
    ):
        assert ruta in paths
    assert "CitaJuridica" in schema["components"]["schemas"]

    beat = settings.CELERY_BEAT_SCHEDULE
    assert beat["fuentes-infoleg-semanal"]["task"] == "fuentes.actualizar_infoleg"
    assert beat["fuentes-datos-jus-semanal"]["task"] == "fuentes.actualizar_datos_jus"
    assert "fuentes.actualizar_infoleg" in celery_app.tasks
    assert "fuentes.actualizar_datos_jus" in celery_app.tasks
