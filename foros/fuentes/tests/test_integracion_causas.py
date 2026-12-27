from __future__ import annotations

import json
from datetime import timedelta
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.core.cache import cache
from django.db.models import ProtectedError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import EstadoCausa
from foros.core.models import Causa
from foros.core.models import CausaUsuario
from foros.fuentes import services
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"
DOS_CITAS = 2


@pytest.fixture(autouse=True)
def _limpiar_cache() -> None:
    cache.clear()


def _mock_resp(
    *,
    payload: dict | None = None,
    text: str = "",
    status_code: int = HTTPStatus.OK,
) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.raise_for_status.return_value = None
    if payload is not None:
        resp.json.return_value = payload
    return resp


def test_borrar_causa_web_limpia_citas_y_libera_documento(client, user) -> None:
    causa_1 = Causa.objects.create(estudio=user.estudio, numero="INT-DEL-1/2026")
    causa_2 = Causa.objects.create(estudio=user.estudio, numero="INT-DEL-2/2026")
    CausaUsuario.objects.create(causa=causa_1, usuario=user)
    CausaUsuario.objects.create(causa=causa_2, usuario=user)

    doc_compartido = Documento.objects.create(
        fuente="infoleg",
        id_externo="del-compartido",
        titulo="Ley compartida",
        texto="Texto compartido.",
    )
    doc_exclusivo = Documento.objects.create(
        fuente="datos_jus",
        id_externo="del-exclusivo",
        titulo="Ley exclusiva",
        texto="Texto exclusivo.",
    )

    services.crear_cita(
        usuario=user,
        documento=doc_compartido,
        modelo="core.causa",
        object_id=causa_1.pk,
    )
    services.crear_cita(
        usuario=user,
        documento=doc_exclusivo,
        modelo="core.causa",
        object_id=causa_1.pk,
    )
    cita_2 = services.crear_cita(
        usuario=user,
        documento=doc_compartido,
        modelo="core.causa",
        object_id=causa_2.pk,
    )

    client.force_login(user)
    url_eliminar = reverse("core:causa_eliminar", args=[causa_1.pk])

    resp_confirm = client.get(url_eliminar)
    assert resp_confirm.status_code == HTTPStatus.OK
    assert "2 citas jurídicas" in resp_confirm.content.decode()

    with pytest.raises(ProtectedError):
        doc_exclusivo.delete()

    resp_post = client.post(url_eliminar)
    assert resp_post.status_code == HTTPStatus.FOUND
    assert not Causa.objects.filter(pk=causa_1.pk).exists()
    assert services.listar_citas_de_objeto(causa_2).count() == 1
    assert Cita.objects.filter(pk=cita_2.pk).exists()
    assert Cita.objects.filter(object_id=str(causa_1.pk)).count() == 0

    # Los documentos siguen existiendo y doc_exclusivo ya puede eliminarse
    assert Documento.objects.filter(pk=doc_compartido.pk).exists()
    assert Documento.objects.filter(pk=doc_exclusivo.pk).exists()
    doc_exclusivo.delete()
    assert not Documento.objects.filter(pk=doc_exclusivo.pk).exists()


def test_borrar_causa_api_y_queryset_limpia_citas(user) -> None:
    causa_api = Causa.objects.create(estudio=user.estudio, numero="INT-API/2026")
    causa_qs = Causa.objects.create(estudio=user.estudio, numero="INT-QS/2026")
    CausaUsuario.objects.create(causa=causa_api, usuario=user)
    CausaUsuario.objects.create(causa=causa_qs, usuario=user)

    doc = Documento.objects.create(
        fuente="infoleg",
        id_externo="del-api-qs",
        titulo="Ley 24.240",
    )
    cita_api = services.crear_cita(
        usuario=user,
        documento=doc,
        modelo="core.causa",
        object_id=causa_api.pk,
    )
    cita_qs = services.crear_cita(
        usuario=user,
        documento=doc,
        modelo="core.causa",
        object_id=causa_qs.pk,
    )

    api = APIClient()
    api.force_authenticate(user)
    resp_del = api.delete(reverse("api:causa-detail", args=[causa_api.pk]))
    assert resp_del.status_code == HTTPStatus.NO_CONTENT
    assert not Cita.objects.filter(pk=cita_api.pk).exists()
    assert Cita.objects.filter(pk=cita_qs.pk).exists()

    Causa.objects.filter(pk=causa_qs.pk).delete()
    assert not Cita.objects.filter(pk=cita_qs.pk).exists()
    assert Documento.objects.filter(pk=doc.pk).exists()


