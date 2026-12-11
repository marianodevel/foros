"""Pruebas de la interfaz de escritorio de SIPED."""

from __future__ import annotations

from datetime import date
from datetime import datetime
from http import HTTPStatus
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone

from foros.siped.models import DocumentoAdjunto
from foros.siped.models import Expediente
from foros.siped.models import Movimiento
from foros.siped.models import NovedadSIPED

pytestmark = pytest.mark.django_db


@pytest.fixture
def cliente(client, db):
    session = client.session
    session["siped_cookies"] = {"PHPSESSID": "cookie"}
    session["siped_username"] = "abogado"
    session.save()
    return client


@pytest.fixture
def expediente():
    return Expediente.objects.create(
        usuario_asignado="abogado",
        numero_expediente="123/2024",
        caratula="PEREZ C GOMEZ",
        fecha_ult_mov=date(2024, 2, 1),
    )


@pytest.fixture
def novedad(expediente):
    return NovedadSIPED.objects.create(
        usuario_asignado="abogado",
        expediente=expediente,
        tipo=NovedadSIPED.Tipo.MOVIMIENTOS_NUEVOS,
        procesada=True,
        cantidad_movimientos=1,
    )


@pytest.fixture
def movimiento(novedad):
    return Movimiento.objects.create(
        expediente=novedad.expediente,
        novedad=novedad,
        codigo_escrito="PE1234567-2024",
        descripcion="TEXTO NUEVO DEL MOVIMIENTO",
        fecha_presentacion=datetime(
            2024,
            2,
            2,
            10,
            0,
            tzinfo=timezone.get_current_timezone(),
        ),
        tipo="ESCRITO",
        estado="PUBLICADO",
        generado_por="ABOGADO",
    )


class TestNavegacion:
    def test_indice_muestra_las_tres_pestanas(self, cliente) -> None:
        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            respuesta = cliente.get(reverse("siped:indice"))

        contenido = respuesta.content.decode()
        assert reverse("siped:indice") in contenido
        assert reverse("siped:dashboard") in contenido
        assert reverse("siped:sincronizar") in contenido
        assert "Novedades" in contenido
        assert "Expedientes" in contenido
        assert "Sincronización" in contenido

    def test_sincronizar_renderiza_las_herramientas(self, cliente) -> None:
        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            respuesta = cliente.get(reverse("siped:sincronizar"))

        assert respuesta.status_code == HTTPStatus.OK
        assert "Sincronización de Expedientes" in respuesta.content.decode()
        assert respuesta.context["tab_activa"] == "sincronizacion"

    def test_dashboard_es_la_pestana_de_expedientes(self, cliente) -> None:
        respuesta = cliente.get(reverse("siped:dashboard"))

        assert respuesta.status_code == HTTPStatus.OK
        assert respuesta.context["tab_activa"] == "expedientes"


class TestDetalleNovedad:
    def test_indice_expande_el_movimiento_en_linea(
        self,
        cliente,
        novedad,
        movimiento,
    ) -> None:
        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            respuesta = cliente.get(reverse("siped:indice"))

        contenido = respuesta.content.decode()
        assert f'<details id="detalle-novedad-{novedad.pk}"' in contenido
        assert movimiento.descripcion in contenido
        assert 'class="ms-2 fw-semibold text-decoration-none"' not in contenido

    def test_indice_incluye_el_auto_refresco(self, cliente, novedad) -> None:
        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            respuesta = cliente.get(reverse("siped:indice"))

        assert reverse("siped:fragmento_novedades") in respuesta.content.decode()
        assert "novedades_token" in respuesta.context


