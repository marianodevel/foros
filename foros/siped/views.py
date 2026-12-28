"""Controladores principales de la aplicación SIPED."""

import csv
import json
import logging
from dataclasses import dataclass
from datetime import timedelta
from functools import wraps
from pathlib import Path

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.staticfiles import finders
from django.db.models import Count
from django.db.models import F
from django.db.models import Max
from django.db.models import Prefetch
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.http import FileResponse
from django.http import Http404
from django.http import HttpResponse
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from foros.core.funciones import exigir_funcion_externa
from foros.core.funciones import requiere_funcion
from foros.core.funciones_catalogo import Funcion

from . import constants
from . import gestor_almacenamiento
from . import gestor_tareas
from . import parsers
from . import scraper_tasks
from . import session_manager
from .catalogos.dependencias import DEPENDENCIAS_POR_LOCALIDAD
from .cripto import cifrar_cookies
from .exceptions import SesionSIPEDExpirada
from .fechas import formatear_fecha_hora_intranet
from .fechas import formatear_fecha_intranet
from .forms import BusquedaAvanzadaForm
from .forms import DescargaPublicaForm
from .forms import LoginForm
from .forms import SincronizacionIndividualForm
from .models import DocumentoAdjunto
from .models import Expediente
from .models import Movimiento
from .models import NovedadSIPED
from .models import ReporteBusqueda
from .models import SesionSIPED
from .models import SuscripcionPush
from .push import desuscribir_push
from .push import enviar_push_test
from .push import suscribir_push
from .tasks import busqueda_avanzada_task
from .tasks import descarga_publica_task
from .tasks import sincronizacion_individual_task
from .tasks import sincronizacion_publica_task
from .tasks import sincronizar_documentos_task
from .tasks import sincronizar_expedientes_task
from .tasks import sincronizar_movimientos_task

logger = logging.getLogger(__name__)

# R1: mapa centralizado — evita repetir el mismo dict en cuatro funciones distintas
MAPA_FASES = {
    "fase_1": "sincronizar_expedientes",
    "fase_2": "sincronizar_movimientos",
    "fase_3": "sincronizar_documentos",
    "fase_unico": "sincronizacion_individual",
    "fase_publica": "sincronizacion_publica",
    "fase_busqueda_avanzada": "busqueda_avanzada",
    "fase_descarga_publica": "descarga_publica",
}

MAPA_TAREAS_CELERY = {
    "fase_1": sincronizar_expedientes_task,
    "fase_2": sincronizar_movimientos_task,
    "fase_3": sincronizar_documentos_task,
    "fase_publica": sincronizacion_publica_task,
}


def _login_destino(request) -> str:
    """Elige el login según la superficie desde la que llega la petición."""
    if request.path.startswith("/siped/m/"):
        return "siped:movel_login"
    return "siped:login"


def siped_login_required(view_func):
    """Decorador para restringir el acceso a usuarios sin sesión activa en SIPED."""

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        exigir_funcion_externa(
            request,
            Funcion.SIPED.value,
            request.session.get("siped_username"),
        )
        if (
            "siped_cookies" not in request.session
            or "siped_username" not in request.session
        ):
            messages.warning(
                request,
                "Por favor, inicia sesión para acceder a esta página.",
            )
            return redirect(_login_destino(request))
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def _guardar_sesion_siped(username: str, cookies: dict) -> None:
    """
    Persiste la sesión de la intranet para que el polling pueda usarla.

    Las cookies se almacenan cifradas; la contraseña nunca se guarda.
    """
    SesionSIPED.objects.update_or_create(
        username_intranet=username,
        defaults={
            "cookies_cifradas": cifrar_cookies(cookies),
            "estado": SesionSIPED.Estado.ACTIVA,
            "ultimo_error": "",
            "fallos_consecutivos": 0,
            "proximo_intento": None,
        },
    )


def _limpiar_sesion_siped(request) -> None:
    """Elimina las credenciales de la intranet sin cerrar la sesión de Django."""
    username = request.session.get("siped_username")
    request.session.pop("siped_cookies", None)
    request.session.pop("siped_username", None)
    request.session.modified = True

    # Se conserva el registro para que el polling sepa que debe esperar un
    # nuevo login en lugar de seguir intentando con una cookie vencida.
    if username:
        SesionSIPED.objects.filter(username_intranet=username).update(
            estado=SesionSIPED.Estado.EXPIRADA,
            cookies_cifradas="",
        )


def _sesion_remota_valida(request) -> bool:
    """
    Consulta la intranet para confirmar que la cookie almacenada sigue viva.

    Sólo se considera inválida cuando el servidor remoto responde con el login;
    los errores de red no cierran la sesión local.
    """
    cookies = request.session.get("siped_cookies")
    if not cookies:
        return False
    session = session_manager.crear_sesion_con_cookies(cookies)
    return session_manager.verificar_sesion(session)


def _respuesta_sesion_expirada(request):
    """Invalida la sesión local y ordena a HTMX volver al login."""
    _limpiar_sesion_siped(request)
    messages.warning(request, SesionSIPEDExpirada.MENSAJE_POR_DEFECTO)
    response = render(request, "siped/_fragmento_mensajes.html")
    response["HX-Redirect"] = reverse(_login_destino(request))
    return response


@requiere_funcion(Funcion.SIPED.value)
def login_view(
    request,
    plantilla: str = "siped/login.html",
    destino: str = "siped:indice",
):
    """Maneja la autenticación contra el sistema externo y establece la sesión local."""
    exigir_funcion_externa(
        request,
        Funcion.SIPED.value,
        request.session.get("siped_username"),
    )
    renovar = "renovar" in request.GET

    # Si ya hay una cookie, sólo se reutiliza cuando la intranet confirma que
    # sigue vigente. Antes bastaba con que la clave existiera, lo que dejaba al
    # usuario atrapado con una sesión remota vencida y sin forma de reautenticarse.
    if "siped_cookies" in request.session and not renovar:
        if _sesion_remota_valida(request):
            return redirect(destino)
        _limpiar_sesion_siped(request)
        messages.warning(
            request,
            "La sesión de la intranet expiró. Ingresá tus credenciales nuevamente.",
        )
    elif renovar:
        _limpiar_sesion_siped(request)

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data["username"]
            password = form.cleaned_data["password"]
            exigir_funcion_externa(request, Funcion.SIPED.value, username)

            logger.info("Intento de login para usuario: %s", username)
            cookies_dict = session_manager.autenticar_en_siped(username, password)

            if cookies_dict:
                # Rotar el identificador de sesión evita fijación de sesión.
                request.session.cycle_key()
                request.session["siped_cookies"] = cookies_dict
                request.session["siped_username"] = username
                _guardar_sesion_siped(username, cookies_dict)
                logger.info("Login exitoso para usuario: %s", username)
                messages.success(request, f"Bienvenido, {username}! Sesión iniciada.")
                return redirect(destino)

            logger.warning("Login fallido para usuario: %s", username)
            messages.error(
                request,
                "Error de autenticación. Usuario o contraseña incorrectos.",
            )
    else:
        form = LoginForm()

    es_movil = _es_movil(plantilla)
    for nombre_campo, error in (
        ("username", "error-username"),
        ("password", "error-password"),
    ):
        if form.errors.get(nombre_campo):
            form.fields[nombre_campo].widget.attrs.update(
                {
                    "aria-describedby": error,
                    "aria-invalid": "true",
                },
            )

    contexto = {
        "form": form,
        "solo_movil": es_movil,
        "titulo": "Acceso" if es_movil else "",
    }
    return render(request, plantilla, contexto)


