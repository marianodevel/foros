"""Pruebas de cliente HTTP SCW, sincronización, caché PDF y polling PJN."""

from __future__ import annotations

import time
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from requests.cookies import RequestsCookieJar

from foros.pjn import polling
from foros.pjn import services
from foros.pjn.client import ClientePJN
from foros.pjn.exceptions import RateLimitPJN
from foros.pjn.exceptions import SesionPJNExpirada
from foros.pjn.exceptions import SolicitudIncompletaPJN
from foros.pjn.models import ActuacionPJN
from foros.pjn.models import ExpedientePJN
from foros.pjn.models import NovedadPJN
from foros.pjn.models import SesionPJN

pytestmark = pytest.mark.django_db

CUIT = "20123456789"
_RATE_LIMIT_TEST = 4
_DOS = 2


def _item_exp(
    pjn_id: int,
    clave: str,
    *,
    situacion: str = "EN LETRA",
    fecha: str = "2026-08-18T15:15:58.874Z",
    es_favorito: bool = False,
) -> dict:
    return {
        "id": pjn_id,
        "clave": clave,
        "numero": 1234,
        "anio": 2026,
        "numeroSubexpediente": 0,
        "caratula": f"CARATULA {clave}",
        "situacion": situacion,
        "fechaUltimaActuacion": fecha,
        "esFavorito": es_favorito,
        "camara": {
            "codigo": "14",
            "abreviatura": "FCR",
            "descripcion": "Justicia Federal de Comodoro Rivadavia",
        },
        "oficinaActual": {
            "codigo": "14_ZJ1_CIV",
            "descripcion": "JUZGADO FEDERAL NRO 1 - SECRETARIA CIVIL",
        },
    }


def _item_act(
    act_id: int,
    *,
    detalle: str = "RESOLUCION",
    tiene_documento: bool = True,
) -> dict:
    return {
        "id": act_id,
        "fechaActuacion": "2026-08-18T15:15:00.003Z",
        "tipoActuacion": {"id": 2, "descripcion": "FIRMA DESPACHO"},
        "detalle": detalle,
        "oficina": "JUZGADO FEDERAL NRO 1 - SECRETARIA CIVIL",
        "codigoOficina": "CIV",
        "fojaInicial": 62,
        "cantidadFojas": 5,
        "tieneDocumento": tiene_documento,
        "isActual": True,
        "usuario": "20999999991",
    }


def _crear_sesion_activa() -> SesionPJN:
    return services.guardar_sesion_pjn(
        CUIT,
        {
            "access_token": "tok-1",
            "refresh_token": "ref-1",
            "expires_at": time.time() + 300,
            "cuit": CUIT,
            "nombre_usuario": "ABOGADO",
            "cookies": {},
        },
    )


def _fake_session() -> MagicMock:
    session = MagicMock()
    session.cookies = RequestsCookieJar()
    session.headers = {}
    return session


def test_cliente_pagina_y_descarga_pdf_en_tres_pasos() -> None:
    session = _fake_session()

    def fake_request(method, url, params=None, headers=None, timeout=None):
        resp = MagicMock(status_code=200, headers={})
        if url.endswith("/api/expedientes/mis-relacionados"):
            if params["page"] == 0:
                resp.json.return_value = {
                    "items": [_item_exp(1, "FCR 1/2026")],
                    "hasNext": True,
                }
            else:
                resp.json.return_value = {
                    "items": [_item_exp(2, "FCR 2/2026")],
                    "hasNext": False,
                }
            return resp
        if url.endswith("/api/expedientes/1"):
            resp.json.return_value = {"acceso": "PERMITIDO", "expediente": {"id": 1}}
            return resp
        if url.endswith("/documento-info"):
            resp.json.return_value = {"id": "enc-id==", "tipo": "despacho"}
            return resp
        if url.endswith("/api/documentos/access"):
            resp.headers = {"x-rate-limit-remaining": "4"}
            resp.json.return_value = {"code": "key-123"}
            return resp
        if url.endswith("/api/documentos/download"):
            assert params == {"id": "enc-id==", "tipoDoc": "despacho", "key": "key-123"}
            resp.headers = {"Content-Disposition": 'inline; filename="despacho.pdf"'}
            resp.content = b"%PDF-1.4 contenido"
            return resp
        raise AssertionError(url)

    session.request.side_effect = fake_request
    cliente = ClientePJN(
        {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
        },
        session=session,
    )

    items = cliente.listar_relacionados(perfil="LETRADO_CAPITAL")
    assert [i["id"] for i in items] == [1, 2]

    contenido, nombre, remaining = cliente.descargar_pdf_actuacion(1, 99)
    assert contenido.startswith(b"%PDF")
    assert nombre == "despacho.pdf"
    assert remaining == _RATE_LIMIT_TEST