class TestAgrupacionNovedades:
    def test_dos_novedades_del_mismo_expediente_generan_una_tarjeta(
        self,
        cliente,
        novedad,
        movimiento,
    ) -> None:
        segunda = NovedadSIPED.objects.create(
            usuario_asignado="abogado",
            expediente=novedad.expediente,
            tipo=NovedadSIPED.Tipo.MOVIMIENTOS_NUEVOS,
            procesada=True,
            cantidad_movimientos=1,
            detalle="1 movimientos nuevos",
        )
        segundo_movimiento = Movimiento.objects.create(
            expediente=novedad.expediente,
            novedad=segunda,
            codigo_escrito="PE7654321-2024",
            descripcion="SEGUNDO MOVIMIENTO DEL EXPEDIENTE",
            fecha_presentacion=timezone.now(),
            tipo="ESCRITO",
            estado="PUBLICADO",
            generado_por="ABOGADO",
        )

        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            respuesta = cliente.get(reverse("siped:indice"))

        contenido = respuesta.content.decode()
        assert len(respuesta.context["novedades"]) == 1
        assert respuesta.context["total_novedades"] == 1
        assert contenido.count('id="detalle-novedad-') == 1
        assert movimiento.descripcion in contenido
        assert segundo_movimiento.descripcion in contenido
        assert "2 movimientos nuevos" in contenido

    def test_una_novedad_nueva_del_mismo_expediente_actualiza_el_token(
        self,
        cliente,
        novedad,
    ) -> None:
        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            indice = cliente.get(reverse("siped:indice"))

        NovedadSIPED.objects.create(
            usuario_asignado="abogado",
            expediente=novedad.expediente,
            tipo=NovedadSIPED.Tipo.MOVIMIENTOS_NUEVOS,
            procesada=True,
            cantidad_movimientos=1,
        )

        respuesta = cliente.get(
            reverse("siped:fragmento_novedades"),
            {"token": indice.context["novedades_token"]},
        )

        assert respuesta.status_code == HTTPStatus.NO_CONTENT
        assert respuesta["HX-Refresh"] == "true"


class TestAutoRefrescoNovedades:
    def test_sin_cambios_no_recarga(self, cliente, novedad) -> None:
        with patch("foros.siped.views._sesion_remota_valida", return_value=True):
            indice = cliente.get(reverse("siped:indice"))

        respuesta = cliente.get(
            reverse("siped:fragmento_novedades"),
            {"token": indice.context["novedades_token"]},
        )

        assert respuesta.status_code == HTTPStatus.NO_CONTENT
        assert "HX-Refresh" not in respuesta

    def test_con_cambios_recarga(self, cliente, novedad) -> None:
        respuesta = cliente.get(
            reverse("siped:fragmento_novedades"),
            {"token": "token-viejo"},
        )

        assert respuesta.status_code == HTTPStatus.NO_CONTENT
        assert respuesta["HX-Refresh"] == "true"


class TestOrdenExpedientes:
    def test_dashboard_ordena_por_fecha_ult_mov(self, cliente) -> None:
        Expediente.objects.create(
            usuario_asignado="abogado",
            numero_expediente="viejo",
            caratula="VIEJO",
            fecha_ult_mov=date(2024, 1, 1),
        )
        Expediente.objects.create(
            usuario_asignado="abogado",
            numero_expediente="nuevo",
            caratula="NUEVO",
            fecha_ult_mov=date(2024, 3, 1),
        )
        Expediente.objects.create(
            usuario_asignado="abogado",
            numero_expediente="sin-fecha",
            caratula="SIN FECHA",
            fecha_ult_mov=None,
        )

        respuesta = cliente.get(reverse("siped:dashboard"))
        numeros = [exp.numero_expediente for exp in respuesta.context["expedientes"]]

        assert numeros == ["nuevo", "viejo", "sin-fecha"]

    def test_dashboard_abre_el_expediente_indicado(
        self,
        cliente,
        expediente,
    ) -> None:
        respuesta = cliente.get(
            reverse("siped:dashboard"),
            {"expediente": expediente.pk},
        )

        assert respuesta.context["expediente_abierto"] == expediente.pk


