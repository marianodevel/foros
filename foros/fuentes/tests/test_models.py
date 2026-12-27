from __future__ import annotations

from datetime import date

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError
from django.db.models import ProtectedError

from foros.core.models import Causa
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento

pytestmark = pytest.mark.django_db


def test_documento_fuente_id_externo_unico() -> None:
    Documento.objects.create(
        fuente="infoleg",
        id_externo="24240",
        titulo="Ley 24240",
    )
    with pytest.raises(IntegrityError):
        Documento.objects.create(
            fuente="infoleg",
            id_externo="24240",
            titulo="Duplicada",
        )


def test_documento_mismo_id_en_distintas_fuentes() -> None:
    d1 = Documento.objects.create(fuente="infoleg", id_externo="1", titulo="A")
    d2 = Documento.objects.create(fuente="juridica", id_externo="1", titulo="B")
    assert d1.pk != d2.pk


def test_documento_generated_field_busqueda() -> None:
    doc = Documento.objects.create(
        fuente="infoleg",
        id_externo="24240",
        titulo="Defensa del Consumidor",
        resumen="Protección de consumidores y usuarios.",
        fecha=date(1993, 9, 22),
    )
    doc.refresh_from_db()
    assert doc.busqueda is not None
    assert "consumidor" in doc.busqueda


def test_cita_conserva_copia_aunque_cambie_documento() -> None:
    causa = Causa.objects.create(numero="10/2026", caratula="Prueba")
    doc = Documento.objects.create(
        fuente="infoleg",
        id_externo="24240",
        titulo="Título original",
        resumen="Resumen original",
        texto="Texto original",
        url="https://ejemplo.test/original",
    )
    ct = ContentType.objects.get_for_model(Causa)
    cita = Cita.objects.create(
        documento=doc,
        content_type=ct,
        object_id=str(causa.pk),
        titulo_citado=doc.titulo,
        texto_citado=doc.texto or doc.resumen,
        url_citada=doc.url,
    )

    doc.titulo = "Título modificado"
    doc.texto = "Texto modificado"
    doc.url = "https://ejemplo.test/modificado"
    doc.save()

    cita.refresh_from_db()
    assert cita.titulo_citado == "Título original"
    assert cita.texto_citado == "Texto original"
    assert cita.url_citada == "https://ejemplo.test/original"


def test_documento_citado_esta_protegido_contra_borrado() -> None:
    causa = Causa.objects.create(numero="11/2026", caratula="Protegida")
    doc = Documento.objects.create(
        fuente="infoleg",
        id_externo="24241",
        titulo="Norma citada",
    )
    ct = ContentType.objects.get_for_model(Causa)
    Cita.objects.create(
        documento=doc,
        content_type=ct,
        object_id=str(causa.pk),
        titulo_citado=doc.titulo,
    )

    with pytest.raises(ProtectedError):
        doc.delete()
