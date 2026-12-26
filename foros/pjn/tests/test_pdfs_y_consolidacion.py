"""Pruebas de utilidades PDF, consolidación, gestor de tareas y vistas PJN."""

from __future__ import annotations

import time
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from http import HTTPStatus
from io import BytesIO
from unittest.mock import MagicMock
from unittest.mock import Mock
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader
from pypdf import PdfWriter

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core import pdf as core_pdf
from foros.core.espejo import obtener_sistema
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.pjn import gestor_tareas
from foros.pjn import services
from foros.pjn.constants import CODIGO_PJN
from foros.pjn.constants import NOMBRE_PJN
from foros.pjn.exceptions import RateLimitPJN
from foros.pjn.exceptions import SesionPJNExpirada
from foros.pjn.models import ActuacionPJN
from foros.pjn.models import DocumentoConsolidadoPJN
from foros.pjn.models import ExpedientePJN
from foros.pjn.models import NovedadPJN
from foros.users.models import TipoUsuario
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.tests.factories import EstudioFactory
from foros.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

CUIT = "20123456789"
_DOS = 2
_TRES = 3
_ANCHO_PRIMERA = 200
_ANCHO_SEGUNDA = 300
_ANCHO_TERCERA = 400


def _crear_pdf_con_ancho(ancho: int = 200, paginas: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(paginas):
        writer.add_blank_page(width=ancho, height=200)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _crear_sesion_pjn(cuit: str = CUIT):
    return services.guardar_sesion_pjn(
        cuit,
        {
            "access_token": "tok-1",
            "refresh_token": "ref-1",
            "expires_at": time.time() + 300,
            "cuit": cuit,
            "nombre_usuario": "ABOGADO PRUEBA",
            "cookies": {},
        },
    )


def _crear_actuacion_con_pdf(
    expediente: ExpedientePJN,
    pjn_id: int,
    *,
    fecha: datetime,
    ancho: int = 200,
    descargado_en: datetime | None = None,
) -> ActuacionPJN:
    act = ActuacionPJN.objects.create(
        expediente=expediente,
        pjn_id=pjn_id,
        fecha_actuacion=fecha,
        tipo="FIRMA DESPACHO",
        detalle=f"Actuación {pjn_id}",
        tiene_documento=True,
        nombre_pdf=f"act_{pjn_id}.pdf",
        pdf_descargado_en=descargado_en or timezone.now(),
    )
    act.archivo_pdf.save(
        f"act_{pjn_id}.pdf",
        ContentFile(_crear_pdf_con_ancho(ancho=ancho)),
        save=True,
    )
    return act


class TestCorePdfUtils:
    def test_comprimir_pdf_reduce_tamano_y_resguarda_fallos(self) -> None:
        original = _crear_pdf_con_ancho(paginas=3)
        comprimido = b"%PDF-1.5\n" + b"x" * 20

        with patch(
            "foros.core.pdf.subprocess.run",
            return_value=Mock(returncode=0, stdout=comprimido, stderr=b""),
        ):
            assert core_pdf.comprimir_pdf(original) == comprimido

        with patch(
            "foros.core.pdf.subprocess.run",
            return_value=Mock(returncode=1, stdout=b"", stderr=b"err"),
        ):
            assert core_pdf.comprimir_pdf(original) == original

        no_pdf = b"<html>no es pdf</html>"
        with patch("foros.core.pdf.subprocess.run") as run:
            assert core_pdf.comprimir_pdf(no_pdf) == no_pdf
        run.assert_not_called()

    def test_consolidar_pdfs_une_en_orden_y_omite_corruptos(self) -> None:
        p1 = _crear_pdf_con_ancho(ancho=_ANCHO_PRIMERA)
        p2 = _crear_pdf_con_ancho(ancho=_ANCHO_SEGUNDA)
        salida = core_pdf.consolidar_pdfs(
            [b"", b"no-es-pdf", p1, p2],
            comprimir=False,
        )
        assert salida is not None
        reader = PdfReader(BytesIO(salida))
        assert len(reader.pages) == _DOS
        assert int(reader.pages[0].mediabox.width) == _ANCHO_PRIMERA
        assert int(reader.pages[1].mediabox.width) == _ANCHO_SEGUNDA

        assert core_pdf.consolidar_pdfs([b"", b"invalido"], comprimir=False) is None

    def test_nombre_pdf_consolidado_sanitiza_caracteres(self) -> None:
        nombre = core_pdf.nombre_pdf_consolidado(
            "FCR 123/2026",
            'PEREZ c/ ESTADO: "AMPARO"? *urgente*',
        )
        assert nombre == "FCR 123-2026 - PEREZ c ESTADO AMPARO urgente_consolidado.pdf"
        assert "/" not in nombre
        assert core_pdf.nombre_pdf_consolidado("FCR 1/2026") == (
            "FCR 1-2026_consolidado.pdf"
        )


class TestServiciosConsolidacionPJN:
    def test_obtener_o_descargar_comprime_y_guarda_timestamp(
        self,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        _crear_sesion_pjn()
        exp = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=10,
            clave="FCR 10/2026",
            caratula="DEMO",
        )
        act = ActuacionPJN.objects.create(
            expediente=exp,
            pjn_id=100,
            tiene_documento=True,
        )
        pdf_bytes = _crear_pdf_con_ancho(paginas=2)
        cliente = MagicMock()
        cliente.descargar_pdf_actuacion.return_value = (pdf_bytes, "doc.pdf", 4)

        with (
            patch(
                "foros.pjn.services.crear_cliente_desde_sesion",
                return_value=cliente,
            ),
            patch(
                "foros.pjn.services.comprimir_pdf",
                return_value=pdf_bytes,
            ) as mock_comp,
        ):
            act_guardada, _ = services.obtener_o_descargar_pdf_actuacion(act)
            assert act_guardada.pdf_descargado_en is not None
            mock_comp.assert_called_once_with(pdf_bytes)

            # Segunda llamada reutiliza caché y no invoca red ni compresión.
            services.obtener_o_descargar_pdf_actuacion(act_guardada)
            assert cliente.descargar_pdf_actuacion.call_count == 1
            assert mock_comp.call_count == 1

    def test_consolidar_orden_cronologico_parcial_y_reemplazo_fisico(
        self,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        exp = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=20,
            clave="FCR 20/2026",
            caratula="ACTOR c/ DEMANDADO",
        )
        base = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
        _crear_actuacion_con_pdf(
            exp,
            2,
            fecha=base + timedelta(days=5),
            ancho=_ANCHO_SEGUNDA,
        )
        _crear_actuacion_con_pdf(exp, 1, fecha=base, ancho=_ANCHO_PRIMERA)
        ActuacionPJN.objects.create(
            expediente=exp,
            pjn_id=3,
            fecha_actuacion=base + timedelta(days=10),
            tiene_documento=True,
        )

        with patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b):
            doc = services.consolidar_expediente_pjn(exp)

        assert doc is not None
        assert doc.es_parcial is True
        assert doc.cantidad_documentos == _DOS
        assert doc.total_documentos_expediente == _TRES
        assert doc.nombre_original == (
            "FCR 20-2026 - ACTOR c DEMANDADO_consolidado.pdf"
        )

        with doc.archivo.open("rb") as fh:
            reader = PdfReader(BytesIO(fh.read()))
        assert len(reader.pages) == _DOS
        assert int(reader.pages[0].mediabox.width) == _ANCHO_PRIMERA
        assert int(reader.pages[1].mediabox.width) == _ANCHO_SEGUNDA

        # Sin cambios no se regenera.
        assert services.consolidacion_necesaria(exp) is False
        archivo_anterior = doc.archivo.name
        storage = doc.archivo.storage

        # Al agregar el tercer PDF se regenera, deja de ser parcial y borra el previo.
        _crear_actuacion_con_pdf(
            exp,
            4,
            fecha=base + timedelta(days=20),
            ancho=_ANCHO_TERCERA,
            descargado_en=timezone.now() + timedelta(seconds=5),
        )
        # Ahora son 4 docs con tiene_documento=True, 3 cacheados -> sigue parcial
        assert services.consolidacion_necesaria(exp) is True
        with patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b):
            doc_nuevo = services.consolidar_expediente_pjn(exp)

        assert doc_nuevo is not None
        assert doc_nuevo.cantidad_documentos == _TRES
        assert doc_nuevo.archivo.name != archivo_anterior
        assert not storage.exists(archivo_anterior)

    def test_descargar_pdfs_rate_limit_consolida_parcial_y_propaga_expiracion(
        self,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        _crear_sesion_pjn()
        exp = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=30,
            clave="FCR 30/2026",
            caratula="LIMIT TEST",
        )
        base = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
        act_cacheada = _crear_actuacion_con_pdf(
            exp,
            4,
            fecha=base + timedelta(days=3),
            ancho=_ANCHO_PRIMERA,
        )
        ActuacionPJN.objects.create(
            expediente=exp,
            pjn_id=2,
            fecha_actuacion=base + timedelta(days=1),
            tiene_documento=True,
        )
        ActuacionPJN.objects.create(
            expediente=exp,
            pjn_id=3,
            fecha_actuacion=base + timedelta(days=2),
            tiene_documento=True,
        )

        cliente = MagicMock()
        cliente.descargar_pdf_actuacion.side_effect = [
            (_crear_pdf_con_ancho(ancho=_ANCHO_SEGUNDA), "a3.pdf", 1),
            RateLimitPJN("429"),
        ]

        with (
            patch(
                "foros.pjn.services.crear_cliente_desde_sesion",
                return_value=cliente,
            ),
            patch("foros.pjn.services.comprimir_pdf", side_effect=lambda b: b),
            patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b),
        ):
            res = services.descargar_pdfs_de_expediente(CUIT, exp, pausa_segundos=0)

        assert res["descargados"] == 1
        assert res["omitidos"] == 1
        assert res["limitado"] is True
        assert res["consolidado"] is True
        assert res["es_parcial"] is True
        act_cacheada.refresh_from_db()
        assert act_cacheada.pdf_cacheado

        # Ahora simulamos sesión expirada: debe propagarse sin silenciar.
        cliente.descargar_pdf_actuacion.side_effect = SesionPJNExpirada("venció")
        with (
            patch(
                "foros.pjn.services.crear_cliente_desde_sesion",
                return_value=cliente,
            ),
            pytest.raises(SesionPJNExpirada),
        ):
            services.descargar_pdfs_de_expediente(CUIT, exp, pausa_segundos=0)

    def test_sincronizacion_individual_preserva_cache_y_sincroniza_todos(
        self,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        _crear_sesion_pjn()
        exp1 = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=40,
            clave="FCR 40/2026",
            caratula="EXP UNO",
        )
        exp2 = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=41,
            clave="FCR 41/2026",
            caratula="EXP DOS",
        )
        base = datetime(2026, 7, 1, 9, 0, tzinfo=UTC)
        act_cacheada = _crear_actuacion_con_pdf(
            exp1,
            1,
            fecha=base,
            ancho=_ANCHO_PRIMERA,
        )
        _crear_actuacion_con_pdf(exp2, 10, fecha=base, ancho=_ANCHO_SEGUNDA)

        cliente = MagicMock()
        cliente.listar_actuaciones.return_value = [
            {
                "id": 1,
                "fechaActuacion": "2026-07-01T09:00:00Z",
                "tipoActuacion": {"descripcion": "FIRMA"},
                "detalle": "VIEJA",
                "tieneDocumento": True,
                "isActual": True,
            },
            {
                "id": 2,
                "fechaActuacion": "2026-07-02T09:00:00Z",
                "tipoActuacion": {"descripcion": "FIRMA"},
                "detalle": "NUEVA",
                "tieneDocumento": True,
                "isActual": True,
            },
        ]
        # Remaining=0 tras bajar la nueva en exp1: exp2 igual se consolida.
        cliente.descargar_pdf_actuacion.return_value = (
            _crear_pdf_con_ancho(ancho=_ANCHO_TERCERA),
            "nueva.pdf",
            0,
        )

        with (
            patch(
                "foros.pjn.services.crear_cliente_desde_sesion",
                return_value=cliente,
            ),
            patch("foros.pjn.services.comprimir_pdf", side_effect=lambda b: b),
            patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b),
        ):
            msg_ind = services.ejecutar_sincronizacion_individual_pjn(
                CUIT,
                exp1.pk,
                pausa_segundos=0,
            )

        assert "FCR 40/2026" in msg_ind
        assert "límite temporal" in msg_ind
        assert act_cacheada.archivo_pdf.storage.exists(act_cacheada.archivo_pdf.name)
        assert cliente.descargar_pdf_actuacion.call_count == 1
        assert DocumentoConsolidadoPJN.objects.filter(expediente=exp1).exists()

        # En sincronización masiva, aunque exp1 dé RateLimit, exp2 se consolida.
        ActuacionPJN.objects.create(
            expediente=exp1,
            pjn_id=3,
            fecha_actuacion=base + timedelta(days=5),
            tiene_documento=True,
        )
        cliente.descargar_pdf_actuacion.side_effect = RateLimitPJN("429")
        with (
            patch(
                "foros.pjn.services.crear_cliente_desde_sesion",
                return_value=cliente,
            ),
            patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b),
        ):
            msg_todos = services.ejecutar_sincronizacion_documentos_pjn(
                CUIT,
                pausa_segundos=0,
            )

        assert "límite temporal" in msg_todos
        assert DocumentoConsolidadoPJN.objects.filter(expediente=exp2).exists()

    def test_sincronizacion_documentos_masiva_sincroniza_actuaciones_vacias(
        self,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        _crear_sesion_pjn()
        exp1 = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=50,
            clave="FCR 50/2026",
            caratula="SIN ACTS UNO",
        )
        exp2 = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=51,
            clave="FCR 51/2026",
            caratula="SIN ACTS DOS",
        )
        cliente = MagicMock()
        cliente.listar_actuaciones.side_effect = [
            [
                {
                    "id": 501,
                    "fechaActuacion": "2026-07-01T09:00:00Z",
                    "tipoActuacion": {"descripcion": "FIRMA"},
                    "detalle": "UNO",
                    "tieneDocumento": True,
                    "isActual": True,
                },
            ],
            [
                {
                    "id": 511,
                    "fechaActuacion": "2026-07-02T09:00:00Z",
                    "tipoActuacion": {"descripcion": "FIRMA"},
                    "detalle": "DOS",
                    "tieneDocumento": True,
                    "isActual": True,
                },
            ],
        ]
        cliente.descargar_pdf_actuacion.side_effect = [
            (_crear_pdf_con_ancho(ancho=_ANCHO_PRIMERA), "u1.pdf", 4),
            (_crear_pdf_con_ancho(ancho=_ANCHO_SEGUNDA), "u2.pdf", 3),
        ]
        mensajes_progreso: list[str] = []

        with (
            patch(
                "foros.pjn.services.crear_cliente_desde_sesion",
                return_value=cliente,
            ),
            patch("foros.pjn.services.comprimir_pdf", side_effect=lambda b: b),
            patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b),
        ):
            res = services.ejecutar_sincronizacion_documentos_pjn(
                CUIT,
                pausa_segundos=0,
                al_progresar=mensajes_progreso.append,
            )

        assert "Actuaciones nuevas: 2." in res
        assert "PDFs descargados: 2." in res
        assert "Expedientes consolidados: 2." in res
        assert DocumentoConsolidadoPJN.objects.filter(expediente=exp1).exists()
        assert DocumentoConsolidadoPJN.objects.filter(expediente=exp2).exists()
        assert any(
            "(1/2)" in m and "actualizando actuaciones" in m for m in mensajes_progreso
        )
        assert any(
            "(2/2)" in m and "descargando PDF 1/1" in m for m in mensajes_progreso
        )