@requiere_funcion(Funcion.SIPED.value)
def movel_login(request):
    """Formulario de acceso con la estética de la PWA."""
    return login_view(
        request,
        plantilla="siped/movil/login.html",
        destino="siped:movel_index",
    )


def _es_movil(plantilla: str) -> bool:
    return plantilla.startswith("siped/movil/")


@require_POST
@siped_login_required
def logout_view(request, destino: str = "siped:login"):
    """Elimina las credenciales de sesión del usuario actual."""
    username = request.session.get("siped_username")
    _limpiar_sesion_siped(request)
    if username:
        # Un logout explícito corta el polling hasta que el usuario vuelva a
        # iniciar sesión; no se conserva la cookie cifrada.
        SesionSIPED.objects.filter(username_intranet=username).delete()
    # Rota el ID de sesión sin cerrar la sesión de Django del usuario.
    request.session.cycle_key()
    logger.info("Sesión cerrada para usuario: %s", username)
    messages.success(request, "Sesión cerrada exitosamente.")
    return redirect(destino)


@requiere_funcion(Funcion.SIPED.value)
@require_POST
def movel_logout(request):
    """Cierre de sesión desde la PWA."""
    return logout_view(request, destino="siped:movel_login")


@siped_login_required
def fragmento_mensajes(request):
    """Renderiza el fragmento HTMX para las notificaciones del sistema."""
    return render(request, "siped/_fragmento_mensajes.html")


@dataclass
class NovedadAgrupada:
    """Una fila de novedades: todos los eventos de un mismo expediente."""

    novedades: list[NovedadSIPED]
    movimientos_vinculados: list[Movimiento]

    @property
    def pk(self) -> int:
        return self.novedades[0].pk

    @property
    def expediente(self) -> Expediente:
        return self.novedades[0].expediente

    @property
    def expediente_id(self) -> int:
        return self.novedades[0].expediente_id

    @property
    def tipo(self) -> str:
        return self.novedades[0].tipo

    @property
    def detalle(self) -> str:
        if len(self.novedades) == 1:
            return self.novedades[0].detalle
        if self.movimientos_vinculados:
            return f"{len(self.movimientos_vinculados)} movimientos nuevos"
        return f"{len(self.novedades)} novedades detectadas"

    @property
    def detectada_en(self):
        return self.novedades[0].detectada_en

    @property
    def vista(self) -> bool:
        return all(novedad.vista for novedad in self.novedades)

    def get_tipo_display(self) -> str:
        return self.novedades[0].get_tipo_display()

    @property
    def movimientos_mostrados(self) -> list[Movimiento]:
        if self.movimientos_vinculados:
            return self.movimientos_vinculados
        return self.expediente.movimientos_recientes[:3]

    @property
    def movimientos_es_fallback(self) -> bool:
        return not self.movimientos_vinculados


def _novedades_visibles(usuario):
    """Novedades procesadas que tienen movimientos nuevos para mostrar."""
    return (
        NovedadSIPED.objects.filter(
            usuario_asignado=usuario,
            procesada=True,
            cantidad_movimientos__gt=0,
        )
        .select_related("expediente")
        .order_by("-detectada_en", "-id")
    )


def _agrupar_novedades_por_expediente(novedades):
    """Agrupa por expediente; requiere ``expediente__movimientos`` precargado."""
    grupos: dict[int, list[NovedadSIPED]] = {}
    for novedad in novedades:
        grupos.setdefault(novedad.expediente_id, []).append(novedad)

    agrupadas = []
    for eventos in grupos.values():
        ids_eventos = {novedad.pk for novedad in eventos}
        movimientos = [
            movimiento
            for movimiento in eventos[0].expediente.movimientos_recientes
            if movimiento.novedad_id in ids_eventos
        ]
        agrupadas.append(NovedadAgrupada(eventos, movimientos))
    return agrupadas


def _token_novedades(usuario) -> str:
    """Identifica el estado visible de las novedades para el auto-refresco."""
    resumen = _novedades_visibles(usuario).aggregate(
        total=Count("expediente_id", distinct=True),
        sin_ver=Count(
            "expediente_id",
            distinct=True,
            filter=Q(vista=False),
        ),
        ultima_id=Max("id"),
        ultima_fecha=Max("detectada_en"),
    )
    return (
        f"{resumen['total']}:{resumen['sin_ver']}:"
        f"{resumen['ultima_id'] or 0}:{resumen['ultima_fecha'] or ''}"
    )


def _resumen_novedades(usuario) -> dict:
    """Contadores y token que comparten las pestañas de escritorio."""
    sin_ver = (
        _novedades_visibles(usuario)
        .filter(vista=False)
        .aggregate(
            total=Count("expediente_id", distinct=True),
        )
    )
    return {
        "total_novedades": sin_ver["total"],
        "novedades_token": _token_novedades(usuario),
    }


def _novedades_con_movimientos(usuario):
    """Una tarjeta por expediente con sus eventos y movimientos precargados."""
    ultimos = list(
        _novedades_visibles(usuario)
        .order_by()
        .values("expediente_id")
        .annotate(ultima=Max("detectada_en"), ultimo_id=Max("id"))
        .order_by("-ultima", "-ultimo_id")[:10],
    )
    ids_expedientes = [fila["expediente_id"] for fila in ultimos]
    if not ids_expedientes:
        return []

    novedades = (
        _novedades_visibles(usuario)
        .filter(expediente_id__in=ids_expedientes)
        .prefetch_related(
            Prefetch(
                "expediente__movimientos",
                queryset=_movimientos_ordenados().prefetch_related("documentos"),
                to_attr="movimientos_recientes",
            ),
        )
    )
    por_expediente = {
        agrupada.expediente_id: agrupada
        for agrupada in _agrupar_novedades_por_expediente(novedades)
    }
    return [
        por_expediente[expediente_id]
        for expediente_id in ids_expedientes
        if expediente_id in por_expediente
    ]


def _estado_sesion_contexto(usuario: str) -> dict:
    """Devuelve vigencia y último polling de la sesión SIPED sin ir a la red."""
    sesion = SesionSIPED.objects.filter(username_intranet=usuario).first()
    return {
        "sesion_activa": (
            None if sesion is None else sesion.estado == SesionSIPED.Estado.ACTIVA
        ),
        "ultimo_polling": sesion.ultimo_polling if sesion else None,
    }


