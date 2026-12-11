from __future__ import annotations

from datetime import datetime
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from foros.agenda.constants import EstadoActividad
from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.models import Causa

pytestmark = pytest.mark.django_db


@pytest.fixture
def causa() -> Causa:
    return Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="1/2026")


def _en_dias(dias: int, hora: int = 10):
    fecha = timezone.localtime() + timedelta(days=dias)
    return fecha.replace(hour=hora, minute=0, second=0, microsecond=0)


def test_anonimo_es_redirigido_al_login(client) -> None:
    respuesta = client.get(reverse("agenda:lista"))

    assert respuesta.status_code == 302  # noqa: PLR2004
    assert reverse("account_login") in respuesta["Location"]


def test_lista_agrupa_por_dia(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia del lunes", inicio=_en_dias(1))
    Cita.objects.create(titulo="Reunión del lunes", inicio=_en_dias(1, hora=15))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"))

    contenido = respuesta.content.decode()
    fecha = timezone.localtime(_en_dias(1)).date().isoformat()
    assert f'data-fecha="{fecha}"' in contenido
    assert contenido.count(f'data-fecha="{fecha}"') == 1
    assert "Audiencia del lunes" in contenido
    assert "Reunión del lunes" in contenido


def test_por_defecto_muestra_vencidos_pendientes_y_esconde_cumplidos_y_cancelados(
    client,
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Vencido sin cumplir",
        inicio=_en_dias(-2),
    )
    Evento.objects.create(causa=causa, titulo="Evento futuro", inicio=_en_dias(2))
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    Evento.objects.create(
        causa=causa,
        titulo="Tarea cancelada",
        inicio=_en_dias(1),
        estado=EstadoActividad.CANCELADO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"))

    contenido = respuesta.content.decode()
    assert contenido.index("Vencido sin cumplir") < contenido.index("Evento futuro")
    assert "Tarea ya cumplida" not in contenido
    assert "Tarea cancelada" not in contenido


def test_rango_todas_muestra_los_cumplidos(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"rango": "todas"})

    assert "Tarea ya cumplida" in respuesta.content.decode()


def test_filtra_por_tipo(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia del lunes", inicio=_en_dias(1))
    Cita.objects.create(titulo="Reunión del lunes", inicio=_en_dias(1, hora=15))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"tipo": "citas"})

    contenido = respuesta.content.decode()
    assert "Reunión del lunes" in contenido
    assert "Audiencia del lunes" not in contenido


def test_filtra_por_causa(client, user, causa: Causa) -> None:
    otra = Causa.objects.create(tipo=TipoCausa.JUDICIAL, numero="2/2026")
    Evento.objects.create(causa=causa, titulo="De la causa uno", inicio=_en_dias(1))
    Evento.objects.create(causa=otra, titulo="De la causa dos", inicio=_en_dias(1))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"causa": causa.pk})

    contenido = respuesta.content.decode()
    assert "De la causa uno" in contenido
    assert "De la causa dos" not in contenido


def test_filtra_por_estado(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:lista"),
        {"rango": "todas", "estado": EstadoActividad.CUMPLIDO},
    )

    assert "Tarea ya cumplida" in respuesta.content.decode()


def test_rango_de_un_dia_del_calendario(client, user, causa: Causa) -> None:
    objetivo = _en_dias(3)
    Evento.objects.create(causa=causa, titulo="Ese día", inicio=objetivo)
    Evento.objects.create(causa=causa, titulo="Otro día", inicio=_en_dias(4))
    client.force_login(user)
    fecha = timezone.localtime(objetivo).date().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {"desde": fecha, "hasta": fecha},
    )

    contenido = respuesta.content.decode()
    assert "Ese día" in contenido
    assert "Otro día" not in contenido


def test_htmx_devuelve_solo_la_tabla(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia del lunes", inicio=_en_dias(1))
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:lista"),
        HTTP_HX_REQUEST="true",
    )

    contenido = respuesta.content.decode()
    assert respuesta.status_code == 200  # noqa: PLR2004
    assert "Audiencia del lunes" in contenido
    assert "<html" not in contenido


def _datos_evento(causa: Causa | None, **cambios: str) -> dict[str, str]:
    datos = {
        "causa": str(causa.pk) if causa else "",
        "tipo": "audiencia",
        "titulo": "Audiencia inicial",
        "inicio": "2026-12-02T10:00",
        "fin": "2026-12-02T11:00",
        "estado": "pendiente",
        "notas": "",
    }
    datos.update(cambios)
    return datos


def test_crear_evento(client, user, causa: Causa) -> None:
    client.force_login(user)

    respuesta = client.post(reverse("agenda:evento_crear"), _datos_evento(causa))

    assert respuesta.status_code == 302  # noqa: PLR2004
    evento = Evento.objects.get(titulo="Audiencia inicial")
    assert evento.causa == causa
    assert evento.creado_por == user