class TestEstandaresWebModernos:
    def test_base_y_siped_protegen_subrecursos_cdn_sin_duplicados(
        self,
        cliente,
    ) -> None:
        respuesta = cliente.get(reverse("siped:indice"))
        contenido = respuesta.content.decode()

        assert respuesta.status_code == HTTPStatus.OK
        assert (
            'meta name="referrer" content="strict-origin-when-cross-origin"'
            in contenido
        )
        assert "bootstrap@5.3.2/dist/css/bootstrap.min.css" in contenido
        assert contenido.count("bootstrap.min.css") == 1
        assert "siped/css/styles.css" not in contenido
        assert (
            'integrity="sha384-T3c6CoIi6uLrA9TneNEoa7RxnatzjcDSCmG1MXxSR1GAsXEV/'
            'Dwwykc2MPK8M2HN"' in contenido
        )
        assert (
            'integrity="sha384-XGjxtQfXaH2tnPFa9x+ruJTuLE3Aa6LhHSWRr1XeTyhezb4abCG4'
            'ccI5AkVDxqC+"' in contenido
        )
        assert (
            'integrity="sha384-D1Kt99CQMDuVetoL1lrYwg5t+9QdHe7NLX/SoJYkXDFfX37iInKR'
            'y5xLSi8nO7UC"' in contenido
        )
        assert 'referrerpolicy="no-referrer"' in contenido
        assert 'crossorigin="anonymous"' in contenido

    def test_landmarks_navegacion_y_dialogo_en_escritorio(
        self,
        cliente,
        novedad,
    ) -> None:
        respuesta = cliente.get(reverse("siped:indice"))
        contenido = respuesta.content.decode()

        assert '<main class="container" id="contenido-principal">' in contenido
        assert 'href="#contenido-principal"' in contenido
        assert 'aria-label="Secciones de SIPED"' in contenido
        assert 'aria-current="page"' in contenido
        assert '<dialog id="siped-confirm-dialog"' in contenido
        assert "onsubmit=" not in contenido
        assert "onclick=" not in contenido

    def test_sincronizar_usa_search_y_etiquetas_asociadas(self, cliente) -> None:
        respuesta = cliente.get(reverse("siped:sincronizar"))
        contenido = respuesta.content.decode()

        assert respuesta.status_code == HTTPStatus.OK
        assert "<search>" in contenido
        assert 'for="id_nro_expediente"' in contenido
        assert 'for="id_localidad"' in contenido
        assert 'for="select_csv_individual"' in contenido
        assert "onclick=" not in contenido

    def test_login_escritorio_incluye_autofill_y_errores_accesibles(
        self,
        client,
    ) -> None:
        respuesta_get = client.get(reverse("siped:login"))
        contenido_get = respuesta_get.content.decode()

        assert respuesta_get.status_code == HTTPStatus.OK
        assert 'autocomplete="username"' in contenido_get
        assert 'autocomplete="current-password"' in contenido_get
        assert 'id="revelar-password-desktop"' in contenido_get

        respuesta_post = client.post(reverse("siped:login"), {})
        contenido_post = respuesta_post.content.decode()
        assert 'aria-invalid="true"' in contenido_post
        assert 'aria-describedby="error-username"' in contenido_post

    def test_home_no_carga_htmx(self, client) -> None:
        respuesta = client.get(reverse("home"))
        contenido = respuesta.content.decode()

        assert respuesta.status_code == HTTPStatus.OK
        assert "htmx.org" not in contenido
        assert '<h2 class="card-title h5">' in contenido