class TestGestorTareasPJN:
    def test_ciclo_completo_y_sesion_expirada(self) -> None:
        fase = "descargar_documentos"
        gestor_tareas.resetear_id_tarea(CUIT, fase)
        assert gestor_tareas.obtener_estado_tarea(None, CUIT, fase)["estado"] == "IDLE"

        gestor_tareas.registrar_tarea_iniciada(CUIT, fase, "task-1")
        assert gestor_tareas.obtener_id_tarea(CUIT, fase) == "task-1"

        mock_res = MagicMock()
        mock_res.state = "PENDING"
        mock_res.result = None
        with patch("foros.pjn.gestor_tareas.AsyncResult", return_value=mock_res):
            estado = gestor_tareas.obtener_estado_tarea("task-1", CUIT, fase)
        assert estado["estado"] == "PENDING"
        assert estado["resultado"] == "En cola..."

        mock_res.state = "PROGRESS"
        mock_res.result = {"mensaje": "Procesando (1/3)..."}
        with patch("foros.pjn.gestor_tareas.AsyncResult", return_value=mock_res):
            estado_prog = gestor_tareas.obtener_estado_tarea("task-1", CUIT, fase)
        assert estado_prog["estado"] == "PROGRESS"
        assert estado_prog["resultado"] == "Procesando (1/3)..."
        assert gestor_tareas.obtener_id_tarea(CUIT, fase) == "task-1"

        mock_res.state = "SUCCESS"
        mock_res.result = {
            "descargados": 2,
            "consolidado": True,
            "es_parcial": True,
            "limitado": True,
        }
        with patch("foros.pjn.gestor_tareas.AsyncResult", return_value=mock_res):
            estado_ok = gestor_tareas.obtener_estado_tarea("task-1", CUIT, fase)
        assert estado_ok["recargar"] is True
        assert "Consolidado parcial generado" in estado_ok["resultado"]
        assert gestor_tareas.obtener_id_tarea(CUIT, fase) is None

        gestor_tareas.registrar_tarea_iniciada(CUIT, fase, "task-2")
        mock_res.state = "FAILURE"
        mock_res.result = SesionPJNExpirada("expirada")
        with patch("foros.pjn.gestor_tareas.AsyncResult", return_value=mock_res):
            estado_exp = gestor_tareas.obtener_estado_tarea("task-2", CUIT, fase)
        assert estado_exp["sesion_expirada"] is True
        assert "[SESION_PJN_EXPIRADA]" not in estado_exp["resultado"]

        gestor_tareas.registrar_tarea_iniciada(CUIT, fase, "task-3")
        with patch("foros.pjn.gestor_tareas.AsyncResult", return_value=mock_res):
            assert gestor_tareas.cancelar_tarea(CUIT, fase) is True
        mock_res.revoke.assert_called_with(terminate=False)
        assert gestor_tareas.obtener_id_tarea(CUIT, fase) is None