@siped_login_required
def indice(request):
    """Pestaña de novedades: cambios detectados por el polling automático."""
    usuario = request.session.get("siped_username")

    # La sesión ya fue validada al iniciar sesión (decorador siped_login_required).
    # La vigencia continua es monitoreada por la tarea de polling cada 30 min
    # mediante Celery Beat, que actualiza el estado en SesionSIPED.
    # No realizamos validación remota aquí para evitar latencia de red en cada carga.
    context = {
        "tab_activa": "novedades",
        "novedades": _novedades_con_movimientos(usuario),
        "username": usuario,
        **_estado_sesion_contexto(usuario),
        **_resumen_novedades(usuario),
    }
    return render(request, "siped/index.html", context)


@siped_login_required
def sincronizar(request):
    """Pestaña de sincronización: herramientas y estado de las tareas."""
    usuario = request.session.get("siped_username")

    # La sesión ya fue validada al iniciar sesión (decorador siped_login_required).
    # La vigencia continua es monitoreada por la tarea de polling cada 30 min
    # mediante Celery Beat, que actualiza el estado en SesionSIPED.
    # No realizamos validación remota aquí para evitar latencia de red en cada carga.
    lista_pdf = gestor_almacenamiento.listar_documentos_pdf(usuario)
    lista_pdf_publicos = gestor_almacenamiento.listar_documentos_publicos_pdf(
        usuario,
    )
    lista_busquedas = gestor_almacenamiento.listar_reportes_busqueda(usuario)

    # R12: una sola query en lugar de .exists() + .count() por separado
    total_maestro = Expediente.objects.filter(
        usuario_asignado=usuario,
        origen="PRIVADO",
    ).count()
    existe_maestro = total_maestro > 0

    existe_movimientos = Movimiento.objects.filter(
        expediente__usuario_asignado=usuario,
        expediente__origen="PRIVADO",
    ).exists()

    existe_publico_csv = Expediente.objects.filter(
        usuario_asignado=usuario,
        origen="PUBLICO",
    ).exists()
    expedientes_disponibles = (
        Expediente.objects.filter(
            usuario_asignado=usuario,
            origen="PRIVADO",
        )
        .order_by(F("fecha_ult_mov").desc(nulls_last=True))
        .only("numero_expediente", "caratula", "dependencia", "fecha_ult_mov")
    )

    # R1: usar constante de módulo en lugar del dict local
    estados_tareas = {}
    for clave_plantilla, nombre_real in MAPA_FASES.items():
        id_tarea = gestor_tareas.obtener_id_tarea(usuario, nombre_real)
        estados_tareas[clave_plantilla] = gestor_tareas.obtener_estado_tarea(
            id_tarea,
            usuario,
            nombre_real,
        )

    form_busqueda = BusquedaAvanzadaForm()
    form_individual = SincronizacionIndividualForm(usuario=usuario)
    form_publica = DescargaPublicaForm(usuario=usuario)
    existe_descarga_publica = form_publica.fields[
        "link_detalle_seleccionado"
    ].queryset.exists()

    context = {
        "tab_activa": "sincronizacion",
        "archivos_pdf": lista_pdf,
        "archivos_pdf_publicos": lista_pdf_publicos,
        "existe_maestro": existe_maestro,
        "total_maestro": total_maestro,
        "existe_movimientos": existe_movimientos,
        "existe_publico_csv": existe_publico_csv,
        "existe_descarga_publica": existe_descarga_publica,
        "lista_busquedas": lista_busquedas,
        "estados_tareas": estados_tareas,
        "username": usuario,
        "expedientes_disponibles": expedientes_disponibles,
        "form_busqueda": form_busqueda,
        "form_individual": form_individual,
        "form_publica": form_publica,
        # R8: catálogo de dependencias por localidad para el selector dinámico
        "dependencias_json": json.dumps(
            {str(k): v for k, v in DEPENDENCIAS_POR_LOCALIDAD.items()},
        ),
        **_estado_sesion_contexto(usuario),
        **_resumen_novedades(usuario),
    }
    return render(request, "siped/sincronizar.html", context)


@require_POST
@siped_login_required
def marcar_novedades_vistas(request):
    """Marca como vistas todas las novedades del polling automático."""
    usuario = request.session.get("siped_username")
    NovedadSIPED.objects.filter(usuario_asignado=usuario, vista=False).update(
        vista=True,
    )
    messages.success(request, "Novedades marcadas como vistas.")
    return redirect("siped:indice")


@require_POST
@siped_login_required
def limpiar_novedades(request):
    """Elimina las novedades procesadas y conserva la cola pendiente."""
    usuario = request.session.get("siped_username")
    NovedadSIPED.objects.filter(
        usuario_asignado=usuario,
        procesada=True,
    ).delete()
    messages.success(request, "Novedades eliminadas.")
    return redirect("siped:indice")


@siped_login_required
def fragmento_novedades(request):
    """Avisa a la pestaña de novedades sólo cuando el polling cambió los datos."""
    usuario = request.session.get("siped_username")
    respuesta = HttpResponse(status=204)
    if request.GET.get("token", "") != _token_novedades(usuario):
        respuesta["HX-Refresh"] = "true"
    return respuesta


@require_POST
@siped_login_required
def iniciar_fase(request, nombre_fase):
    # R1: usar constantes de módulo en lugar del dict local
    if not _sesion_remota_valida(request):
        return _respuesta_sesion_expirada(request)

    if nombre_fase not in MAPA_TAREAS_CELERY:
        messages.error(request, f"Fase '{nombre_fase}' no reconocida.")
        return render(request, "siped/_fragmento_mensajes.html")

    nombre_real = MAPA_FASES[nombre_fase]
    tarea_celery = MAPA_TAREAS_CELERY[nombre_fase]
    usuario = request.session["siped_username"]

    estado_actual = gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(usuario, nombre_real),
        usuario,
        nombre_real,
    )

    if estado_actual["estado"] in ["PENDING", "STARTED", "RETRY"]:
        messages.warning(
            request,
            f"El proceso {nombre_real.replace('_', ' ')} ya está en curso.",
        )
        return render(request, "siped/_fragmento_mensajes.html")

    tarea = tarea_celery.delay(
        cookies=request.session["siped_cookies"],
        username=usuario,
    )
    gestor_tareas.registrar_tarea_iniciada(usuario, nombre_real, tarea.id)

    messages.success(request, f"Proceso {nombre_real.replace('_', ' ')} iniciado.")

    response = render(request, "siped/_fragmento_mensajes.html")
    response["HX-Trigger"] = f"actualizar_estado_{nombre_fase}"
    return response