def test_citar_en_causa_desde_saij_juba_y_bo_sc_con_rf7(
    client,
    user,
    settings,
    monkeypatch,
) -> None:
    settings.SAIJ_API_BASE_URL = "https://mock.saij.test"
    settings.JUBA_BASE_URL = "https://mock.juba.test"
    settings.BO_SC_BASE_URL = "https://mock.bosc.test"

    # Mocks compartidos por URL (saij, juba y bo_sc comparten el módulo requests)
    saij_busq = json.loads(
        (FIXTURES_DIR / "saij_busqueda.json").read_text(encoding="utf-8"),
    )
    saij_leg = json.loads(
        (FIXTURES_DIR / "saij_doc_legislacion.json").read_text(encoding="utf-8"),
    )
    juba_form = (FIXTURES_DIR / "juba_buscar.html").read_text(encoding="utf-8")
    juba_res = (FIXTURES_DIR / "juba_resultados.html").read_text(encoding="utf-8")
    juba_fallo = (FIXTURES_DIR / "juba_fallo.html").read_text(encoding="utf-8")
    bosc_search = (FIXTURES_DIR / "bosc_search.html").read_text(encoding="utf-8")
    bosc_art = (FIXTURES_DIR / "bosc_articulo.html").read_text(encoding="utf-8")

    def _router_get(url: str, **kwargs) -> MagicMock:
        if "mock.saij.test" in url:
            return _mock_resp(
                payload=saij_busq if url.endswith("/busqueda") else saij_leg,
            )
        if "mock.juba.test" in url:
            return _mock_resp(text=juba_fallo)
        return _mock_resp(
            text=bosc_search if "resultados-de-busqueda" in url else bosc_art,
        )

    session_mock = MagicMock()
    session_mock.headers = {}
    session_mock.get.return_value = _mock_resp(text=juba_form)
    session_mock.post.return_value = _mock_resp(text=juba_res)
    monkeypatch.setattr(
        "foros.fuentes.adapters.juba.requests.Session",
        MagicMock(return_value=session_mock),
    )
    monkeypatch.setattr("requests.get", _router_get)

    causa = Causa.objects.create(estudio=user.estudio, numero="INT-VIVO/2026")
    CausaUsuario.objects.create(causa=causa, usuario=user)
    client.force_login(user)

    def _buscar_detalle_y_citar(fuente: str, q: str, id_externo: str) -> Cita:
        r_busq = client.get(
            reverse("fuentes:buscar"),
            {"fuente": fuente, "q": q, "causa": str(causa.pk)},
        )
        assert r_busq.status_code == HTTPStatus.OK
        doc = Documento.objects.get(fuente=fuente, id_externo=id_externo)
        r_det = client.get(
            reverse("fuentes:documento_detalle", args=[doc.pk]),
            {"causa": str(causa.pk)},
        )
        assert r_det.status_code == HTTPStatus.OK
        r_cita = client.post(
            reverse("fuentes:cita_crear"),
            {
                "documento": str(doc.pk),
                "modelo": "core.causa",
                "object_id": str(causa.pk),
                "next": f"{reverse('core:causa_detalle', args=[causa.pk])}#citas",
            },
        )
        assert r_cita.status_code == HTTPStatus.FOUND
        return Cita.objects.get(documento=doc, object_id=str(causa.pk))

    # 1. SAIJ (legislación con RF7)
    cita_saij = _buscar_detalle_y_citar(
        "saij",
        "consumidor",
        "30602002-7000-005u-gcsr-senoiculoser",
    )
    assert "Artículo 1°" in cita_saij.texto_citado
    assert "[[" not in cita_saij.texto_citado

    # 2. JUBA (sumario con fallo completo RF7 + sumario sin idFallo)
    cita_juba_fallo = _buscar_detalle_y_citar(
        "juba",
        "consumidor",
        "B259895:199192",
    )
    assert "En la ciudad de La Plata" in cita_juba_fallo.texto_citado
    doc_juba_sin_fallo = Documento.objects.get(fuente="juba", id_externo="B5096976")
    assert doc_juba_sin_fallo.texto != ""
    cita_juba_sum = services.crear_cita(
        usuario=user,
        documento=doc_juba_sin_fallo,
        modelo="core.causa",
        object_id=causa.pk,
    )
    assert cita_juba_sum.texto_citado == doc_juba_sin_fallo.texto

    # 3. Boletín Oficial de Santa Cruz (RF7)
    cita_bosc = _buscar_detalle_y_citar(
        "bo_sc",
        "decreto",
        "legislacion/leyes/63792",
    )
    assert "DECRETO N° 1306" in cita_bosc.texto_citado

    resp_causa = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_causa.status_code == HTTPStatus.OK
    html = resp_causa.content.decode()
    assert "Citas jurídicas" in html
    assert cita_saij.titulo_citado in html
    assert cita_juba_fallo.titulo_citado in html
    assert cita_bosc.titulo_citado in html