class TestVistasYPermisosConsolidadosPJN:
    def test_permisos_descarga_consolidado_y_causa_detalle(
        self,
        client,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        _crear_sesion_pjn()

        estudio_a = EstudioFactory(slug="est-pjn-a")
        estudio_b = EstudioFactory(slug="est-pjn-b")
        abogado_a = UserFactory(
            estudio=estudio_a,
            rol=estudio_a.roles.get(nombre=ROL_ABOGADO),
        )
        abogado_b = UserFactory(
            estudio=estudio_b,
            rol=estudio_b.roles.get(nombre=ROL_ABOGADO),
        )
        contacto_cli = Contacto.objects.create(
            estudio=estudio_a,
            tipo=TipoContacto.CLIENTE,
            nombre="Cliente PJN PDF",
        )
        cliente_user = UserFactory(
            estudio=estudio_a,
            tipo=TipoUsuario.CLIENTE,
            contacto=contacto_cli,
            rol=estudio_a.roles.get(nombre=ROL_CLIENTE),
        )
        rol_cli, _ = RolContacto.objects.get_or_create(
            nombre="Cliente",
            defaults={"tipo_contacto": TipoContacto.CLIENTE},
        )
        sistema_pjn = obtener_sistema(CODIGO_PJN, nombre=NOMBRE_PJN)
        CuentaExterna.objects.create(
            usuario=abogado_a,
            sistema=sistema_pjn,
            identificador=CUIT,
        )

        exp = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=700,
            clave="FCR 700/2026",
            caratula="PERMISOS PDF",
        )
        _crear_actuacion_con_pdf(
            exp,
            701,
            fecha=datetime(2026, 8, 1, 10, 0, tzinfo=UTC),
        )
        with patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b):
            doc = services.consolidar_expediente_pjn(exp)
        assert doc is not None

        causa = Causa.objects.get(sistema=sistema_pjn, referencia_externa="700")
        CausaContacto.objects.create(
            causa=causa,
            contacto=contacto_cli,
            rol=rol_cli,
            autorizado_portal=True,
            autorizado_por=abogado_a,
        )

        url_doc = reverse("pjn:descargar_consolidado", args=[doc.pk])
        url_exp = reverse("pjn:descargar_consolidado_por_expediente", args=[exp.pk])

        # Anónimo sin sesión PJN -> 403
        assert client.get(url_doc).status_code == HTTPStatus.FORBIDDEN
        assert client.get(url_exp).status_code == HTTPStatus.FORBIDDEN

        # Abogado de otro estudio -> 403
        client.force_login(abogado_b)
        assert client.get(url_doc).status_code == HTTPStatus.FORBIDDEN

        # Cliente autorizado -> 403 en descarga y NO ve link en causa_detalle
        client.force_login(cliente_user)
        assert client.get(url_doc).status_code == HTTPStatus.FORBIDDEN
        html_cli = client.get(reverse("core:causa_detalle", args=[causa.pk])).content
        assert url_doc.encode() not in html_cli

        # Abogado dueño -> 200 PDF y SÍ ve link en causa_detalle
        client.force_login(abogado_a)
        resp_abog = client.get(url_doc)
        assert resp_abog.status_code == HTTPStatus.OK
        assert resp_abog["Content-Type"] == "application/pdf"
        html_abog = client.get(reverse("core:causa_detalle", args=[causa.pk])).content
        assert url_doc.encode() in html_abog

        # Sesión PJN dueña sin usuario Django -> 200 PDF
        client.logout()
        sesion = client.session
        sesion["pjn_cuit"] = CUIT
        sesion.save()
        resp_pjn = client.get(url_exp)
        assert resp_pjn.status_code == HTTPStatus.OK
        assert resp_pjn["Content-Type"] == "application/pdf"

    def test_endpoints_htmx_consolidar_y_exportar_csv(
        self,
        client,
        settings,
        tmp_path,
    ) -> None:
        settings.MEDIA_ROOT = str(tmp_path)
        _crear_sesion_pjn()
        exp = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=800,
            clave="FCR 800/2026",
            caratula="HTMX EXP",
            situacion="EN LETRA",
        )
        _crear_actuacion_con_pdf(
            exp,
            801,
            fecha=datetime(2026, 8, 2, 10, 0, tzinfo=UTC),
        )
        sesion = client.session
        sesion["pjn_cuit"] = CUIT
        sesion.save()

        # Consolidar local síncrono
        with patch("foros.core.pdf.comprimir_pdf", side_effect=lambda b: b):
            resp_cons = client.post(reverse("pjn:consolidar_expediente", args=[exp.pk]))
        assert resp_cons.status_code == HTTPStatus.FOUND
        assert DocumentoConsolidadoPJN.objects.filter(expediente=exp).exists()

        # Fragmento PDFs
        resp_pdfs = client.get(reverse("pjn:fragmento_pdfs"))
        assert resp_pdfs.status_code == HTTPStatus.OK
        assert "FCR 800-2026 - HTMX EXP_consolidado.pdf" in resp_pdfs.content.decode()

        # Descarga masiva e individual vía HTMX
        with (
            patch(
                "foros.pjn.views.descargar_documentos_todos_pjn_task.delay",
            ) as mock_todos,
            patch(
                "foros.pjn.views.sincronizacion_individual_pjn_task.delay",
            ) as mock_ind,
        ):
            mock_todos.return_value = Mock(id="tid-todos")
            mock_ind.return_value = Mock(id="tid-ind")

            r_todos = client.post(
                reverse("pjn:descargar_documentos_todos"),
                HTTP_HX_REQUEST="true",
            )
            assert r_todos.status_code == HTTPStatus.OK
            assert r_todos["HX-Trigger"] == "actualizar_estado_fase_documentos"

            r_ind = client.post(
                reverse("pjn:iniciar_descarga_individual"),
                {"expediente_seleccionado": str(exp.pk)},
                HTTP_HX_REQUEST="true",
            )
            assert r_ind.status_code == HTTPStatus.OK
            assert r_ind["HX-Trigger"] == "actualizar_estado_fase_individual"

        # fragmento_estado: completado -> HX-Trigger actualizar_listas
        with patch(
            "foros.pjn.views.gestor_tareas.obtener_estado_tarea",
            return_value={
                "estado": "SUCCESS",
                "resultado": "OK",
                "recargar": True,
            },
        ):
            r_est = client.get(
                reverse("pjn:fragmento_estado", args=["fase_documentos"]),
            )
            assert r_est.status_code == HTTPStatus.OK
            assert r_est["HX-Trigger"] == "actualizar_listas"

        # fragmento_estado: sesión expirada -> HX-Redirect a login
        with patch(
            "foros.pjn.views.gestor_tareas.obtener_estado_tarea",
            return_value={
                "estado": "FAILURE",
                "resultado": "Sesión expirada",
                "sesion_expirada": True,
            },
        ):
            r_exp = client.get(
                reverse("pjn:fragmento_estado", args=["fase_documentos"]),
            )
            assert r_exp["HX-Redirect"] == reverse("pjn:login")
            assert "pjn_cuit" not in client.session

        # Restauramos sesión y probamos exportación CSV
        sesion = client.session
        sesion["pjn_cuit"] = CUIT
        sesion.save()
        r_csv = client.get(reverse("pjn:exportar_expedientes_csv"))
        assert r_csv.status_code == HTTPStatus.OK
        assert r_csv["Content-Type"].startswith("text/csv")
        contenido_csv = r_csv.content.decode("utf-8-sig")
        assert "FCR 800/2026" in contenido_csv
        assert "HTMX EXP" in contenido_csv

    def test_pestanas_novedades_filtros_y_sincronizar_expediente_htmx(
        self,
        client,
    ) -> None:
        _crear_sesion_pjn()
        exp = ExpedientePJN.objects.create(
            cuit_usuario=CUIT,
            pjn_id=910,
            clave="FCR 910/2026",
            caratula="EXP TABS",
        )
        NovedadPJN.objects.create(
            cuit_usuario=CUIT,
            expediente=exp,
            tipo=NovedadPJN.Tipo.EXPEDIENTE_NUEVO,
            detalle="Nuevo expediente detectado",
            vista=False,
        )
        sesion = client.session
        sesion["pjn_cuit"] = CUIT
        sesion.save()

        # Pestaña Expedientes sin filtro muestra el expediente y badge de novedad.
        r_idx = client.get(reverse("pjn:indice"))
        assert r_idx.status_code == HTTPStatus.OK
        html_idx = r_idx.content.decode()
        assert "FCR 910/2026" in html_idx
        assert "1 sin ver" in html_idx
        assert "Sincronización y PDFs" in html_idx

        # Filtro sin coincidencias diferencia el estado vacío.
        r_filtro = client.get(reverse("pjn:indice"), {"q": "INEXISTENTE"})
        assert r_filtro.status_code == HTTPStatus.OK
        html_filtro = r_filtro.content.decode()
        assert "Ningún expediente coincide con el filtro aplicado." in html_filtro
        assert "Todavía no hay expedientes sincronizados" not in html_filtro

        # Pestaña Sincronización y PDFs.
        r_sync = client.get(reverse("pjn:sincronizar"))
        assert r_sync.status_code == HTTPStatus.OK
        assert "1. Sincronización de Expedientes" in r_sync.content.decode()
        assert "3. Descarga de Documentos (PDF)" in r_sync.content.decode()

        # Pestaña Novedades y limpiar novedades.
        r_nov = client.get(reverse("pjn:novedades"))
        assert r_nov.status_code == HTTPStatus.OK
        assert "Nuevo expediente detectado" in r_nov.content.decode()

        r_limp = client.post(reverse("pjn:limpiar_novedades"))
        assert r_limp.status_code == HTTPStatus.FOUND
        assert r_limp.url == reverse("pjn:novedades")
        assert not NovedadPJN.objects.filter(cuit_usuario=CUIT).exists()

        # Detalle expediente y sincronizar_expediente vía HTMX.
        gestor_tareas.resetear_id_tarea(CUIT, "sincronizacion_individual")
        r_det = client.get(reverse("pjn:expediente_detalle", args=[exp.pk]))
        assert r_det.status_code == HTTPStatus.OK
        assert "data-recargar-en-actualizar-listas" in r_det.content.decode()

        with patch(
            "foros.pjn.views.sincronizar_actuaciones_pjn_task.delay",
            return_value=Mock(id="tid-exp-1"),
        ):
            r_sx = client.post(
                reverse("pjn:sincronizar_expediente", args=[exp.pk]),
                HTTP_HX_REQUEST="true",
            )
        assert r_sx.status_code == HTTPStatus.OK
        assert r_sx["HX-Trigger"] == "actualizar_estado_fase_individual"