@require_POST
@siped_login_required
def iniciar_descarga_unico(request):
    if not _sesion_remota_valida(request):
        return _respuesta_sesion_expirada(request)

    nombre_real = "sincronizacion_individual"
    usuario = request.session["siped_username"]
    nombre_fase = "fase_unico"

    form = SincronizacionIndividualForm(request.POST, usuario=usuario)
    if not form.is_valid():
        messages.warning(request, "Debe seleccionar un expediente privado válido.")
        return render(request, "siped/_fragmento_mensajes.html")

    nro_expediente = form.cleaned_data["expediente_seleccionado"].numero_expediente

    estado_actual = gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(usuario, nombre_real),
        usuario,
        nombre_real,
    )

    if estado_actual["estado"] in ["PENDING", "STARTED", "RETRY"]:
        messages.warning(request, "Actualización en curso. Por favor, aguarde.")
        return render(request, "siped/_fragmento_mensajes.html")

    tarea = sincronizacion_individual_task.delay(
        cookies=request.session["siped_cookies"],
        nro_expediente=nro_expediente,
        username=usuario,
    )
    gestor_tareas.registrar_tarea_iniciada(usuario, nombre_real, tarea.id)

    messages.success(
        request,
        f"Actualizando expediente {nro_expediente} en segundo plano...",
    )

    response = render(request, "siped/_fragmento_mensajes.html")
    response["HX-Trigger"] = f"actualizar_estado_{nombre_fase}"
    return response


@require_POST
@siped_login_required
def iniciar_busqueda_avanzada(request):
    if not _sesion_remota_valida(request):
        return _respuesta_sesion_expirada(request)

    nombre_real = "busqueda_avanzada"
    usuario = request.session["siped_username"]
    nombre_fase = "fase_busqueda_avanzada"

    estado_actual = gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(usuario, nombre_real),
        usuario,
        nombre_real,
    )

    if estado_actual["estado"] in ["PENDING", "STARTED", "RETRY"]:
        messages.warning(request, "Búsqueda Avanzada en curso.")
        return render(request, "siped/_fragmento_mensajes.html")

    # R2: validar el formulario antes de encolar — evita pasar csrfmiddlewaretoken
    # y campos inválidos directamente al worker de Celery
    form = BusquedaAvanzadaForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            "Parámetros de búsqueda inválidos. Revise los campos e intente nuevamente.",
        )
        return render(request, "siped/_fragmento_mensajes.html")

    tarea = busqueda_avanzada_task.delay(
        cookies=request.session["siped_cookies"],
        username=usuario,
        filtros=form.obtener_filtros(),
    )
    gestor_tareas.registrar_tarea_iniciada(usuario, nombre_real, tarea.id)

    messages.success(request, "Búsqueda iniciada.")

    response = render(request, "siped/_fragmento_mensajes.html")
    response["HX-Trigger"] = f"actualizar_estado_{nombre_fase}"
    return response


@siped_login_required
def listado_publico(request):
    """Descarga el listado PDF de la intranet con los filtros del formulario."""
    form = BusquedaAvanzadaForm(request.GET)
    if not form.is_valid():
        return HttpResponse(
            "Parámetros de búsqueda inválidos.",
            status=400,
            content_type="text/plain; charset=utf-8",
        )

    filtros = form.obtener_filtros()
    params = scraper_tasks.construir_payload_busqueda_publica(filtros)
    sesion = session_manager.crear_sesion_con_cookies(
        request.session.get("siped_cookies"),
    )

    try:
        respuesta = sesion.get(
            constants.LISTADO_PUBLICO_URL,
            params=params,
            timeout=60,
        )
        session_manager.verificar_respuesta_autenticada(respuesta)
        respuesta.raise_for_status()
    except SesionSIPEDExpirada:
        _limpiar_sesion_siped(request)
        messages.warning(request, SesionSIPEDExpirada.MENSAJE_POR_DEFECTO)
        return redirect(_login_destino(request))
    except requests.RequestException as exc:
        logger.warning("Error al solicitar el listado público: %s", exc)
        return HttpResponse(
            "No se pudo generar el listado PDF. Intentá nuevamente.",
            status=502,
            content_type="text/plain; charset=utf-8",
        )

    contenido = respuesta.content or b""
    inicio_pdf = contenido.find(b"%PDF")
    if inicio_pdf < 0 or inicio_pdf > constants.PREAMBULO_PDF_MAXIMO:
        logger.warning("La intranet no devolvió un PDF para el listado público.")
        return HttpResponse(
            "La intranet no devolvió un PDF válido.",
            status=502,
            content_type="text/plain; charset=utf-8",
        )

    respuesta_pdf = HttpResponse(
        contenido[inicio_pdf:],
        content_type="application/pdf",
    )
    respuesta_pdf["Content-Disposition"] = 'inline; filename="listado.pdf"'
    return respuesta_pdf


@require_POST
@siped_login_required
def iniciar_descarga_publico(request):
    if not _sesion_remota_valida(request):
        return _respuesta_sesion_expirada(request)

    nombre_real = "descarga_publica"
    usuario = request.session["siped_username"]
    nombre_fase = "fase_descarga_publica"

    form = DescargaPublicaForm(request.POST, usuario=usuario)
    if not form.is_valid():
        messages.warning(request, "Debe seleccionar un expediente público válido.")
        return render(request, "siped/_fragmento_mensajes.html")

    expediente = form.cleaned_data["link_detalle_seleccionado"]
    link_detalle = expediente.link_detalle
    if not link_detalle:
        messages.warning(request, "Debe seleccionar un expediente público válido.")
        return render(request, "siped/_fragmento_mensajes.html")

    estado_actual = gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(usuario, nombre_real),
        usuario,
        nombre_real,
    )

    if estado_actual["estado"] in ["PENDING", "STARTED", "RETRY"]:
        messages.warning(request, "Descarga pública en curso.")
        return render(request, "siped/_fragmento_mensajes.html")

    tarea = descarga_publica_task.delay(
        cookies=request.session["siped_cookies"],
        link_detalle=link_detalle,
        username=usuario,
    )
    gestor_tareas.registrar_tarea_iniciada(usuario, nombre_real, tarea.id)

    messages.success(request, "Iniciando descarga pública...")

    response = render(request, "siped/_fragmento_mensajes.html")
    response["HX-Trigger"] = f"actualizar_estado_{nombre_fase}"
    return response


@siped_login_required
def opciones_busqueda_avanzada(request):
    usuario = request.session.get("siped_username")
    expedientes = list(
        Expediente.objects.filter(
            usuario_asignado=usuario,
            origen__in=["PUBLICO", "BUSQUEDA_AVANZADA"],
        )
        .exclude(link_detalle__isnull=True)
        .exclude(link_detalle="")
        .order_by(F("fecha_ult_mov").desc(nulls_last=True)),
    )

    opciones = [
        '<option value="">Elegí un expediente...</option>',
        *(
            format_html(
                '<option value="{}" data-numero="{}" data-caratula="{}"'
                ' data-dependencia="{}" data-fecha="{}">{} - {}</option>',
                exp.link_detalle,
                exp.numero_expediente,
                exp.caratula or "",
                exp.dependencia or "",
                exp.fecha_ult_mov.strftime("%d/%m/%Y") if exp.fecha_ult_mov else "",
                exp.numero_expediente,
                exp.caratula,
            )
            for exp in expedientes
        ),
    ]
    boton_oob = format_html(
        '<button id="btn-descargar-pdf-publico" class="btn btn-outline-primary"'
        ' type="submit" hx-swap-oob="outerHTML"{}>Descargar PDFs</button>',
        mark_safe(" disabled") if not expedientes else "",
    )
    opciones.append(boton_oob)

    return HttpResponse("\n".join(opciones))


