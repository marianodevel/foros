from datetime import date
from datetime import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from foros.agenda.constants import EstadoActividad
from foros.agenda.constants import TipoEvento
from foros.agenda.models import Evento
from foros.core.constants import ColorTablero
from foros.core.models import Causa
from foros.core.models import CeldaTablero
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_tablero_orden_alfabetico_y_por_fecha(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    c_b = Causa.objects.create(numero="200/2026", caratula="Zapata c/ Perez")
    c_a = Causa.objects.create(numero="100/2026", caratula="Alvarez c/ Gomez")
    CeldaTablero.objects.create(
        causa=c_a,
        titulo="Segundo por fecha",
        fecha=date(2026, 12, 20),
        color=ColorTablero.ROJO,
    )
    CeldaTablero.objects.create(
        causa=c_a,
        titulo="Primero por fecha",
        fecha=date(2026, 12, 10),
        color=ColorTablero.AZUL,
    )

    resp = client.get(reverse("core:tablero_causas"))
    assert resp.status_code == 200
    causas = list(resp.context["causas"])
    assert causas == [c_a, c_b]
    celdas = list(causas[0].celdas_tablero.all())
    assert [c.titulo for c in celdas] == ["Primero por fecha", "Segundo por fecha"]


def test_tablero_crear_celda_impacta_agenda_y_causa(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    causa = Causa.objects.create(numero="123/2026", caratula="Abarzua")

    resp = client.post(
        reverse("core:tablero_celda_crear", args=[causa.pk]),
        {
            "titulo": "Contestar traslado",
            "descripcion": "Detalle completo del traslado",
            "fecha": "2026-12-15",
            "color": ColorTablero.ROJO,
        },
    )
    assert resp.status_code == 302
    celda = CeldaTablero.objects.get(causa=causa)
    assert celda.titulo == "Contestar traslado"
    assert celda.evento_origen is not None
    assert celda.evento_origen.causa == causa
    assert Evento.objects.filter(causa=causa, titulo="Contestar traslado").exists()


def test_tablero_importar_cualquier_evento_sin_duplicar(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    causa = Causa.objects.create(numero="456/2026", caratula="Andrade")
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia preliminar",
        inicio=timezone.make_aware(datetime(2026, 12, 18, 10, 0)),
        tipo=TipoEvento.AUDIENCIA,
        estado=EstadoActividad.PENDIENTE,
    )
    Evento.objects.create(
        causa=causa,
        titulo="Presentación realizada",
        inicio=timezone.make_aware(datetime(2026, 12, 12, 9, 0)),
        tipo=TipoEvento.OTRO,
        estado=EstadoActividad.CUMPLIDO,
    )

    url = reverse("core:tablero_importar_eventos", args=[causa.pk])
    resp1 = client.post(url)
    assert resp1.status_code == 302
    assert CeldaTablero.objects.filter(causa=causa).count() == 2

    # Reimportar no debe duplicar
    resp2 = client.post(url)
    assert resp2.status_code == 302
    assert CeldaTablero.objects.filter(causa=causa).count() == 2


def test_tablero_editar_color_y_reordenar(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    c1 = Causa.objects.create(numero="1/2026", caratula="Alfa")
    c2 = Causa.objects.create(numero="2/2026", caratula="Beta")
    celda1 = CeldaTablero.objects.create(causa=c1, titulo="Paso 1", color=ColorTablero.ROJO)
    celda2 = CeldaTablero.objects.create(causa=c1, titulo="Paso 2", color=ColorTablero.ROJO)

    # Cambiar color
    client.post(
        reverse("core:tablero_celda_editar", args=[celda1.pk]),
        {"solo_color": "1", "color": ColorTablero.GRIS},
    )
    celda1.refresh_from_db()
    assert celda1.color == ColorTablero.GRIS

    # Reordenar columna c2 a la izquierda
    client.post(
        reverse("core:tablero_reordenar_columna", args=[c2.pk]),
        {"direccion": "izq"},
    )
    c1.refresh_from_db()
    c2.refresh_from_db()
    assert c2.orden_tablero < c1.orden_tablero

    # Reordenar celda2 arriba
    client.post(
        reverse("core:tablero_reordenar_celda", args=[celda2.pk]),
        {"direccion": "arriba"},
    )
    celda1.refresh_from_db()
    celda2.refresh_from_db()
    assert celda2.orden < celda1.orden


def test_tablero_drag_and_drop_json(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    c1 = Causa.objects.create(numero="10/2026", caratula="Causa Uno")
    c2 = Causa.objects.create(numero="20/2026", caratula="Causa Dos")
    cel1 = CeldaTablero.objects.create(causa=c1, titulo="A", color=ColorTablero.ROJO)
    cel2 = CeldaTablero.objects.create(causa=c1, titulo="B", color=ColorTablero.ROJO)

    resp_cols = client.post(
        reverse("core:tablero_reordenar_columnas_json"),
        data={"orden": [c2.pk, c1.pk]},
        content_type="application/json",
    )
    assert resp_cols.status_code == 200
    c1.refresh_from_db()
    c2.refresh_from_db()
    assert c2.orden_tablero < c1.orden_tablero

    resp_celdas = client.post(
        reverse("core:tablero_reordenar_celdas_json"),
        data={"causa_pk": c1.pk, "orden": [cel2.pk, cel1.pk]},
        content_type="application/json",
    )
    assert resp_celdas.status_code == 200
    cel1.refresh_from_db()
    cel2.refresh_from_db()
    assert cel2.orden < cel1.orden


def test_sync_bidireccional_tablero_y_agenda(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    causa = Causa.objects.create(numero="500/2026", caratula="Sync Test")

    client.post(
        reverse("core:tablero_celda_crear", args=[causa.pk]),
        {
            "titulo": "Original",
            "descripcion": "Nota 1",
            "fecha": "2026-12-20",
            "color": ColorTablero.ROJO,
        },
    )
    celda = CeldaTablero.objects.get(causa=causa)
    evento = celda.evento_origen
    assert evento is not None

    # Editar desde agenda propaga al tablero
    client.post(
        reverse("agenda:evento_editar", args=[evento.pk]),
        {
            "causa": causa.pk,
            "titulo": "Editado desde agenda",
            "inicio": "2026-12-22T10:00",
            "tipo": TipoEvento.OTRO,
            "estado": EstadoActividad.CUMPLIDO,
            "notas": "Nota 2",
        },
    )
    celda.refresh_from_db()
    assert celda.titulo == "Editado desde agenda"
    assert celda.color == ColorTablero.VERDE

    # Eliminar celda elimina el evento vinculado
    client.post(reverse("core:tablero_celda_eliminar", args=[celda.pk]))
    assert not CeldaTablero.objects.filter(pk=celda.pk).exists()
    assert not Evento.objects.filter(pk=evento.pk).exists()


def test_tablero_toggle_inactiva_htmx(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    causa = Causa.objects.create(numero="600/2026", caratula="Inactiva Test")

    resp = client.post(
        reverse("core:tablero_toggle_inactiva", args=[causa.pk]),
        HTTP_HX_REQUEST="true",
    )
    assert resp.status_code == 200
    contenido = resp.content.decode()
    assert "<html" not in contenido
    assert 'hx-swap-oob="outerHTML"' in contenido
    assert "Inactiva" in contenido
    causa.refresh_from_db()
    assert causa.inactiva_tablero is True


def test_tablero_crud_y_orden_via_htmx(client):
    user = UserFactory(is_superuser=True)
    client.force_login(user)
    causa = Causa.objects.create(numero="650/2026", caratula="HTMX CRUD")

    # Crear vía HTMX devuelve partial OOB sin recargar
    resp_crear = client.post(
        reverse("core:tablero_celda_crear", args=[causa.pk]),
        {
            "titulo": "Escrito HTMX",
            "descripcion": "Detalle HTMX",
            "fecha": "2026-12-20",
            "color": ColorTablero.ROJO,
        },
        HTTP_HX_REQUEST="true",
    )
    assert resp_crear.status_code == 200
    assert "<html" not in resp_crear.content.decode()
    assert "Escrito HTMX" in resp_crear.content.decode()
    celda = CeldaTablero.objects.get(causa=causa)

    # Editar vía HTMX
    resp_edit = client.post(
        reverse("core:tablero_celda_editar", args=[celda.pk]),
        {
            "titulo": "Escrito editado HTMX",
            "descripcion": "Detalle 2",
            "fecha": "2026-12-21",
            "color": ColorTablero.AZUL,
        },
        HTTP_HX_REQUEST="true",
    )
    assert resp_edit.status_code == 200
    assert "Escrito editado HTMX" in resp_edit.content.decode()

    # Reordenar vía form-data (htmx.ajax)
    celda2 = CeldaTablero.objects.create(
        causa=causa,
        titulo="Segunda",
        color=ColorTablero.ROJO,
    )
    resp_ord = client.post(
        reverse("core:tablero_reordenar_celdas_json"),
        {"causa_pk": causa.pk, "orden": [celda2.pk, celda.pk]},
        HTTP_HX_REQUEST="true",
    )
    assert resp_ord.status_code == 200
    celda.refresh_from_db()
    celda2.refresh_from_db()
    assert celda2.orden < celda.orden

    # Eliminar vía HTMX
    resp_del = client.post(
        reverse("core:tablero_celda_eliminar", args=[celda.pk]),
        HTTP_HX_REQUEST="true",
    )
    assert resp_del.status_code == 200
    assert not CeldaTablero.objects.filter(pk=celda.pk).exists()
