"""Pruebas de los endpoints de soporte para la app móvil Android."""

from __future__ import annotations

from datetime import UTC
from datetime import datetime
from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.funciones import establecer_funcion_estudio
from foros.core.funciones import establecer_funcion_global
from foros.core.funciones_catalogo import Funcion
from foros.core.models import Causa
from foros.core.models import CeldaTablero
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_salud_publica_reporta_estado_api() -> None:
    client = APIClient()

    resp = client.get(reverse("api-salud"))
    assert resp.status_code == HTTPStatus.OK
    assert resp.data == {"status": "ok", "app": "foros", "api_activa": True}

    establecer_funcion_global(Funcion.API_REST.value, activa=False)
    resp_off = client.get(reverse("api-salud"))
    assert resp_off.status_code == HTTPStatus.OK
    assert resp_off.data["api_activa"] is False


def test_sesion_api_devuelve_contexto_y_respeta_modulos() -> None:
    estudio = EstudioFactory(slug="estudio-movil")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
        name="Abogado Móvil",
    )

    anon = APIClient()
    assert anon.get(reverse("api-sesion")).status_code in {
        HTTPStatus.UNAUTHORIZED,
        HTTPStatus.FORBIDDEN,
    }

    establecer_funcion_estudio(estudio, Funcion.AGENDA.value, activa=False)

    api = APIClient()
    api.force_authenticate(abogado)
    resp = api.get(reverse("api-sesion"))
    assert resp.status_code == HTTPStatus.OK
    assert resp.data["usuario"]["username"] == abogado.username
    assert resp.data["usuario"]["name"] == "Abogado Móvil"
    assert resp.data["estudio"]["id"] == estudio.pk
    assert resp.data["estudio"]["nombre"] == estudio.nombre
    assert Funcion.CAUSAS.value in resp.data["funciones_activas"]
    assert Funcion.AGENDA.value not in resp.data["funciones_activas"]
    assert "causas.ver" in resp.data["permisos"]

    establecer_funcion_estudio(estudio, Funcion.API_REST.value, activa=False)
    assert api.get(reverse("api-sesion")).status_code == HTTPStatus.FORBIDDEN


def test_serializers_incluyen_campos_informativos_para_android() -> None:
    estudio = EstudioFactory(slug="estudio-ser")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    juzgado = Contacto.objects.create(
        estudio=estudio,
        nombre="Juzgado Civil Nro 1",
        tipo=TipoContacto.JUZGADO,
    )
    cliente = Contacto.objects.create(
        estudio=estudio,
        nombre="María Gómez",
        tipo=TipoContacto.CLIENTE,
    )
    causa = Causa.objects.create(
        estudio=estudio,
        numero="CIV-10/2026",
        caratula="GÓMEZ C/ PÉREZ",
        juzgado=juzgado,
    )
    CeldaTablero.objects.create(causa=causa, titulo="Contestar traslado")
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia preliminar",
        inicio=datetime(2026, 12, 30, 10, 0, tzinfo=UTC),
    )
    Cita.objects.create(
        estudio=estudio,
        contacto=cliente,
        titulo="Entrevista inicial",
        inicio=datetime(2026, 12, 30, 15, 0, tzinfo=UTC),
    )

    api = APIClient()
    api.force_authenticate(abogado)

    causa_data = api.get(reverse("api:causa-detail", args=[causa.pk])).data
    assert causa_data["juzgado_nombre"] == "Juzgado Civil Nro 1"
    assert causa_data["organismo_nombre"] == ""
    assert causa_data["sistema_nombre"] == ""
    assert causa_data["inactiva_tablero"] is False
    assert "fecha_ult_mov" in causa_data

    celda_data = api.get(reverse("api:tablero-celda-list")).data["results"][0]
    assert celda_data["causa_numero"] == "CIV-10/2026"
    assert celda_data["causa_caratula"] == "GÓMEZ C/ PÉREZ"

    evento_data = api.get(reverse("api:evento-list")).data["results"][0]
    assert evento_data["causa_numero"] == "CIV-10/2026"
    assert evento_data["causa_caratula"] == "GÓMEZ C/ PÉREZ"

    cita_data = api.get(reverse("api:cita-list")).data["results"][0]
    assert cita_data["contacto_nombre"] == "María Gómez"