def _opciones_select_intranet(
    request,
    *,
    url: str,
    parametros: dict[str, str],
    mensaje_error: str,
) -> tuple[JsonResponse, None] | tuple[None, JsonResponse]:
    """Consulta un <select> de la intranet y devuelve sus opciones en JSON."""
    sesion = session_manager.crear_sesion_con_cookies(
        request.session.get("siped_cookies"),
    )
    try:
        respuesta = sesion.get(url, params=parametros, timeout=30)
        session_manager.verificar_respuesta_autenticada(respuesta)
        respuesta.raise_for_status()
    except SesionSIPEDExpirada:
        _limpiar_sesion_siped(request)
        error = JsonResponse(
            {
                "error": SesionSIPEDExpirada.MENSAJE_POR_DEFECTO,
                "sesion_expirada": True,
            },
            status=401,
        )
        return None, error
    except requests.RequestException as exc:
        logger.warning("%s: %s", mensaje_error, exc)
        error = JsonResponse({"error": mensaje_error}, status=502)
        return None, error

    html = respuesta.text
    return (
        JsonResponse({"opciones": parsers.parsear_opciones_select(html)}),
        None,
    )


@siped_login_required
def fragmento_secretarias(request):
    """Devuelve las secretarías de una dependencia consultando la intranet."""
    dependencia = str(request.GET.get("id_dependencia") or "").strip()
    if not dependencia:
        return JsonResponse({"opciones": []})

    respuesta, error = _opciones_select_intranet(
        request,
        url=constants.SECRETARIAS_URL,
        parametros={"DEP_id": dependencia},
        mensaje_error="No se pudieron cargar las secretarías.",
    )
    return error if error is not None else respuesta


@siped_login_required
def fragmento_dependencias(request):
    """Devuelve las dependencias de una localidad consultando la intranet."""
    localidad = str(request.GET.get("id_localidad") or "").strip()
    if not localidad:
        return JsonResponse({"opciones": []})

    respuesta, error = _opciones_select_intranet(
        request,
        url=constants.DEPENDENCIAS_URL,
        parametros={"DEP_id": localidad},
        mensaje_error="No se pudieron cargar las dependencias.",
    )
    return error if error is not None else respuesta


@require_POST
@siped_login_required
def resetear_estado(request, nombre_fase):
    usuario = request.session.get("siped_username")
    nombre_real = MAPA_FASES.get(nombre_fase, nombre_fase)

    gestor_tareas.resetear_id_tarea(usuario, nombre_real)

    return render(
        request,
        "siped/_fragmento_estado.html",
        {
            "id_fase": nombre_fase,
            "estado": {"estado": "IDLE", "resultado": "En espera"},
        },
    )


@require_POST
@siped_login_required
def cancelar_tarea(request, nombre_fase):
    usuario = request.session.get("siped_username")
    nombre_real = MAPA_FASES.get(nombre_fase, nombre_fase)

    gestor_tareas.cancelar_tarea(usuario, nombre_real)

    return render(
        request,
        "siped/_fragmento_estado.html",
        {
            "id_fase": nombre_fase,
            "estado": {"estado": "REVOKED", "resultado": "Cancelado por el usuario."},
        },
    )


@siped_login_required
def fragmento_estado(request, nombre_fase):
    usuario = request.session.get("siped_username")
    # R1: usar constante de módulo en lugar del dict local
    nombre_real = MAPA_FASES.get(nombre_fase, nombre_fase)

    estado = gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(usuario, nombre_real),
        usuario,
        nombre_real,
    )

    if estado.get("sesion_expirada"):
        _limpiar_sesion_siped(request)
        messages.warning(
            request,
            estado.get("resultado") or SesionSIPEDExpirada.MENSAJE_POR_DEFECTO,
        )
        response = render(request, "siped/_fragmento_mensajes.html")
        response["HX-Redirect"] = reverse(_login_destino(request))
        return response

    response = render(
        request,
        "siped/_fragmento_estado.html",
        {"id_fase": nombre_fase, "estado": estado},
    )

    if estado.get("recargar"):
        if nombre_fase == "fase_1":
            response["HX-Refresh"] = "true"
        else:
            response["HX-Trigger"] = "actualizar_listas"

    return response


@siped_login_required
def fragmento_pdfs(request):
    usuario = request.session.get("siped_username")
    lista_pdf = gestor_almacenamiento.listar_documentos_pdf(usuario)
    return render(request, "siped/_fragmento_pdfs.html", {"archivos_pdf": lista_pdf})


@siped_login_required
def fragmento_pdfs_publicos(request):
    usuario = request.session.get("siped_username")
    lista_pdf = gestor_almacenamiento.listar_documentos_publicos_pdf(usuario)
    return render(
        request,
        "siped/_fragmento_pdfs_publicos.html",
        {"archivos_pdf": lista_pdf},
    )


@siped_login_required
def fragmento_busquedas(request):
    usuario = request.session.get("siped_username")
    lista_busquedas = gestor_almacenamiento.listar_reportes_busqueda(usuario)
    return render(
        request,
        "siped/_fragmento_busquedas.html",
        {"lista_busquedas": lista_busquedas},
    )


@siped_login_required
def descargar_archivo(request, tipo, nombre_archivo):
    usuario = request.session.get("siped_username")

    if tipo == "documentos":
        doc = DocumentoAdjunto.objects.filter(
            expediente__usuario_asignado=usuario,
            nombre_original=nombre_archivo,
        ).first()
        if doc and doc.archivo:
            return FileResponse(
                doc.archivo.open(),
                as_attachment=True,
                filename=nombre_archivo,
            )

    elif tipo == "maestro" and nombre_archivo.startswith("busqueda_"):
        reporte = ReporteBusqueda.objects.filter(
            usuario_asignado=usuario,
            archivo_csv__endswith=nombre_archivo,
        ).first()
        if reporte and reporte.archivo_csv:
            return FileResponse(
                reporte.archivo_csv.open(),
                as_attachment=True,
                filename=nombre_archivo,
            )

    raise Http404("El archivo solicitado no existe o no tiene permisos para acceder.")


@siped_login_required
def validar_descarga_expediente(request):
    """
    Endpoint intermedio de HTMX que verifica si el PDF existe sin recargar la página.
    Si existe, dispara un evento JS para forzar la descarga.
    Si no existe, devuelve una alerta en crudo para ser inyectada en el toast container.
    """
    usuario = request.session.get("siped_username")
    nro_expediente = request.GET.get("expediente_seleccionado")

    if not nro_expediente:
        messages.warning(request, "Debe seleccionar un expediente de la lista.")
        return render(request, "siped/_fragmento_mensajes.html")

    doc = DocumentoAdjunto.objects.filter(
        expediente__usuario_asignado=usuario,
        expediente__numero_expediente=nro_expediente,
        es_consolidado=True,
    ).first()

    if not doc or not doc.archivo:
        messages.warning(
            request,
            (
                f"No hay documento consolidado para el expediente {nro_expediente}. "
                "Ejecute la sincronización primero."
            ),
        )
        return render(request, "siped/_fragmento_mensajes.html")

    # Si todo es correcto, devolvemos un 200 vacío
    # pero inyectamos la orden de descarga en las cabeceras.
    response = HttpResponse()
    url_descarga = reverse("siped:descargar_por_expediente", args=[nro_expediente])
    response["HX-Trigger"] = json.dumps({"iniciar_descarga_archivo": url_descarga})
    return response