def test_evento_sin_causa_no_se_guarda(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("agenda:evento_crear"),
        _datos_evento(None),
    )

    assert respuesta.status_code == 200  # noqa: PLR2004
    assert not Evento.objects.exists()


def test_formulario_de_evento_precarga_la_causa(client, user, causa: Causa) -> None:
    client.force_login(user)

    respuesta = client.get(
        reverse("agenda:evento_crear"),
        {"causa": causa.pk},
    )

    assert respuesta.status_code == 200  # noqa: PLR2004
    assert respuesta.context["form"].initial["causa"] == causa.pk


def test_editar_evento(client, user, causa: Causa) -> None:
    evento = Evento.objects.create(
        causa=causa,
        titulo="Viejo",
        inicio=_en_dias(1),
    )
    client.force_login(user)

    respuesta = client.post(
        reverse("agenda:evento_editar", args=[evento.pk]),
        _datos_evento(causa, titulo="Nuevo"),
    )

    assert respuesta.status_code == 302  # noqa: PLR2004
    evento.refresh_from_db()
    assert evento.titulo == "Nuevo"
    assert evento.actualizado_por == user


def test_eliminar_evento(client, user, causa: Causa) -> None:
    evento = Evento.objects.create(causa=causa, titulo="Audiencia", inicio=_en_dias(1))
    client.force_login(user)

    respuesta = client.post(reverse("agenda:evento_eliminar", args=[evento.pk]))

    assert respuesta.status_code == 302  # noqa: PLR2004
    assert not Evento.objects.filter(pk=evento.pk).exists()


def test_crear_cita_sin_contacto(client, user) -> None:
    client.force_login(user)

    respuesta = client.post(
        reverse("agenda:cita_crear"),
        {
            "titulo": "Reunión interna",
            "inicio": "2026-12-02T10:00",
            "fin": "",
            "lugar": "Estudio",
            "estado": "pendiente",
            "notas": "",
        },
    )

    assert respuesta.status_code == 302  # noqa: PLR2004
    cita = Cita.objects.get(titulo="Reunión interna")
    assert cita.contacto is None
    assert cita.creado_por == user


def test_detalle_de_cita_muestra_el_contacto(client, user) -> None:
    contacto = Contacto.objects.create(tipo=TipoContacto.CLIENTE, nombre="Pérez, Juan")
    cita = Cita.objects.create(
        titulo="Entrevista",
        inicio=_en_dias(1),
        contacto=contacto,
    )
    client.force_login(user)

    respuesta = client.get(reverse("agenda:cita_detalle", args=[cita.pk]))

    assert "Pérez, Juan" in respuesta.content.decode()


def test_detalle_de_causa_lista_sus_eventos(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia inicial",
        inicio=_en_dias(1),
    )
    client.force_login(user)

    respuesta = client.get(reverse("core:causa_detalle", args=[causa.pk]))

    contenido = respuesta.content.decode()
    assert "Audiencia inicial" in contenido
    assert f"{reverse('agenda:evento_crear')}?causa={causa.pk}" in contenido


def test_filtra_por_estado_con_rango_por_defecto(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Tarea ya cumplida",
        inicio=_en_dias(1),
        estado=EstadoActividad.CUMPLIDO,
    )
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"estado": "cumplido"})

    assert "Tarea ya cumplida" in respuesta.content.decode()


def test_no_se_edita_un_evento_fuera_de_los_visibles(
    client,
    user,
    causa: Causa,
    monkeypatch,
) -> None:
    evento = Evento.objects.create(
        causa=causa,
        titulo="Audiencia",
        inicio=_en_dias(1),
    )
    client.force_login(user)
    monkeypatch.setattr(
        "foros.agenda.views.eventos_visibles",
        lambda usuario: Evento.objects.none(),
    )

    respuesta = client.get(reverse("agenda:evento_editar", args=[evento.pk]))

    assert respuesta.status_code == 404  # noqa: PLR2004


def test_fecha_invalida_no_rompe_la_lista(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Audiencia", inicio=_en_dias(1))
    client.force_login(user)

    respuesta = client.get(reverse("agenda:lista"), {"desde": "2026-02-31"})

    contenido = respuesta.content.decode()
    assert respuesta.status_code == 200  # noqa: PLR2004
    assert "Audiencia" in contenido


def test_dia_del_calendario_precarga_las_fechas(client, user, causa: Causa) -> None:
    objetivo = _en_dias(3)
    Evento.objects.create(causa=causa, titulo="Ese día", inicio=objetivo)
    client.force_login(user)
    fecha = timezone.localtime(objetivo).date().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {"desde": fecha, "hasta": fecha},
    )

    contenido = respuesta.content.decode()
    assert 'name="desde"' in contenido
    assert f'value="{fecha}"' in contenido
    assert 'name="hasta"' in contenido
    # Las fechas mandan sobre el rango: el select no puede decir "Pendientes".
    assert '<option value="todas" selected' in contenido
    assert "Limpiar fechas" in contenido