def test_cliente_renueva_token_ante_401() -> None:
    session = _fake_session()
    actualizados: list[dict] = []

    resp_401 = MagicMock(status_code=401, headers={})
    resp_200 = MagicMock(status_code=200, headers={})
    resp_200.json.return_value = {"perfilInicial": {"id": "LETRADO_CAPITAL"}}
    session.request.side_effect = [resp_401, resp_200]

    cliente = ClientePJN(
        {
            "access_token": "tok-vencido",
            "refresh_token": "ref-ok",
            "expires_at": time.time() + 300,
        },
        al_actualizar_sesion=actualizados.append,
        session=session,
    )

    with patch("foros.pjn.client.refrescar_token") as mock_refresh:
        mock_refresh.return_value = {
            "access_token": "tok-nuevo",
            "refresh_token": "ref-nuevo",
            "expires_at": time.time() + 300,
        }
        info = cliente.obtener_info_usuario()

    assert info["perfilInicial"]["id"] == "LETRADO_CAPITAL"
    assert len(actualizados) == 1
    assert actualizados[0]["access_token"] == "tok-nuevo"  # noqa: S105


def test_cliente_propaga_rate_limit_429() -> None:
    session = _fake_session()
    session.request.return_value = MagicMock(status_code=429, headers={})

    cliente = ClientePJN(
        {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
        },
        session=session,
    )
    with pytest.raises(RateLimitPJN):
        cliente.obtener_info_usuario()


def test_sincronizar_expedientes_fuera_de_tramite_y_favoritos() -> None:
    _crear_sesion_activa()
    cliente = MagicMock()
    cliente.obtener_info_usuario.return_value = {
        "perfilInicial": {"id": "LETRADO_CAPITAL"},
    }
    cliente.listar_relacionados.side_effect = [
        [_item_exp(100, "FCR 100/2026")],
        [_item_exp(100, "FCR 100/2026"), _item_exp(101, "FCR 101/2024")],
    ]
    cliente.listar_favoritos.return_value = [
        _item_exp(100, "FCR 100/2026", es_favorito=True),
        _item_exp(200, "FCR 200/2023", es_favorito=True),
    ]

    with patch("foros.pjn.services.crear_cliente_desde_sesion", return_value=cliente):
        res = services.sincronizar_expedientes_pjn(
            CUIT,
            incluir_fuera_de_tramite=True,
            incluir_favoritos=True,
        )

    assert res["relacionados"] == _DOS
    assert res["favoritos"] == _DOS
    exp_100 = ExpedientePJN.objects.get(cuit_usuario=CUIT, pjn_id=100)
    exp_101 = ExpedientePJN.objects.get(cuit_usuario=CUIT, pjn_id=101)
    exp_200 = ExpedientePJN.objects.get(cuit_usuario=CUIT, pjn_id=200)
    assert exp_100.es_relacionado is True
    assert exp_100.es_favorito is True
    assert exp_100.fuera_de_tramite is False
    assert exp_101.fuera_de_tramite is True
    assert exp_200.es_favorito is True


def test_cache_pdf_descarga_una_sola_vez(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    _crear_sesion_activa()
    exp = ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=900001,
        clave="FCR 1234/2026",
        caratula="PEREZ",
    )
    act = ActuacionPJN.objects.create(
        expediente=exp,
        pjn_id=800001,
        tipo="FIRMA DESPACHO",
        detalle="RESOLUCION",
        tiene_documento=True,
    )
    cliente = MagicMock()
    cliente.descargar_pdf_actuacion.return_value = (
        b"%PDF-1.4 bytes",
        "resolucion.pdf",
        4,
    )

    with patch("foros.pjn.services.crear_cliente_desde_sesion", return_value=cliente):
        act1, remaining = services.obtener_o_descargar_pdf_actuacion(act)
        act2, _ = services.obtener_o_descargar_pdf_actuacion(act1)

    assert remaining == _RATE_LIMIT_TEST
    assert act2.pdf_cacheado
    assert cliente.descargar_pdf_actuacion.call_count == 1