@siped_login_required
def descargar_por_expediente(request, nro_expediente):
    """Descarga directa (sólo accesible si el validador lo permitió
    o si se navega manualmente).
    """
    usuario = request.session.get("siped_username")

    doc = DocumentoAdjunto.objects.filter(
        expediente__usuario_asignado=usuario,
        expediente__numero_expediente=nro_expediente,
        es_consolidado=True,
    ).first()

    if not doc or not doc.archivo:
        messages.error(request, "El archivo solicitado ya no se encuentra disponible.")
        return redirect("siped:indice")

    return FileResponse(
        doc.archivo.open(),
        as_attachment=True,
        filename=doc.nombre_original,
    )


@siped_login_required
def exportar_expedientes_csv(request):
    usuario = request.session.get("siped_username")
    expedientes = Expediente.objects.filter(
        usuario_asignado=usuario,
        origen="PRIVADO",
    ).order_by("numero_expediente")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        'attachment; filename="lista_expedientes_privados.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(
        [
            "Numero Expediente",
            "Caratula",
            "Dependencia",
            "Secretaria",
            "Estado",
            "Ultimo Movimiento",
            "Localidad",
        ],
    )

    for exp in expedientes:
        writer.writerow(
            [
                exp.numero_expediente,
                exp.caratula,
                exp.dependencia,
                exp.secretaria,
                exp.estado,
                formatear_fecha_intranet(exp.fecha_ult_mov),
                exp.localidad,
            ],
        )

    return response


@siped_login_required
def exportar_expedientes_publicos_csv(request):
    """Exporta como CSV todos los expedientes de origen PUBLICO y BUSQUEDA_AVANZADA."""
    usuario = request.session.get("siped_username")
    expedientes = Expediente.objects.filter(
        usuario_asignado=usuario,
        origen__in=["PUBLICO", "BUSQUEDA_AVANZADA"],
    ).order_by("origen", "numero_expediente")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="expedientes_publicos.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "Numero Expediente",
            "Caratula",
            "Localidad",
            "Dependencia",
            "Secretaria",
            "Fecha Alta",
            "Origen",
        ],
    )
    for exp in expedientes:
        writer.writerow(
            [
                exp.numero_expediente,
                exp.caratula,
                exp.localidad,
                exp.dependencia,
                exp.secretaria,
                formatear_fecha_intranet(exp.fecha_ult_mov),
                exp.origen,
            ],
        )

    return response


_COLUMNAS_MOVIMIENTOS_CSV = [
    "Expediente",
    "Codigo Escrito",
    "Fecha Presentacion",
    "Tipo",
    "Estado",
    "Generado Por",
    "Descripcion",
    "Fecha Firma",
    "Fecha Publicacion",
    "Link PDF",
]


def _fila_movimiento_csv(mov: Movimiento) -> list[str]:
    """Devuelve una fila de movimiento con las columnas reales de la intranet."""
    return [
        mov.expediente.numero_expediente,
        mov.codigo_escrito or "",
        formatear_fecha_hora_intranet(mov.fecha_presentacion),
        mov.tipo or "",
        mov.estado or "",
        mov.generado_por or "",
        mov.descripcion or "",
        formatear_fecha_hora_intranet(mov.fecha_firma),
        formatear_fecha_hora_intranet(mov.fecha_publicacion),
        mov.link_escrito or "",
    ]


@siped_login_required
def exportar_movimientos_todos(request):
    usuario = request.session.get("siped_username")
    movimientos = _con_fecha_evento(
        Movimiento.objects.filter(
            expediente__usuario_asignado=usuario,
            expediente__origen="PRIVADO",
        ).select_related("expediente"),
    ).order_by("expediente__numero_expediente", *_orden_por_evento())

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        'attachment; filename="historial_movimientos_completo.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(_COLUMNAS_MOVIMIENTOS_CSV)

    for mov in movimientos:
        writer.writerow(_fila_movimiento_csv(mov))

    return response


@siped_login_required
def exportar_movimientos_individual(request):
    usuario = request.session.get("siped_username")
    nro_exp = request.GET.get("exp")

    if not nro_exp:
        messages.warning(request, "Debe especificar un expediente.")
        return redirect("siped:indice")

    movimientos = _con_fecha_evento(
        Movimiento.objects.filter(
            expediente__usuario_asignado=usuario,
            expediente__numero_expediente=nro_exp,
        ),
    ).order_by(*_orden_por_evento())

    nombre_seguro = nro_exp.replace("/", "-").replace("\\", "-")
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="movimientos_{nombre_seguro}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow(_COLUMNAS_MOVIMIENTOS_CSV)

    for mov in movimientos:
        writer.writerow(_fila_movimiento_csv(mov))

    return response


@siped_login_required
def dashboard(request):
    """
    Pestaña de expedientes: lista los expedientes privados del usuario con sus
    movimientos y documentos, ordenados por actividad más reciente.
    """
    usuario = request.session.get("siped_username")

    expediente_abierto = None
    valor_abierto = request.GET.get("expediente", "")
    if valor_abierto.isdigit():
        expediente_abierto = int(valor_abierto)

    expedientes = Expediente.objects.filter(
        usuario_asignado=usuario,
        origen="PRIVADO",
    ).order_by(F("fecha_ult_mov").desc(nulls_last=True), "-id")

    return render(
        request,
        "siped/dashboard.html",
        {
            "tab_activa": "expedientes",
            "expedientes": expedientes,
            "expediente_abierto": expediente_abierto,
            "username": usuario,
            **_estado_sesion_contexto(usuario),
            **_resumen_novedades(usuario),
        },
    )


@siped_login_required
def fragmento_movimientos(request, pk):
    """Movimientos de un expediente para la carga perezosa del acordeón."""
    usuario = request.session.get("siped_username")
    expediente = get_object_or_404(
        Expediente,
        pk=pk,
        usuario_asignado=usuario,
        origen="PRIVADO",
    )
    movimientos = _movimientos_ordenados(expediente).prefetch_related("documentos")
    return render(
        request,
        "siped/components/_movimientos_expediente.html",
        {"expediente": expediente, "movimientos": movimientos},
    )