def test_limpiar_fechas_conserva_los_demas_filtros(
    client,
    user,
    causa: Causa,
) -> None:
    client.force_login(user)
    fecha = timezone.localdate().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {
            "desde": fecha,
            "hasta": fecha,
            "tipo": "eventos",
            "q": "Audi",
        },
    )

    contenido = respuesta.content.decode()
    assert 'id="quitar-fechas"' in contenido
    assert "tipo=eventos" in contenido
    assert "q=Audi" in contenido


def _actividad_todo_el_dia(anio: int, mes: int) -> tuple:
    inicio = datetime(anio, mes, 10, 0, 0, tzinfo=timezone.get_current_timezone())
    fin = datetime(anio, mes, 11, 0, 0, tzinfo=timezone.get_current_timezone())
    return inicio, fin


def test_evento_todo_el_dia_no_muestra_hora(client, user, causa: Causa) -> None:
    inicio, fin = _actividad_todo_el_dia(2026, 12)
    evento = Evento.objects.create(
        causa=causa,
        titulo="Feriado",
        inicio=inicio,
        fin=fin,
        todo_el_dia=True,
    )
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:evento_detalle", args=[evento.pk]),
    ).content.decode()

    assert "10 de diciembre de 2026" in contenido
    assert "00:00" not in contenido


def test_cita_todo_el_dia_no_muestra_hora(client, user) -> None:
    inicio, fin = _actividad_todo_el_dia(2026, 12)
    cita = Cita.objects.create(
        titulo="Trámite",
        inicio=inicio,
        fin=fin,
        todo_el_dia=True,
    )
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:cita_detalle", args=[cita.pk]),
    ).content.decode()

    assert "10 de diciembre de 2026" in contenido
    assert "00:00" not in contenido


def test_causa_no_muestra_hora_en_evento_de_todo_el_dia(
    client,
    user,
    causa: Causa,
) -> None:
    inicio, fin = _actividad_todo_el_dia(2026, 12)
    Evento.objects.create(
        causa=causa,
        titulo="Feriado",
        inicio=inicio,
        fin=fin,
        todo_el_dia=True,
    )
    client.force_login(user)

    contenido = client.get(
        reverse("core:causa_detalle", args=[causa.pk]),
    ).content.decode()

    assert "10/12/2026" in contenido
    assert "00:00" not in contenido


def test_lista_agrupa_por_dia_local_un_evento_de_23_30(
    client,
    user,
    causa: Causa,
) -> None:
    inicio = datetime(2026, 12, 31, 23, 30, tzinfo=timezone.get_current_timezone())
    Evento.objects.create(causa=causa, titulo="Nochevieja", inicio=inicio)
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:lista"),
        {"rango": "todas"},
    ).content.decode()

    assert 'data-fecha="2026-12-31"' in contenido
    assert 'data-fecha="2027-01-01"' not in contenido


def test_htmx_con_fechas_muestra_los_controles_actualizados(
    client,
    user,
    causa: Causa,
) -> None:
    client.force_login(user)
    fecha = timezone.localdate().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {"desde": fecha, "hasta": fecha},
        HTTP_HX_REQUEST="true",
    )

    contenido = respuesta.content.decode()
    assert 'name="desde"' in contenido
    assert 'name="hasta"' in contenido
    assert '<option value="todas" selected' in contenido
    assert 'id="quitar-fechas"' in contenido


def test_dia_anonimo_es_redirigido(client) -> None:
    respuesta = client.get(reverse("agenda:dia"))

    assert respuesta.status_code == 302  # noqa: PLR2004
    assert reverse("account_login") in respuesta["Location"]


def test_dia_muestra_solo_la_fecha_pedida(client, user, causa: Causa) -> None:
    Evento.objects.create(causa=causa, titulo="Del día", inicio=_en_dias(1))
    Evento.objects.create(causa=causa, titulo="Otro día", inicio=_en_dias(2))
    client.force_login(user)
    fecha = timezone.localtime(_en_dias(1)).date().isoformat()

    contenido = client.get(
        reverse("agenda:dia"),
        {"fecha": fecha},
    ).content.decode()

    assert "Del día" in contenido
    assert "Otro día" not in contenido


def test_dia_con_fecha_invalida_muestra_hoy(client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Reunión de hoy",
        inicio=timezone.localtime(),
    )
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:dia"),
        {"fecha": "no-es-fecha"},
    ).content.decode()

    assert "Reunión de hoy" in contenido