def test_polling_detecta_novedad_y_expira_sesion() -> None:
    _crear_sesion_activa()
    exp_prev = ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=10,
        clave="FCR 10/2026",
        caratula="PREVIO",
        situacion="EN DESPACHO",
    )
    cliente = MagicMock()
    cliente.obtener_info_usuario.return_value = {
        "perfilInicial": {"id": "LETRADO_CAPITAL"},
    }
    cliente.listar_relacionados.return_value = [
        _item_exp(10, "FCR 10/2026", situacion="EN LETRA"),
        _item_exp(11, "FCR 11/2026"),
    ]
    cliente.listar_favoritos.return_value = []
    cliente.listar_actuaciones.return_value = [_item_act(500)]

    with (
        patch("foros.pjn.polling.crear_cliente_desde_sesion", return_value=cliente),
        patch("foros.pjn.services.crear_cliente_desde_sesion", return_value=cliente),
    ):
        res = polling.ejecutar_polling_usuario_pjn(CUIT)

    assert res["novedades"] == _DOS
    assert res["actuaciones_nuevas"] == _DOS
    assert NovedadPJN.objects.filter(expediente=exp_prev, procesada=True).exists()

    # Ahora simulamos sesión expirada: debe propagar y marcar EXPIRADA
    cliente.listar_relacionados.side_effect = SesionPJNExpirada("venció")
    with (
        patch("foros.pjn.polling.crear_cliente_desde_sesion", return_value=cliente),
        pytest.raises(SesionPJNExpirada),
    ):
        polling.ejecutar_polling_usuario_pjn(CUIT)

    sesion = SesionPJN.objects.get(cuit=CUIT)
    assert sesion.estado == SesionPJN.Estado.EXPIRADA
    assert sesion.tokens_cifrados == ""


def test_listar_actuaciones_autoriza_expediente_una_vez() -> None:
    session = _fake_session()
    llamadas: list[str] = []

    def fake_request(method, url, params=None, headers=None, timeout=None):
        llamadas.append(url)
        resp = MagicMock(status_code=200, headers={})
        if url.endswith("/api/expedientes/42"):
            assert headers["Referer"].endswith("/expediente/42")
            resp.json.return_value = {"acceso": "PERMITIDO"}
            return resp
        if url.endswith("/api/actuaciones/42"):
            resp.json.return_value = {"items": [_item_act(900)], "hasNext": False}
            return resp
        if url.endswith("/documento-info"):
            resp.json.return_value = {"id": "enc==", "tipo": "despacho"}
            return resp
        if url.endswith("/api/documentos/access"):
            resp.json.return_value = {"code": "k"}
            return resp
        if url.endswith("/api/documentos/download"):
            resp.content = b"%PDF-1.4 ok"
            return resp
        raise AssertionError(url)

    session.request.side_effect = fake_request
    cliente = ClientePJN(
        {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
        },
        session=session,
    )

    items = cliente.listar_actuaciones(42)
    assert len(items) == 1
    assert llamadas[0].endswith("/api/expedientes/42")
    assert llamadas[1].endswith("/api/actuaciones/42")

    cliente.descargar_pdf_actuacion(42, 900)
    assert sum(1 for u in llamadas if u.endswith("/api/expedientes/42")) == 1


def test_403_en_actuaciones_no_expira_sesion_y_401_si() -> None:
    session = _fake_session()
    resp_403 = MagicMock(status_code=403, headers={}, text="Forbidden")
    session.request.side_effect = [resp_403, resp_403]

    cliente = ClientePJN(
        {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_at": time.time() + 300,
        },
        session=session,
    )
    with (
        patch(
            "foros.pjn.client.refrescar_token",
            return_value={
                "access_token": "tok-2",
                "refresh_token": "ref-2",
                "expires_at": time.time() + 300,
            },
        ),
        pytest.raises(SolicitudIncompletaPJN, match="HTTP 403"),
    ):
        cliente.obtener_expediente(42)

    resp_401 = MagicMock(status_code=401, headers={}, text="Unauthorized")
    session.request.side_effect = [resp_401, resp_401]
    with (
        patch(
            "foros.pjn.client.refrescar_token",
            return_value={
                "access_token": "tok-3",
                "refresh_token": "ref-3",
                "expires_at": time.time() + 300,
            },
        ),
        pytest.raises(SesionPJNExpirada),
    ):
        cliente.obtener_expediente(42)


def test_sincronizar_todas_las_actuaciones_continua_ante_error_individual() -> None:
    _crear_sesion_activa()
    ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=101,
        clave="FCR 101/2026",
        caratula="FALLA",
    )
    ExpedientePJN.objects.create(
        cuit_usuario=CUIT,
        pjn_id=102,
        clave="FCR 102/2026",
        caratula="OK",
    )
    cliente = MagicMock()
    cliente.listar_actuaciones.side_effect = [
        SolicitudIncompletaPJN("HTTP 403"),
        [_item_act(700)],
    ]

    with patch("foros.pjn.services.crear_cliente_desde_sesion", return_value=cliente):
        res = services.sincronizar_todas_las_actuaciones(CUIT)

    assert res["expedientes"] == 1
    assert res["actuaciones_creadas"] == 1
    assert res["errores"] == 1
    assert SesionPJN.objects.get(cuit=CUIT).estado == SesionPJN.Estado.ACTIVA