@siped_login_required
def debug_expediente(request, nro_expediente):
    # R10: solo accesible en entornos de desarrollo o para usuarios staff
    if not settings.DEBUG and not request.user.is_staff:
        raise Http404
    usuario = request.session.get("siped_username")
    try:
        exp = Expediente.objects.get(
            usuario_asignado=usuario,
            numero_expediente=nro_expediente,
        )
        movs = exp.movimientos.all().order_by("-id")[:15]

        html = "<div style='font-family: sans-serif; padding: 20px;'>"
        html += f"<h2>Diagnóstico de Expediente: {nro_expediente}</h2>"
        html += (
            "<p><strong>Total de movimientos registrados en la BD:</strong> "
            f"{exp.movimientos.count()}</p>"
        )
        html += "<h3>Últimos 15 movimientos:</h3>"
        html += (
            "<table border='1' cellpadding='8' "
            "style='border-collapse: collapse; text-align: left;'>"
        )
        html += (
            "<tr style='background-color: #f2f2f2;'>"
            "<th>Código</th><th>Fecha</th><th>Tiene Link PDF</th>"
            "<th>Tipo</th><th>Estado</th><th>Generado por</th>"
            "<th>Descripción</th></tr>"
        )

        for m in movs:
            tiene_link = "SÍ" if m.link_escrito else "NO"
            color = "green" if tiene_link == "SÍ" else "red"
            fecha = (
                m.fecha_presentacion
                or m.fecha_firma
                or m.fecha_publicacion
                or "sin fecha"
            )
            html += (
                f"<tr><td>{m.codigo_escrito}</td><td>{fecha}</td>"
                f"<td style='color: {color}; font-weight: bold;'>{tiene_link}</td>"
                f"<td>{m.tipo}</td><td>{m.estado}</td>"
                f"<td>{m.generado_por}</td><td>{m.descripcion}</td></tr>"
            )

        html += "</table></div>"
        return HttpResponse(html)

    except Expediente.DoesNotExist:
        return HttpResponse(
            f"Expediente '{nro_expediente}' no encontrado "
            f"en la base de datos para el usuario '{usuario}'.",
        )


# ---- PWA móvil (Fase 1 y 2) ----

ETIQUETAS_FASES_MOVIL = {
    "fase_1": "Expedientes",
    "fase_2": "Movimientos",
    "fase_3": "Documentos",
}

DESCRIPCIONES_FASES_MOVIL = {
    "fase_1": "Actualiza la lista de expedientes privados.",
    "fase_2": "Trae los movimientos nuevos de tus expedientes.",
    "fase_3": "Descarga los PDFs de los movimientos detectados.",
}


def movel_login_required(view_func):
    """Exige sesión local y confirma contra la intranet que siga vigente."""

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        exigir_funcion_externa(
            request,
            Funcion.SIPED.value,
            request.session.get("siped_username"),
        )
        if (
            "siped_cookies" not in request.session
            or "siped_username" not in request.session
        ):
            messages.warning(request, "Por favor, inicia sesión para acceder.")
            return redirect("siped:movel_login")
        if not _sesion_remota_valida(request):
            _limpiar_sesion_siped(request)
            messages.warning(request, SesionSIPEDExpirada.MENSAJE_POR_DEFECTO)
            return redirect("siped:movel_login")
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def _contexto_movil(request) -> dict:
    """Datos compartidos por las pestañas de la PWA."""
    usuario = request.session["siped_username"]

    estados_tareas = {}
    for clave_plantilla, nombre_real in MAPA_FASES.items():
        id_tarea = gestor_tareas.obtener_id_tarea(usuario, nombre_real)
        estados_tareas[clave_plantilla] = gestor_tareas.obtener_estado_tarea(
            id_tarea,
            usuario,
            nombre_real,
        )

    sesion = SesionSIPED.objects.filter(username_intranet=usuario).first()

    return {
        "usuario": usuario,
        "lista_pdf": gestor_almacenamiento.listar_documentos_pdf(usuario),
        "total_maestro": Expediente.objects.filter(
            usuario_asignado=usuario,
            origen="PRIVADO",
        ).count(),
        "existe_movimientos": Movimiento.objects.filter(
            expediente__usuario_asignado=usuario,
            expediente__origen="PRIVADO",
        ).exists(),
        "total_novedades": NovedadSIPED.objects.filter(
            usuario_asignado=usuario,
            procesada=True,
            vista=False,
            expediente__origen="PRIVADO",
        ).aggregate(total=Count("expediente_id", distinct=True))["total"],
        "sesion_siped": sesion,
        "sesion_activa": bool(
            sesion and sesion.estado == SesionSIPED.Estado.ACTIVA,
        ),
        "ultimo_polling": sesion.ultimo_polling if sesion else None,
        "estados_tareas": estados_tareas,
        "fases_movil": [
            {
                "clave": clave,
                "titulo": titulo,
                "descripcion": DESCRIPCIONES_FASES_MOVIL.get(clave, ""),
                "estado": estados_tareas.get(clave),
            }
            for clave, titulo in ETIQUETAS_FASES_MOVIL.items()
        ],
        "solo_movil": True,
    }


def _ultimas_novedades_por_expediente(usuario, limite: int):
    """Devuelve la novedad más reciente de cada expediente, hasta ``limite``."""
    vistas: set[int] = set()
    resultado = []
    novedades = (
        NovedadSIPED.objects.filter(
            usuario_asignado=usuario,
            procesada=True,
            expediente__origen="PRIVADO",
        )
        .select_related("expediente")
        .order_by("-detectada_en", "-id")
    )
    for novedad in novedades:
        if novedad.expediente_id in vistas:
            continue
        vistas.add(novedad.expediente_id)
        resultado.append(novedad)
        if len(resultado) == limite:
            break
    return resultado


@movel_login_required
def movel_index(request):
    """Resumen de la PWA: contadores y últimas novedades."""
    ctx = _contexto_movil(request)
    ctx.update(
        {
            "titulo": "Inicio",
            "novedades": _ultimas_novedades_por_expediente(
                ctx["usuario"],
                limite=5,
            ),
        },
    )
    return render(request, "siped/movil/index.html", ctx)


@movel_login_required
def movel_dashboard(request):
    """Listado de expedientes del usuario para móvil."""
    ctx = _contexto_movil(request)
    ctx.update(
        {
            "titulo": "Expedientes",
            "busqueda_inicial": request.GET.get("buscar", "").strip(),
            "expedientes": (
                Expediente.objects.filter(
                    usuario_asignado=ctx["usuario"],
                    origen="PRIVADO",
                )
                .annotate(cantidad_movimientos=Count("movimientos"))
                .order_by(F("fecha_ult_mov").desc(nulls_last=True), "-id")
            ),
        },
    )
    return render(request, "siped/movil/expedientes.html", ctx)


def _con_fecha_evento(queryset):
    """
    Anota cada movimiento con la fecha que muestra la intranet.

    La fecha relevante es la del evento publicado, no la presentación: las
    providencias y demás movimientos del tribunal no tienen
    ``fecha_presentacion`` y, si se ordenara por ella, quedarían siempre
    debajo de los escritos. Se usa la misma prioridad que muestra la intranet
    (publicación, firma, presentación).
    """
    return queryset.annotate(
        fecha_evento=Coalesce(
            "fecha_publicacion",
            "fecha_firma",
            "fecha_presentacion",
        ),
    )


def _orden_por_evento() -> tuple:
    """Orden cronológico descendente por la fecha del evento."""
    return (
        F("fecha_evento").desc(nulls_last=True),
        F("fecha_firma").desc(nulls_last=True),
        F("fecha_presentacion").desc(nulls_last=True),
        "-id",
    )