def test_tablero_causas_toggle_inactiva_e_importar_eventos() -> None:
    estudio = EstudioFactory(slug="estudio-tab-api")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    c1 = Causa.objects.create(
        estudio=estudio,
        numero="TAB-1",
        caratula="Primera",
        orden_tablero=2,
    )
    c2 = Causa.objects.create(
        estudio=estudio,
        numero="TAB-2",
        caratula="Segunda",
        orden_tablero=1,
    )
    CeldaTablero.objects.create(causa=c1, titulo="Pendiente rojo", color="rojo")
    CeldaTablero.objects.create(causa=c1, titulo="Hecho verde", color="verde")
    Evento.objects.create(
        causa=c2,
        titulo="Vencimiento clave",
        inicio=datetime(2026, 12, 31, 9, 0, tzinfo=UTC),
    )

    api = APIClient()
    api.force_authenticate(abogado)

    resp = api.get(reverse("api:tablero-celda-causas"))
    assert resp.status_code == HTTPStatus.OK
    assert [item["numero"] for item in resp.data["results"]] == ["TAB-2", "TAB-1"]
    tab1 = resp.data["results"][1]
    expected_celdas = 2
    assert tab1["pendientes_count"] == 1
    assert tab1["total_celdas"] == expected_celdas
    assert len(tab1["celdas"]) == expected_celdas

    resp_toggle = api.post(reverse("api:causa-toggle-inactiva", args=[c1.pk]))
    assert resp_toggle.status_code == HTTPStatus.OK
    assert resp_toggle.data["inactiva_tablero"] is True

    resp_imp = api.post(reverse("api:causa-importar-eventos", args=[c2.pk]))
    assert resp_imp.status_code == HTTPStatus.OK
    assert resp_imp.data["importados"] == 1


def test_api_siped_flujo_completo_y_bloqueo_403() -> None:
    from unittest.mock import patch  # noqa: PLC0415

    from foros.core.models import CuentaExterna  # noqa: PLC0415
    from foros.siped.models import Expediente  # noqa: PLC0415
    from foros.siped.models import Movimiento  # noqa: PLC0415
    from foros.siped.models import NovedadSIPED  # noqa: PLC0415
    from foros.siped.models import SesionSIPED  # noqa: PLC0415

    estudio = EstudioFactory(slug="estudio-siped-api")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    api = APIClient()
    api.force_authenticate(abogado)

    # SIPED login mock + expedientes + movimientos + novedades + sync + logout
    with patch(
        "foros.siped.api.views.session_manager.autenticar_en_siped",
        return_value={"JSESSIONID": "ok"},
    ):
        resp_login = api.post(
            reverse("api-siped-login"),
            {"username": "abog_siped", "password": "secret"},
        )
    assert resp_login.status_code == HTTPStatus.OK
    assert resp_login.data["sesion_activa"] is True
    assert CuentaExterna.objects.filter(
        usuario=abogado,
        sistema__codigo="siped",
        identificador="abog_siped",
    ).exists()

    exp_s = Expediente.objects.create(
        usuario_asignado="abog_siped",
        numero_expediente="100/2026",
        caratula="SIPED TEST",
        origen="PRIVADO",
    )
    Movimiento.objects.create(
        expediente=exp_s,
        tipo="DECRETO",
        descripcion="Despacho SIPED",
    )
    NovedadSIPED.objects.create(
        usuario_asignado="abog_siped",
        expediente=exp_s,
        tipo=NovedadSIPED.Tipo.MOVIMIENTOS_NUEVOS,
        cantidad_movimientos=1,
        detalle="1 mov",
    )

    assert api.get(reverse("api-siped-expedientes")).data["count"] == 1
    assert api.get(
        reverse("api-siped-movimientos", args=[exp_s.pk]),
    ).data["results"][0]["descripcion"] == "Despacho SIPED"
    assert api.get(reverse("api-siped-novedades")).data["count"] == 1
    assert api.post(reverse("api-siped-novedades-vistas")).data["actualizadas"] == 1

    with patch("foros.siped.api.views.sincronizar_expedientes_task.delay") as m_delay:
        resp_sync = api.post(
            reverse("api-siped-sincronizar"),
            {"fase": "fase_1"},
        )
    assert resp_sync.status_code == HTTPStatus.ACCEPTED
    m_delay.assert_called_once()

    assert api.post(reverse("api-siped-logout")).data["sesion_activa"] is False
    assert SesionSIPED.objects.get(username_intranet="abog_siped").estado == "EXPIRADA"

    # Desactivar SIPED -> 403
    establecer_funcion_estudio(estudio, Funcion.SIPED.value, activa=False)
    assert api.get(reverse("api-siped-estado")).status_code == HTTPStatus.FORBIDDEN