class TestBuscadorDescargaIndividual:
    def test_tarjeta_descarga_pdf_renderiza_combobox_y_metadatos(
        self,
        cliente,
    ) -> None:
        Expediente.objects.create(
            usuario_asignado="abogado",
            numero_expediente="456/2024",
            caratula="GARCIA C LOPEZ S/ DAÑOS",
            dependencia="JUZGADO CIVIL 1",
            fecha_ult_mov=date(2024, 5, 14),
            origen="PRIVADO",
        )

        respuesta = cliente.get(reverse("siped:sincronizar"))
        contenido = respuesta.content.decode()

        assert respuesta.status_code == HTTPStatus.OK
        assert 'data-buscador-expediente="id_expediente_seleccionado"' in contenido
        assert 'id="buscar-expediente-pdf"' in contenido
        assert 'for="buscar-expediente-pdf"' in contenido
        assert 'role="combobox"' in contenido
        assert 'role="listbox"' in contenido
        assert 'data-numero="456/2024"' in contenido
        assert 'data-caratula="GARCIA C LOPEZ S/ DAÑOS"' in contenido
        assert 'data-dependencia="JUZGADO CIVIL 1"' in contenido
        assert 'data-fecha="14/05/2024"' in contenido
        assert "onclick=" not in contenido

    def test_iniciar_descarga_unico_acepta_expediente_privado_del_usuario(
        self,
        cliente,
        expediente,
    ) -> None:
        with (
            patch("foros.siped.views._sesion_remota_valida", return_value=True),
            patch(
                "foros.siped.views.gestor_tareas.obtener_id_tarea",
                return_value=None,
            ),
            patch(
                "foros.siped.views.gestor_tareas.obtener_estado_tarea",
                return_value={"estado": "IDLE", "resultado": ""},
            ),
            patch("foros.siped.views.gestor_tareas.registrar_tarea_iniciada") as reg,
            patch(
                "foros.siped.views.sincronizacion_individual_task.delay",
            ) as tarea_delay,
        ):
            tarea_delay.return_value.id = "tarea-123"
            respuesta = cliente.post(
                reverse("siped:iniciar_descarga_unico"),
                {"expediente_seleccionado": expediente.numero_expediente},
            )

        assert respuesta.status_code == HTTPStatus.OK
        assert respuesta["HX-Trigger"] == "actualizar_estado_fase_unico"
        tarea_delay.assert_called_once_with(
            cookies={"PHPSESSID": "cookie"},
            nro_expediente=expediente.numero_expediente,
            username="abogado",
        )
        reg.assert_called_once_with("abogado", "sincronizacion_individual", "tarea-123")
        assert expediente.numero_expediente in respuesta.content.decode()

    @pytest.mark.parametrize(
        "valor_enviado",
        ["", "INEXISTENTE/2024", "PUB/2024", "OTRO/2024"],
    )
    def test_iniciar_descarga_unico_rechaza_expediente_invalido_o_ajeno(
        self,
        cliente,
        valor_enviado: str,
    ) -> None:
        Expediente.objects.create(
            usuario_asignado="abogado",
            numero_expediente="PUB/2024",
            caratula="PUBLICO",
            origen="PUBLICO",
        )
        Expediente.objects.create(
            usuario_asignado="otro_usuario",
            numero_expediente="OTRO/2024",
            caratula="AJENO",
            origen="PRIVADO",
        )

        with (
            patch("foros.siped.views._sesion_remota_valida", return_value=True),
            patch(
                "foros.siped.views.sincronizacion_individual_task.delay",
            ) as tarea_delay,
        ):
            respuesta = cliente.post(
                reverse("siped:iniciar_descarga_unico"),
                {"expediente_seleccionado": valor_enviado},
            )

        assert respuesta.status_code == HTTPStatus.OK
        tarea_delay.assert_not_called()
        assert "Debe seleccionar un expediente privado válido." in (
            respuesta.content.decode()
        )


class TestExportacionMovimientos:
    """Las exportaciones CSV deben seguir el orden cronológico del evento."""

    def _crear_movimientos_desordenados(self, expediente) -> None:
        zona = timezone.get_current_timezone()
        Movimiento.objects.create(
            expediente=expediente,
            descripcion="EVENTO MAS RECIENTE",
            fecha_publicacion=datetime(2024, 3, 1, 9, 0, tzinfo=zona),
        )
        Movimiento.objects.create(
            expediente=expediente,
            descripcion="EVENTO MAS ANTIGUO",
            fecha_presentacion=datetime(2024, 1, 1, 9, 0, tzinfo=zona),
        )

    def test_exportacion_individual_ordena_por_fecha_del_evento(
        self,
        cliente,
        expediente,
    ) -> None:
        self._crear_movimientos_desordenados(expediente)

        respuesta = cliente.get(
            reverse("siped:exportar_movimientos_individual"),
            {"exp": expediente.numero_expediente},
        )

        contenido = respuesta.content.decode()
        assert contenido.index("EVENTO MAS RECIENTE") < contenido.index(
            "EVENTO MAS ANTIGUO",
        )

    def test_exportacion_completa_ordena_por_fecha_del_evento(
        self,
        cliente,
        expediente,
    ) -> None:
        self._crear_movimientos_desordenados(expediente)

        respuesta = cliente.get(reverse("siped:exportar_movimientos_todos"))

        contenido = respuesta.content.decode()
        assert contenido.index("EVENTO MAS RECIENTE") < contenido.index(
            "EVENTO MAS ANTIGUO",
        )