def _movimientos_ordenados(expediente=None):
    """Movimientos del más reciente al más antiguo para la PWA."""
    queryset = _con_fecha_evento(Movimiento.objects).order_by(*_orden_por_evento())
    if expediente is not None:
        queryset = queryset.filter(expediente=expediente)
    return queryset


@movel_login_required
def movel_expediente(request, pk):
    """Detalle móvil de un expediente con el texto de sus movimientos."""
    ctx = _contexto_movil(request)
    expediente = get_object_or_404(
        Expediente,
        pk=pk,
        usuario_asignado=ctx["usuario"],
        origen="PRIVADO",
    )
    ctx.update(
        {
            "titulo": expediente.numero_expediente,
            "expediente": expediente,
            "movimientos": _movimientos_ordenados(expediente),
        },
    )
    return render(request, "siped/movil/expediente.html", ctx)


def _agrupar_novedades_por_fecha(novedades):
    """Agrupa novedades por día con etiquetas legibles para la PWA."""
    hoy = timezone.localdate()
    ayer = hoy - timedelta(days=1)
    grupos = []

    for novedad in novedades:
        fecha = timezone.localdate(novedad.detectada_en)
        if not grupos or grupos[-1]["fecha"] != fecha:
            if fecha == hoy:
                etiqueta = "Hoy"
            elif fecha == ayer:
                etiqueta = "Ayer"
            else:
                etiqueta = fecha.strftime("%d/%m/%Y")
            grupos.append(
                {"fecha": fecha, "etiqueta": etiqueta, "novedades": []},
            )
        grupos[-1]["novedades"].append(novedad)

    return grupos


@movel_login_required
def movel_novedades(request):
    """Novedades detectadas por el polling automático, una por expediente."""
    ctx = _contexto_movil(request)
    novedades = _agrupar_novedades_por_expediente(
        NovedadSIPED.objects.filter(
            usuario_asignado=ctx["usuario"],
            procesada=True,
            expediente__origen="PRIVADO",
        )
        .select_related("expediente")
        .prefetch_related(
            Prefetch(
                "expediente__movimientos",
                queryset=_movimientos_ordenados(),
                to_attr="movimientos_recientes",
            ),
        )
        .order_by("-detectada_en", "-id"),
    )
    ctx.update(
        {
            "titulo": "Novedades",
            "novedades": novedades,
            "grupos_novedades": _agrupar_novedades_por_fecha(novedades),
        },
    )
    return render(request, "siped/movil/novedades.html", ctx)


@require_POST
@movel_login_required
def movel_marcar_novedades(request):
    """Marca las novedades como vistas y vuelve a la pestaña móvil."""
    NovedadSIPED.objects.filter(
        usuario_asignado=request.session["siped_username"],
        vista=False,
    ).update(vista=True)
    messages.success(request, "Novedades marcadas como vistas.")
    return redirect("siped:movel_novedades")


@movel_login_required
def movel_sincronizar(request):
    """Estado de las fases y accesos para ejecutarlas."""
    ctx = _contexto_movil(request)
    ctx["titulo"] = "Sincronizar"
    return render(request, "siped/movil/sincronizar.html", ctx)


@siped_login_required
def movel_fragmento_fase(request, nombre_fase):
    """Estado de una fase para el auto-refresco de la PWA."""
    if nombre_fase not in ETIQUETAS_FASES_MOVIL:
        mensaje = f"Fase móvil desconocida: {nombre_fase}"
        raise Http404(mensaje)

    nombre_real = MAPA_FASES[nombre_fase]
    usuario = request.session["siped_username"]
    estado = gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(usuario, nombre_real),
        usuario,
        nombre_real,
    )
    contexto = {
        "clave": nombre_fase,
        "titulo": ETIQUETAS_FASES_MOVIL[nombre_fase],
        "descripcion": DESCRIPCIONES_FASES_MOVIL.get(nombre_fase, ""),
        "estado": estado,
    }
    response = render(request, "siped/movil/_fase.html", contexto)

    if estado.get("sesion_expirada"):
        _limpiar_sesion_siped(request)
        response["HX-Redirect"] = reverse("siped:movel_login")
    elif estado.get("recargar"):
        response["HX-Refresh"] = "true"

    return response


@movel_login_required
def movel_perfil(request):
    """Perfil: sesión de la intranet y notificaciones push."""
    ctx = _contexto_movil(request)
    ctx.update(
        {
            "titulo": "Perfil",
            "sesion": ctx["sesion_siped"],
            "suscripciones_push": SuscripcionPush.objects.filter(
                usuario=ctx["usuario"],
                activa=True,
            ).count(),
            "vapid_public_key": settings.VAPID_PUBLIC_KEY,
            "push_configurado": bool(
                settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY,
            ),
        },
    )
    return render(request, "siped/movil/perfil.html", ctx)


@siped_login_required
def movel_sesion(request):
    """Estado rápido de la sesión de la intranet."""
    usuario = request.session.get("siped_username")
    ses = SesionSIPED.objects.filter(username_intranet=usuario).first()
    return JsonResponse(
        {
            "usuario": usuario,
            "sesion_activa": bool(
                ses and ses.estado == SesionSIPED.Estado.ACTIVA,
            ),
            "ultimo_polling": str(ses.ultimo_polling)
            if ses and ses.ultimo_polling
            else None,
        },
    )


@requiere_funcion(Funcion.SIPED.value)
def movel_push_suscribir(request):
    """Registra la suscripción push de este dispositivo."""
    exigir_funcion_externa(
        request,
        Funcion.SIPED.value,
        request.session.get("siped_username"),
    )
    return suscribir_push(request)


@requiere_funcion(Funcion.SIPED.value)
def movel_push_desuscribir(request):
    """Elimina la suscripción push de este dispositivo."""
    exigir_funcion_externa(
        request,
        Funcion.SIPED.value,
        request.session.get("siped_username"),
    )
    return desuscribir_push(request)


@requiere_funcion(Funcion.SIPED.value)
def movel_push_test(request):
    """Envía una notificación de prueba a los dispositivos del usuario."""
    exigir_funcion_externa(
        request,
        Funcion.SIPED.value,
        request.session.get("siped_username"),
    )
    return enviar_push_test(request)


def _archivo_estatico(ruta: str, content_type: str):
    encontrado = finders.find(ruta)
    if not encontrado:
        raise Http404
    return FileResponse(Path(encontrado).open("rb"), content_type=content_type)


@requiere_funcion(Funcion.SIPED.value)
def movel_manifest(request):
    """Sirve el manifest con su MIME correcto."""
    return _archivo_estatico(
        "siped/movil/manifest.webmanifest",
        "application/manifest+json",
    )


@requiere_funcion(Funcion.SIPED.value)
def movel_service_worker(request):
    """Sirve el SW desde /siped/ para que pueda controlar toda la app."""
    response = _archivo_estatico(
        "siped/movil/js/sw.js",
        "text/javascript; charset=utf-8",
    )
    response["Service-Worker-Allowed"] = "/siped/"
    response["Cache-Control"] = "no-cache"
    return response