def test_editar_archivar_causa_y_revocar_asignacion(client, user) -> None:
    causa = Causa.objects.create(
        estudio=user.estudio,
        numero="INT-REV/2026",
        caratula="Original c/ Demandado",
        estado=EstadoCausa.EN_TRAMITE,
    )
    asignacion = CausaUsuario.objects.create(causa=causa, usuario=user)
    doc = Documento.objects.create(
        fuente="infoleg",
        id_externo="rev-1",
        titulo="Ley de Contrato de Trabajo",
        texto="Artículo 245.",
    )
    cita = services.crear_cita(
        usuario=user,
        documento=doc,
        modelo="core.causa",
        object_id=causa.pk,
    )

    # Editar y archivar la causa no altera ni oculta la cita para el asignado
    causa.caratula = "Actualizada c/ Demandado"
    causa.estado = EstadoCausa.ARCHIVADA
    causa.save(update_fields=["caratula", "estado"])

    client.force_login(user)
    api = APIClient()
    api.force_authenticate(user)

    resp_arch = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert resp_arch.status_code == HTTPStatus.OK
    assert "Ley de Contrato de Trabajo" in resp_arch.content.decode()
    assert (
        api.get(
            reverse("fuentes_api:cita-lista"),
            {"modelo": "core.causa", "object_id": str(causa.pk)},
        ).status_code
        == HTTPStatus.OK
    )

    # Revocar asignación bloquea inmediatamente DRF y web
    asignacion.delete()
    assert (
        api.get(
            reverse("fuentes_api:cita-lista"),
            {"modelo": "core.causa", "object_id": str(causa.pk)},
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api.get(reverse("fuentes_api:cita-detalle", args=[cita.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        api.delete(reverse("fuentes_api:cita-detalle", args=[cita.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.post(
            reverse("fuentes:cita_crear"),
            {
                "documento": str(doc.pk),
                "modelo": "core.causa",
                "object_id": str(causa.pk),
            },
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.post(
            reverse("fuentes:cita_eliminar", args=[cita.pk]),
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    resp_sin_asig = client.get(reverse("core:causa_detalle", args=[causa.pk]))
    assert "Citas jurídicas" not in resp_sin_asig.content.decode()

    # Usuario inactivo y cliente expirado son rechazados aunque estén asignados
    inactivo = UserFactory(estudio=user.estudio, is_active=False)
    CausaUsuario.objects.create(causa=causa, usuario=inactivo)
    api.force_authenticate(inactivo)
    assert (
        api.get(
            reverse("fuentes_api:cita-lista"),
            {"modelo": "core.causa", "object_id": str(causa.pk)},
        ).status_code
        == HTTPStatus.FORBIDDEN
    )

    contacto_exp = Contacto.objects.create(
        estudio=user.estudio,
        tipo=TipoContacto.CLIENTE,
        nombre="Cliente Expirado",
    )
    cliente_exp = UserFactory(
        estudio=user.estudio,
        tipo=TipoUsuario.CLIENTE,
        contacto=contacto_exp,
        rol=user.estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE),
        expira_en=timezone.now() - timedelta(days=1),
    )
    assert cliente_exp.esta_expirado is True
    api.force_authenticate(cliente_exp)
    assert api.get(reverse("fuentes_api:catalogo")).status_code == HTTPStatus.FORBIDDEN


def test_multiples_citas_ordenamiento_aislamiento_y_causa_eliminada(
    client,
    user,
) -> None:
    causa_a = Causa.objects.create(estudio=user.estudio, numero="INT-ORD-A/2026")
    causa_b = Causa.objects.create(estudio=user.estudio, numero="INT-ORD-B/2026")
    CausaUsuario.objects.create(causa=causa_a, usuario=user)
    CausaUsuario.objects.create(causa=causa_b, usuario=user)

    doc_1 = Documento.objects.create(fuente="infoleg", id_externo="ord-1", titulo="Uno")
    doc_2 = Documento.objects.create(fuente="infoleg", id_externo="ord-2", titulo="Dos")
    doc_3 = Documento.objects.create(
        fuente="infoleg",
        id_externo="ord-3",
        titulo="Tres",
    )

    cita_1 = services.crear_cita(
        usuario=user,
        documento=doc_1,
        modelo="core.causa",
        object_id=causa_a.pk,
    )
    cita_2 = services.crear_cita(
        usuario=user,
        documento=doc_2,
        modelo="core.causa",
        object_id=causa_a.pk,
    )
    cita_b = services.crear_cita(
        usuario=user,
        documento=doc_3,
        modelo="core.causa",
        object_id=causa_b.pk,
    )

    api = APIClient()
    api.force_authenticate(user)
    url_citas = reverse("fuentes_api:cita-lista")

    resp_a = api.get(
        url_citas,
        {"modelo": "core.causa", "object_id": str(causa_a.pk)},
    )
    assert resp_a.status_code == HTTPStatus.OK
    ids_a = [item["id"] for item in resp_a.json()["results"]]
    assert ids_a == [cita_2.pk, cita_1.pk]

    resp_b = api.get(
        url_citas,
        {"modelo": "core.causa", "object_id": str(causa_b.pk)},
    )
    assert resp_b.status_code == HTTPStatus.OK
    assert [item["id"] for item in resp_b.json()["results"]] == [cita_b.pk]

    # Causa recién eliminada / inexistente
    id_eliminado = causa_b.pk
    causa_b.delete()
    resp_api_404 = api.post(
        url_citas,
        {
            "documento": doc_1.pk,
            "modelo": "core.causa",
            "object_id": str(id_eliminado),
        },
        format="json",
    )
    assert resp_api_404.status_code in (
        HTTPStatus.BAD_REQUEST,
        HTTPStatus.NOT_FOUND,
    )

    # Modelo no citable
    resp_modelo_invalido = api.post(
        url_citas,
        {
            "documento": doc_1.pk,
            "modelo": "users.user",
            "object_id": str(user.pk),
        },
        format="json",
    )
    assert resp_modelo_invalido.status_code == HTTPStatus.BAD_REQUEST

    client.force_login(user)
    resp_web_inexistente = client.post(
        reverse("fuentes:cita_crear"),
        {
            "documento": str(doc_1.pk),
            "modelo": "core.causa",
            "object_id": str(id_eliminado),
        },
    )
    assert resp_web_inexistente.status_code == HTTPStatus.FOUND

    resp_web_modelo = client.post(
        reverse("fuentes:cita_crear"),
        {
            "documento": str(doc_1.pk),
            "modelo": "users.user",
            "object_id": str(user.pk),
        },
    )
    assert resp_web_modelo.status_code == HTTPStatus.FOUND
    assert Cita.objects.count() == DOS_CITAS
