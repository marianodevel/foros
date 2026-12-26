from __future__ import annotations

from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from foros.agenda.models import Cita
from foros.agenda.models import Evento
from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.constants import TipoCausa
from foros.core.espejo import espejar_expedientes_de_cuenta
from foros.core.espejo import sistema_siped
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CeldaTablero
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.siped.models import Expediente
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ASISTENTE
from foros.users.permisos_catalogo import ROL_LECTURA
from foros.users.permisos_catalogo import PermisoEstudio
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_aislamiento_entre_estudios_en_web_y_api(client) -> None:
    est_a = EstudioFactory(slug="iso-a")
    est_b = EstudioFactory(slug="iso-b")
    user_a = UserFactory(estudio=est_a, rol=est_a.roles.get(nombre=ROL_ABOGADO))
    user_b = UserFactory(estudio=est_b, rol=est_b.roles.get(nombre=ROL_ABOGADO))

    causa_a = Causa.objects.create(estudio=est_a, numero="A-1/2026")
    causa_b = Causa.objects.create(estudio=est_b, numero="B-1/2026")
    # Mismo nombre institucional permitido en distintos estudios
    juz_a = Contacto.objects.create(
        estudio=est_a,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    juz_b = Contacto.objects.create(
        estudio=est_b,
        tipo=TipoContacto.JUZGADO,
        nombre="Juzgado Civil 1",
    )
    evento_b = Evento.objects.create(
        causa=causa_b,
        titulo="Evento B",
        inicio="2026-12-26T10:00-03:00",
    )
    cita_b = Cita.objects.create(
        estudio=est_b,
        titulo="Cita B",
        inicio="2026-12-27T10:00-03:00",
    )

    # Web
    client.force_login(user_a)
    assert (
        client.get(reverse("core:causa_detalle", args=[causa_a.pk])).status_code
        == HTTPStatus.OK
    )
    assert (
        client.get(reverse("core:causa_detalle", args=[causa_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.get(reverse("contactos:detalle", args=[juz_a.pk])).status_code
        == HTTPStatus.OK
    )
    assert (
        client.get(reverse("contactos:detalle", args=[juz_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.get(reverse("contactos:editar", args=[juz_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.get(reverse("agenda:evento_detalle", args=[evento_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.get(reverse("agenda:cita_detalle", args=[cita_b.pk])).status_code
        == HTTPStatus.NOT_FOUND
    )

    # API
    api = APIClient()
    api.force_authenticate(user_a)
    causas_api = api.get(reverse("api:causa-list")).json()["results"]
    assert [c["numero"] for c in causas_api] == ["A-1/2026"]

    contactos_api = api.get(reverse("api:contacto-list")).json()["results"]
    assert [c["id"] for c in contactos_api] == [juz_a.pk]

    # Prevención de IDOR cross-estudio al crear relaciones vía API
    assert (
        api.post(
            reverse("api:evento-list"),
            {
                "causa": causa_b.pk,
                "titulo": "IDOR",
                "inicio": "2026-12-28T10:00:00-03:00",
            },
            format="json",
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert (
        api.post(
            reverse("api:tablero-celda-list"),
            {"causa": causa_b.pk, "titulo": "IDOR celda"},
            format="json",
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )
    rol = RolContacto.objects.create(nombre="Actor")
    assert (
        api.post(
            reverse("api:causa-contacto-list"),
            {"causa": causa_a.pk, "contacto": juz_b.pk, "rol": rol.pk},
            format="json",
        ).status_code
        == HTTPStatus.BAD_REQUEST
    )
    assert not CausaContacto.objects.filter(causa=causa_a, contacto=juz_b).exists()
    assert not CeldaTablero.objects.filter(causa=causa_b).exists()

    # user_b sí ve sus propios registros
    api.force_authenticate(user_b)
    causas_b_api = api.get(reverse("api:causa-list")).json()["results"]
    assert [c["numero"] for c in causas_b_api] == ["B-1/2026"]


def test_roles_y_permisos_en_web_y_api(client) -> None:
    estudio = EstudioFactory(slug="roles-perm")
    lectura = UserFactory(estudio=estudio, rol=estudio.roles.get(nombre=ROL_LECTURA))
    asistente = UserFactory(
        estudio=estudio,
        rol=estudio.roles.get(nombre=ROL_ASISTENTE),
    )
    causa = Causa.objects.create(
        estudio=estudio,
        tipo=TipoCausa.JUDICIAL,
        numero="R-1/2026",
    )

    # Lectura puede ver pero no crear/editar/eliminar
    client.force_login(lectura)
    assert client.get(reverse("core:causa_lista")).status_code == HTTPStatus.OK
    assert client.get(reverse("core:causa_crear")).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.get(reverse("core:causa_editar", args=[causa.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.get(reverse("core:causa_eliminar", args=[causa.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )

    api = APIClient()
    api.force_authenticate(lectura)
    assert api.get(reverse("api:causa-list")).status_code == HTTPStatus.OK
    assert (
        api.post(
            reverse("api:causa-list"),
            {"tipo": TipoCausa.JUDICIAL, "numero": "R-2/2026"},
            format="json",
        ).status_code
        == HTTPStatus.FORBIDDEN
    )

    # Asistente puede crear/editar pero no eliminar
    client.force_login(asistente)
    assert client.get(reverse("core:causa_crear")).status_code == HTTPStatus.OK
    assert (
        client.get(reverse("core:causa_eliminar", args=[causa.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )
    api.force_authenticate(asistente)
    assert (
        api.delete(reverse("api:causa-detail", args=[causa.pk])).status_code
        == HTTPStatus.FORBIDDEN
    )

    # permiso_extra habilita eliminar y permiso_denegado bloquea ver
    asistente.permisos_extra = [PermisoEstudio.CAUSAS_ELIMINAR.value]
    asistente.save()
    assert (
        client.get(reverse("core:causa_eliminar", args=[causa.pk])).status_code
        == HTTPStatus.OK
    )

    lectura.permisos_denegados = [PermisoEstudio.CAUSAS_VER.value]
    lectura.save()
    client.force_login(lectura)
    assert client.get(reverse("core:causa_lista")).status_code == HTTPStatus.FORBIDDEN


def test_espejo_siped_asigna_estudio_de_la_cuenta_externa() -> None:
    est_b = EstudioFactory(slug="siped-estudio-b")
    user_b = UserFactory(estudio=est_b, rol=est_b.roles.get(nombre=ROL_ABOGADO))
    sistema = sistema_siped()
    expediente = Expediente.objects.create(
        usuario_asignado="mperez_b",
        numero_expediente="900/2026",
        caratula="Perez c/ Prueba",
        dependencia="Juzgado SIPED Test",
    )

    cuenta = CuentaExterna.objects.create(
        usuario=user_b,
        sistema=sistema,
        identificador="mperez_b",
        activo=True,
    )
    espejar_expedientes_de_cuenta(cuenta)

    causa_b = Causa.objects.get(
        estudio=est_b,
        sistema=sistema,
        referencia_externa=str(expediente.pk),
    )
    assert causa_b.juzgado is not None
    assert causa_b.juzgado.estudio == est_b
    assert causa_b.usuarios.filter(usuario=user_b).exists()