def test_api_pjn_flujo_completo_y_bloqueo_403() -> None:
    from unittest.mock import patch  # noqa: PLC0415

    from foros.core.models import CuentaExterna  # noqa: PLC0415
    from foros.core.models import SistemaExterno  # noqa: PLC0415
    from foros.pjn.models import ActuacionPJN  # noqa: PLC0415
    from foros.pjn.models import ExpedientePJN  # noqa: PLC0415
    from foros.pjn.models import NovedadPJN  # noqa: PLC0415
    from foros.pjn.models import SesionPJN  # noqa: PLC0415

    estudio = EstudioFactory(slug="estudio-pjn-api")
    abogado = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ABOGADO),
    )
    api = APIClient()
    api.force_authenticate(abogado)

    # PJN estado + expedientes + actuaciones + novedades + sync + logout
    sis_pjn, _ = SistemaExterno.objects.get_or_create(
        codigo="pjn",
        defaults={"nombre": "PJN", "activo": True},
    )
    CuentaExterna.objects.create(
        usuario=abogado,
        sistema=sis_pjn,
        identificador="20123456789",
    )
    SesionPJN.objects.create(
        cuit="20123456789",
        nombre_usuario="Abogado PJN",
        tokens_cifrados="enc-tok",
        estado=SesionPJN.Estado.ACTIVA,
    )
    exp_p = ExpedientePJN.objects.create(
        cuit_usuario="20123456789",
        pjn_id=501,
        clave="CAF 501/2026",
        caratula="PJN TEST",
        es_favorito=True,
    )
    ActuacionPJN.objects.create(
        expediente=exp_p,
        pjn_id=901,
        tipo="FIRMA DESPACHO",
        detalle="Actuación PJN",
    )
    NovedadPJN.objects.create(
        cuit_usuario="20123456789",
        expediente=exp_p,
        tipo=NovedadPJN.Tipo.ACTUACIONES_NUEVAS,
        cantidad_actuaciones=1,
    )

    assert api.get(reverse("api-pjn-estado")).data["sesion_activa"] is True
    assert api.get(reverse("api-pjn-expedientes")).data["count"] == 1
    assert api.get(
        reverse("api-pjn-actuaciones", args=[exp_p.pk]),
    ).data["results"][0]["detalle"] == "Actuación PJN"
    assert api.get(reverse("api-pjn-novedades")).data["count"] == 1
    assert api.post(reverse("api-pjn-novedades-vistas")).data["actualizadas"] == 1

    with patch("foros.pjn.api.views.sincronizar_expedientes_pjn_task.delay") as m_pjn:
        resp_p_sync = api.post(
            reverse("api-pjn-sincronizar"),
            {"tipo": "expedientes"},
        )
    assert resp_p_sync.status_code == HTTPStatus.ACCEPTED
    m_pjn.assert_called_once()

    assert api.post(reverse("api-pjn-logout")).data["sesion_activa"] is False
    establecer_funcion_estudio(estudio, Funcion.PJN.value, activa=False)
    assert api.get(reverse("api-pjn-estado")).status_code == HTTPStatus.FORBIDDEN