class TestCargaPerezosaExpedientes:
    def test_dashboard_no_renderiza_los_movimientos(
        self,
        cliente,
        expediente,
        movimiento,
    ) -> None:
        respuesta = cliente.get(reverse("siped:dashboard"))
        contenido = respuesta.content.decode()

        assert movimiento.descripcion not in contenido
        assert (
            reverse("siped:fragmento_movimientos", args=[expediente.pk]) in contenido
        )
        assert 'hx-trigger="intersect once"' in contenido

    def test_fragmento_movimientos_renderiza_los_del_expediente(
        self,
        cliente,
        expediente,
        movimiento,
    ) -> None:
        respuesta = cliente.get(
            reverse("siped:fragmento_movimientos", args=[expediente.pk]),
        )

        assert respuesta.status_code == HTTPStatus.OK
        contenido = respuesta.content.decode()
        assert movimiento.descripcion in contenido
        assert movimiento.codigo_escrito in contenido

    def test_fragmento_movimientos_no_expone_expedientes_ajenos(
        self,
        cliente,
        expediente,
    ) -> None:
        ajeno = Expediente.objects.create(
            usuario_asignado="otro",
            numero_expediente="999/2024",
            caratula="AJENO",
        )

        respuesta = cliente.get(
            reverse("siped:fragmento_movimientos", args=[ajeno.pk]),
        )

        assert respuesta.status_code == HTTPStatus.NOT_FOUND

    def test_fragmento_movimientos_excluye_expedientes_publicos(
        self,
        cliente,
        expediente,
    ) -> None:
        publico = Expediente.objects.create(
            usuario_asignado="abogado",
            numero_expediente="888/2024",
            caratula="PUBLICO",
            origen="PUBLICO",
        )

        respuesta = cliente.get(
            reverse("siped:fragmento_movimientos", args=[publico.pk]),
        )

        assert respuesta.status_code == HTTPStatus.NOT_FOUND

    def test_fragmento_movimientos_exige_sesion_siped(
        self,
        client,
        expediente,
    ) -> None:
        respuesta = client.get(
            reverse("siped:fragmento_movimientos", args=[expediente.pk]),
        )

        assert respuesta.status_code == HTTPStatus.FOUND
        assert reverse("siped:login") in respuesta["Location"]


URL_INTRANET_ESCRITO = "https://intranet/ver_escrito_detexp.php?esc_ide=abc"


@pytest.fixture
def documento_escrito(movimiento):
    documento = DocumentoAdjunto(
        movimiento=movimiento,
        nombre_original="escrito.pdf",
    )
    documento.archivo.save("escrito.pdf", ContentFile(b"%PDF-1.4"))
    return documento


class TestAdjuntosMovimiento:
    def _fragmento(self, cliente, expediente) -> str:
        respuesta = cliente.get(
            reverse("siped:fragmento_movimientos", args=[expediente.pk]),
        )
        return respuesta.content.decode()

    def test_con_pdf_y_link_muestra_los_dos(
        self,
        cliente,
        expediente,
        movimiento,
        documento_escrito,
    ) -> None:
        movimiento.link_escrito = URL_INTRANET_ESCRITO
        movimiento.save(update_fields=["link_escrito"])

        contenido = self._fragmento(cliente, expediente)

        assert "escrito.pdf" in contenido
        assert URL_INTRANET_ESCRITO in contenido
        assert "Ver en la intranet" in contenido

    def test_sin_pdf_con_link_muestra_el_link(
        self,
        cliente,
        expediente,
        movimiento,
    ) -> None:
        movimiento.link_escrito = URL_INTRANET_ESCRITO
        movimiento.save(update_fields=["link_escrito"])

        contenido = self._fragmento(cliente, expediente)

        assert URL_INTRANET_ESCRITO in contenido
        assert "Ver en la intranet" in contenido
        assert "Sin adjuntos" not in contenido

    def test_sin_pdf_ni_link_enlaza_el_expediente(
        self,
        cliente,
        expediente,
        movimiento,
    ) -> None:
        expediente.link_detalle = "https://intranet/detalle/1"
        expediente.save(update_fields=["link_detalle"])

        contenido = self._fragmento(cliente, expediente)

        assert "https://intranet/detalle/1" in contenido
        assert "Ver expediente en la intranet" in contenido
        assert "Sin adjuntos" not in contenido

    def test_sin_adjuntos_ni_links_muestra_sin_adjuntos(
        self,
        cliente,
        expediente,
        movimiento,
    ) -> None:
        contenido = self._fragmento(cliente, expediente)

        assert "Sin adjuntos" in contenido

    def test_novedades_enlazan_el_expediente_sin_adjuntos(
        self,
        cliente,
        expediente,
        novedad,
        movimiento,
    ) -> None:
        expediente.link_detalle = "https://intranet/detalle/1"
        expediente.save(update_fields=["link_detalle"])

        contenido = cliente.get(reverse("siped:indice")).content.decode()

        assert "https://intranet/detalle/1" in contenido
        assert "Ver expediente en la intranet" in contenido
