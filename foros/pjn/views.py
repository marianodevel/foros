"""Vistas de la aplicación PJN (SCW v3.3.0).

La autenticación del PJN es independiente del usuario de Django, igual que en
SIPED. Solo se bloquea el acceso a usuarios de tipo cliente que hayan iniciado
sesión en Django.
"""

from __future__ import annotations

import csv
import logging
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse
from django.http import Http404
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from foros.core.espejo import obtener_sistema
from foros.core.models import CuentaExterna
from foros.core.permisos import causas_visibles

from . import gestor_tareas
from .auth import autenticar_en_pjn
from .constants import CODIGO_PJN
from .constants import NOMBRE_PJN
from .exceptions import ErrorPJN
from .exceptions import RateLimitPJN
from .exceptions import SesionPJNExpirada
from .forms import LoginPJNForm
from .forms import SincronizacionIndividualPJNForm
from .models import ActuacionPJN
from .models import DocumentoConsolidadoPJN
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN
from .services import consolidar_expediente_pjn
from .services import crear_cliente_desde_sesion
from .services import guardar_sesion_pjn
from .services import marcar_sesion_expirada
from .services import obtener_o_descargar_pdf_actuacion
from .services import obtener_sesion_activa
from .tasks import descargar_documentos_todos_pjn_task
from .tasks import descargar_pdfs_expediente_pjn_task
from .tasks import sincronizacion_individual_pjn_task
from .tasks import sincronizar_actuaciones_pjn_task
from .tasks import sincronizar_expedientes_pjn_task

logger = logging.getLogger(__name__)

MAPA_FASES = {
    "fase_expedientes": "sincronizar_expedientes",
    "fase_actuaciones": "sincronizar_actuaciones",
    "fase_documentos": "descargar_documentos",
    "fase_individual": "sincronizacion_individual",
}

_ESTADOS_ACTIVOS = ("PENDING", "STARTED", "RETRY", "PROGRESS")


def _bloquear_cliente(request) -> None:
    if request.user.is_authenticated and request.user.es_cliente:
        raise PermissionDenied


def _es_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def pjn_login_required(view_func):
    """Exige sesión activa de PJN (independiente del login de Django)."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        _bloquear_cliente(request)
        if "pjn_cuit" not in request.session:
            messages.warning(
                request,
                "Por favor, iniciá sesión en PJN para acceder a esta página.",
            )
            if _es_htmx(request):
                response = render(request, "pjn/_fragmento_mensajes.html")
                response["HX-Redirect"] = reverse("pjn:login")
                return response
            return redirect("pjn:login")
        return view_func(request, *args, **kwargs)

    return _wrapped


def _limpiar_sesion_local(request) -> None:
    cuit = request.session.pop("pjn_cuit", None)
    request.session.modified = True
    if cuit:
        marcar_sesion_expirada(cuit)


def _sesion_remota_valida(cuit: str) -> bool:
    try:
        sesion = obtener_sesion_activa(cuit)
        cliente = crear_cliente_desde_sesion(sesion)
        cliente.obtener_info_usuario()
    except SesionPJNExpirada:
        marcar_sesion_expirada(cuit)
        return False
    except ErrorPJN:
        # Ante fallos transitorios de red no cerramos la sesión local.
        return True
    return True


def _estado_fase(cuit: str, id_fase: str) -> dict:
    nombre_real = MAPA_FASES.get(id_fase, id_fase)
    return gestor_tareas.obtener_estado_tarea(
        gestor_tareas.obtener_id_tarea(cuit, nombre_real),
        cuit,
        nombre_real,
    )


def _respuesta_tarea_iniciada(request, id_fase: str, redirect_to: str):
    if _es_htmx(request):
        response = render(request, "pjn/_fragmento_mensajes.html")
        response["HX-Trigger"] = f"actualizar_estado_{id_fase}"
        return response
    return redirect(redirect_to)


def _respuesta_aviso_htmx(request, redirect_to: str):
    if _es_htmx(request):
        return render(request, "pjn/_fragmento_mensajes.html")
    return redirect(redirect_to)


def _fase_en_curso(cuit: str, id_fase: str) -> bool:
    estado = _estado_fase(cuit, id_fase)
    return estado["estado"] in _ESTADOS_ACTIVOS


def _listar_consolidados(cuit: str) -> list[DocumentoConsolidadoPJN]:
    return list(
        DocumentoConsolidadoPJN.objects.filter(
            expediente__cuit_usuario=cuit,
        )
        .select_related("expediente")
        .order_by("-fecha_creacion"),
    )


def login_view(request):
    """Autenticación contra Keycloak SSO del PJN con PKCE S256."""
    _bloquear_cliente(request)
    renovar = "renovar" in request.GET

    cuit_actual = request.session.get("pjn_cuit")
    if cuit_actual and not renovar:
        if _sesion_remota_valida(cuit_actual):
            return redirect("pjn:indice")
        _limpiar_sesion_local(request)
        messages.warning(
            request,
            "La sesión del PJN expiró. Ingresá tus credenciales nuevamente.",
        )
    elif renovar:
        _limpiar_sesion_local(request)

    form = LoginPJNForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cuit = form.cleaned_data["cuit"]
        password = form.cleaned_data["password"]
        try:
            datos_sesion = autenticar_en_pjn(cuit, password)
        except ErrorPJN as exc:
            logger.warning("Error técnico al autenticar en PJN: %s", exc)
            messages.error(request, str(exc))
            datos_sesion = None
        else:
            if datos_sesion:
                request.session.cycle_key()
                cuit_sesion = datos_sesion["cuit"]
                request.session["pjn_cuit"] = cuit_sesion
                guardar_sesion_pjn(cuit_sesion, datos_sesion)
                if request.user.is_authenticated and not request.user.es_cliente:
                    CuentaExterna.objects.get_or_create(
                        sistema=obtener_sistema(CODIGO_PJN, nombre=NOMBRE_PJN),
                        identificador=cuit_sesion,
                        defaults={"usuario": request.user, "activo": True},
                    )
                messages.success(
                    request,
                    f"Sesión de PJN iniciada para {cuit_sesion}.",
                )
                return redirect("pjn:indice")
            messages.error(
                request,
                "Error de autenticación. CUIT o contraseña incorrectos.",
            )

    return render(request, "pjn/login.html", {"form": form})


@require_POST
def logout_view(request):
    """Desconecta la sesión del PJN sin cerrar la sesión de Django."""
    _bloquear_cliente(request)
    _limpiar_sesion_local(request)
    messages.info(request, "Sesión de PJN desconectada.")
    return redirect("pjn:login")


def _contexto_base_pjn(cuit: str, tab_activa: str) -> dict:
    sesion = SesionPJN.objects.filter(cuit=cuit).first()
    return {
        "cuit": cuit,
        "sesion": sesion,
        "sesion_activa": (
            True if sesion is None else sesion.estado == SesionPJN.Estado.ACTIVA
        ),
        "ultimo_polling": sesion.ultimo_polling if sesion else None,
        "total_novedades": NovedadPJN.objects.filter(
            cuit_usuario=cuit,
            vista=False,
        ).count(),
        "tab_activa": tab_activa,
    }


@pjn_login_required
def indice(request):
    """Pestaña de expedientes sincronizados desde el PJN."""
    cuit = request.session["pjn_cuit"]
    busqueda = request.GET.get("q", "").strip()
    solo_favoritos = request.GET.get("favoritos") == "1"

    base_qs = ExpedientePJN.objects.filter(cuit_usuario=cuit).select_related(
        "documento_consolidado",
    )
    total_expedientes = base_qs.count()
    existe_expedientes = total_expedientes > 0
    expedientes = base_qs.order_by("-fecha_ult_actuacion", "clave")
    if busqueda:
        expedientes = expedientes.filter(
            Q(clave__icontains=busqueda) | Q(caratula__icontains=busqueda),
        )
    if solo_favoritos:
        expedientes = expedientes.filter(es_favorito=True)

    contexto = {
        **_contexto_base_pjn(cuit, "expedientes"),
        "expedientes": list(expedientes),
        "existe_expedientes": existe_expedientes,
        "total_expedientes": total_expedientes,
        "busqueda": busqueda,
        "solo_favoritos": solo_favoritos,
        "filtro_activo": bool(busqueda or solo_favoritos),
    }
    return render(request, "pjn/indice.html", contexto)


@pjn_login_required
def novedades(request):
    """Pestaña de novedades detectadas por el polling automático del PJN."""
    cuit = request.session["pjn_cuit"]
    items = list(
        NovedadPJN.objects.filter(cuit_usuario=cuit)
        .select_related("expediente")
        .order_by("-detectada_en")[:50],
    )
    contexto = {
        **_contexto_base_pjn(cuit, "novedades"),
        "novedades": items,
    }
    return render(request, "pjn/novedades.html", contexto)


@pjn_login_required
def sincronizar(request):
    """Pestaña de sincronización y descarga/consolidación de PDFs del PJN."""
    cuit = request.session["pjn_cuit"]
    total_expedientes = ExpedientePJN.objects.filter(cuit_usuario=cuit).count()
    estados_tareas = {
        id_fase: _estado_fase(cuit, id_fase) for id_fase in MAPA_FASES
    }
    contexto = {
        **_contexto_base_pjn(cuit, "sincronizacion"),
        "existe_expedientes": total_expedientes > 0,
        "total_expedientes": total_expedientes,
        "estados_tareas": estados_tareas,
        "form_individual": SincronizacionIndividualPJNForm(cuit=cuit),
        "documentos_consolidados": _listar_consolidados(cuit),
    }
    return render(request, "pjn/sincronizar.html", contexto)


@pjn_login_required
@require_POST
def sincronizar_expedientes(request):
    """Encola la sincronización de expedientes relacionados y favoritos."""
    cuit = request.session["pjn_cuit"]
    id_fase = "fase_expedientes"
    if _fase_en_curso(cuit, id_fase):
        messages.warning(
            request,
            "La sincronización de expedientes ya está en curso.",
        )
        return _respuesta_aviso_htmx(request, "pjn:sincronizar")

    incluir_fuera = request.POST.get("incluir_fuera_de_tramite") == "1"
    incluir_favoritos = request.POST.get("incluir_favoritos", "1") == "1"
    tarea = sincronizar_expedientes_pjn_task.delay(
        cuit,
        incluir_fuera_de_tramite=incluir_fuera,
        incluir_favoritos=incluir_favoritos,
    )
    gestor_tareas.registrar_tarea_iniciada(cuit, MAPA_FASES[id_fase], tarea.id)
    messages.success(
        request,
        "Se encoló la sincronización de expedientes del PJN.",
    )
    return _respuesta_tarea_iniciada(request, id_fase, "pjn:sincronizar")


@pjn_login_required
@require_POST
def sincronizar_actuaciones(request):
    """Encola la sincronización de actuaciones de todos los expedientes."""
    cuit = request.session["pjn_cuit"]
    id_fase = "fase_actuaciones"
    if _fase_en_curso(cuit, id_fase):
        messages.warning(
            request,
            "La sincronización de actuaciones ya está en curso.",
        )
        return _respuesta_aviso_htmx(request, "pjn:sincronizar")

    tarea = sincronizar_actuaciones_pjn_task.delay(cuit)
    gestor_tareas.registrar_tarea_iniciada(cuit, MAPA_FASES[id_fase], tarea.id)
    messages.success(
        request,
        "Se encoló la sincronización de actuaciones del PJN.",
    )
    return _respuesta_tarea_iniciada(request, id_fase, "pjn:sincronizar")


@pjn_login_required
@require_POST
def descargar_documentos_todos(request):
    """Encola la descarga de PDFs faltantes y consolidación de todos los exp."""
    cuit = request.session["pjn_cuit"]
    id_fase = "fase_documentos"
    if _fase_en_curso(cuit, id_fase):
        messages.warning(
            request,
            "La descarga de documentos ya está en curso.",
        )
        return _respuesta_aviso_htmx(request, "pjn:sincronizar")

    tarea = descargar_documentos_todos_pjn_task.delay(cuit)
    gestor_tareas.registrar_tarea_iniciada(cuit, MAPA_FASES[id_fase], tarea.id)
    messages.success(
        request,
        "Se encoló la descarga y consolidación de PDFs del PJN.",
    )
    return _respuesta_tarea_iniciada(request, id_fase, "pjn:sincronizar")


@pjn_login_required
@require_POST
def iniciar_descarga_individual(request):
    """Sincroniza actuaciones, baja PDFs faltantes y consolida un expediente."""
    cuit = request.session["pjn_cuit"]
    id_fase = "fase_individual"
    form = SincronizacionIndividualPJNForm(request.POST, cuit=cuit)
    if not form.is_valid():
        messages.warning(request, "Debe seleccionar un expediente válido.")
        return _respuesta_aviso_htmx(request, "pjn:sincronizar")

    if _fase_en_curso(cuit, id_fase):
        messages.warning(request, "Actualización individual en curso. Aguardá.")
        return _respuesta_aviso_htmx(request, "pjn:sincronizar")

    expediente = form.cleaned_data["expediente_seleccionado"]
    tarea = sincronizacion_individual_pjn_task.delay(cuit, expediente.pk)
    gestor_tareas.registrar_tarea_iniciada(cuit, MAPA_FASES[id_fase], tarea.id)
    messages.success(
        request,
        f"Actualizando y consolidando {expediente.clave} en segundo plano...",
    )
    return _respuesta_tarea_iniciada(request, id_fase, "pjn:sincronizar")


@pjn_login_required
@require_POST
def sincronizar_expediente(request, pk: int):
    """Encola la sincronización de actuaciones de un expediente puntual."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    id_fase = "fase_individual"
    destino = reverse("pjn:expediente_detalle", args=[expediente.pk])
    if _fase_en_curso(cuit, id_fase):
        messages.warning(
            request,
            "Ya hay una actualización individual en curso. Aguardá a que finalice.",
        )
        return _respuesta_aviso_htmx(request, destino)

    tarea = sincronizar_actuaciones_pjn_task.delay(cuit, expediente_pk=expediente.pk)
    gestor_tareas.registrar_tarea_iniciada(cuit, MAPA_FASES[id_fase], tarea.id)
    messages.success(
        request,
        f"Se encoló la actualización de actuaciones para {expediente.clave}.",
    )
    return _respuesta_tarea_iniciada(request, id_fase, destino)


@pjn_login_required
@require_POST
def descargar_pdfs_expediente(request, pk: int):
    """Encola la descarga controlada y consolidación de PDFs de un expediente."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    id_fase = "fase_individual"
    destino = reverse("pjn:expediente_detalle", args=[expediente.pk])
    if _fase_en_curso(cuit, id_fase):
        messages.warning(
            request,
            "Ya hay una descarga individual en curso. Aguardá a que finalice.",
        )
        return _respuesta_aviso_htmx(request, destino)

    tarea = descargar_pdfs_expediente_pjn_task.delay(cuit, expediente.pk)
    gestor_tareas.registrar_tarea_iniciada(cuit, MAPA_FASES[id_fase], tarea.id)
    messages.success(
        request,
        f"Se encoló la descarga y consolidación de PDFs para {expediente.clave}.",
    )
    return _respuesta_tarea_iniciada(request, id_fase, destino)


@pjn_login_required
@require_POST
def consolidar_expediente(request, pk: int):
    """Reconstruye el PDF consolidado usando únicamente los PDFs ya cacheados."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    doc = consolidar_expediente_pjn(expediente, forzar=True)
    if doc is None:
        messages.warning(
            request,
            "No hay PDFs descargados localmente para consolidar este expediente.",
        )
    elif doc.es_parcial:
        messages.info(
            request,
            f"Consolidado parcial generado ({doc.cantidad_documentos}/"
            f"{doc.total_documentos_expediente} PDFs).",
        )
    else:
        messages.success(
            request,
            f"PDF consolidado generado con {doc.cantidad_documentos} documento(s).",
        )
    return redirect("pjn:expediente_detalle", pk=expediente.pk)


@pjn_login_required
@require_POST
def marcar_novedades_vistas(request):
    """Marca como vistas todas las novedades pendientes del CUIT conectado."""
    cuit = request.session["pjn_cuit"]
    NovedadPJN.objects.filter(cuit_usuario=cuit, vista=False).update(vista=True)
    messages.success(request, "Novedades marcadas como vistas.")
    return redirect("pjn:novedades")


@pjn_login_required
@require_POST
def limpiar_novedades(request):
    """Elimina el historial de novedades del CUIT conectado."""
    cuit = request.session["pjn_cuit"]
    NovedadPJN.objects.filter(cuit_usuario=cuit).delete()
    messages.info(request, "Historial de novedades limpiado.")
    return redirect("pjn:novedades")


@pjn_login_required
def fragmento_estado(request, nombre_fase: str):
    """Devuelve el estado HTMX de una fase de sincronización o descarga."""
    cuit = request.session["pjn_cuit"]
    estado = _estado_fase(cuit, nombre_fase)

    if estado.get("sesion_expirada"):
        _limpiar_sesion_local(request)
        messages.warning(
            request,
            estado.get("resultado") or SesionPJNExpirada.MENSAJE_POR_DEFECTO,
        )
        response = render(request, "pjn/_fragmento_mensajes.html")
        response["HX-Redirect"] = reverse("pjn:login")
        return response

    response = render(
        request,
        "pjn/_fragmento_estado.html",
        {"id_fase": nombre_fase, "estado": estado},
    )
    if estado.get("recargar"):
        if nombre_fase == "fase_expedientes":
            response["HX-Refresh"] = "true"
        else:
            response["HX-Trigger"] = "actualizar_listas"
    return response


@pjn_login_required
@require_POST
def cancelar_tarea(request, nombre_fase: str):
    """Revoca la tarea en ejecución de la fase indicada."""
    cuit = request.session["pjn_cuit"]
    nombre_real = MAPA_FASES.get(nombre_fase, nombre_fase)
    gestor_tareas.cancelar_tarea(cuit, nombre_real)
    return render(
        request,
        "pjn/_fragmento_estado.html",
        {
            "id_fase": nombre_fase,
            "estado": {"estado": "REVOKED", "resultado": "Cancelado por el usuario."},
        },
    )


@pjn_login_required
@require_POST
def resetear_estado(request, nombre_fase: str):
    """Oculta el aviso de resultado limpiando la clave de caché de la fase."""
    cuit = request.session["pjn_cuit"]
    nombre_real = MAPA_FASES.get(nombre_fase, nombre_fase)
    gestor_tareas.resetear_id_tarea(cuit, nombre_real)
    return render(
        request,
        "pjn/_fragmento_estado.html",
        {
            "id_fase": nombre_fase,
            "estado": {"estado": "IDLE", "resultado": "En espera"},
        },
    )


@pjn_login_required
def fragmento_pdfs(request):
    """Renderiza el listado HTMX de PDFs consolidados disponibles."""
    cuit = request.session["pjn_cuit"]
    return render(
        request,
        "pjn/_fragmento_pdfs.html",
        {"documentos_consolidados": _listar_consolidados(cuit)},
    )


@pjn_login_required
def exportar_expedientes_csv(request):
    """Exporta los expedientes sincronizados del CUIT en CSV UTF-8 con BOM."""
    cuit = request.session["pjn_cuit"]
    expedientes = ExpedientePJN.objects.filter(cuit_usuario=cuit).order_by(
        "-fecha_ult_actuacion",
        "clave",
    )
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="expedientes_pjn_{cuit}.csv"'
    )
    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow(
        [
            "Clave",
            "Carátula",
            "Situación",
            "Cámara",
            "Dependencia",
            "Última actuación",
            "Favorito",
            "Fuera de trámite",
        ],
    )
    for exp in expedientes:
        writer.writerow(
            [
                exp.clave,
                exp.caratula,
                exp.situacion,
                exp.camara_descripcion or exp.camara_abreviatura,
                exp.oficina_descripcion,
                exp.fecha_ult_actuacion.strftime("%d/%m/%Y")
                if exp.fecha_ult_actuacion
                else "",
                "Sí" if exp.es_favorito else "No",
                "Sí" if exp.fuera_de_tramite else "No",
            ],
        )
    return response


@pjn_login_required
def expediente_detalle(request, pk: int):
    """Muestra el detalle, PDFs y actuaciones de un expediente PJN."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    actuaciones = list(expediente.actuaciones.ordenadas_por_fecha())
    con_documento = [act for act in actuaciones if act.tiene_documento]
    total_cacheados = sum(1 for act in con_documento if act.pdf_cacheado)
    doc = DocumentoConsolidadoPJN.objects.filter(expediente=expediente).first()
    documento_consolidado = doc if doc and doc.archivo_disponible else None

    return render(
        request,
        "pjn/expediente_detalle.html",
        {
            **_contexto_base_pjn(cuit, "expedientes"),
            "expediente": expediente,
            "actuaciones": actuaciones,
            "documento_consolidado": documento_consolidado,
            "total_con_documento": len(con_documento),
            "total_cacheados": total_cacheados,
            "estado_individual": _estado_fase(cuit, "fase_individual"),
        },
    )


def _puede_descargar_expediente(request, expediente: ExpedientePJN) -> bool:
    if request.user.is_authenticated and request.user.es_cliente:
        return False
    cuit_sesion = request.session.get("pjn_cuit")
    if cuit_sesion and cuit_sesion == expediente.cuit_usuario:
        return True
    if request.user.is_authenticated:
        return causas_visibles(request.user).filter(
            sistema__codigo=CODIGO_PJN,
            referencia_externa=str(expediente.pjn_id),
        ).exists()
    return False


def _puede_descargar_actuacion(request, actuacion: ActuacionPJN) -> bool:
    return _puede_descargar_expediente(request, actuacion.expediente)


def descargar_consolidado(request, pk: int):
    """Sirve un PDF consolidado verificando permisos de PJN o de causa visible."""
    _bloquear_cliente(request)
    doc = get_object_or_404(
        DocumentoConsolidadoPJN.objects.select_related("expediente"),
        pk=pk,
    )
    if not _puede_descargar_expediente(request, doc.expediente):
        raise PermissionDenied
    if not doc.archivo_disponible:
        msg = "El archivo consolidado no está disponible."
        raise Http404(msg)

    return FileResponse(
        doc.archivo.open("rb"),
        content_type="application/pdf",
        as_attachment=True,
        filename=doc.nombre_original,
    )


def descargar_consolidado_por_expediente(request, pk: int):
    """Sirve el PDF consolidado de un expediente o avisa si aún no existe."""
    _bloquear_cliente(request)
    expediente = get_object_or_404(ExpedientePJN, pk=pk)
    if not _puede_descargar_expediente(request, expediente):
        raise PermissionDenied

    doc = DocumentoConsolidadoPJN.objects.filter(expediente=expediente).first()
    if not doc or not doc.archivo_disponible:
        messages.warning(
            request,
            f"Todavía no hay un PDF consolidado para {expediente.clave}.",
        )
        return redirect("pjn:expediente_detalle", pk=expediente.pk)

    return FileResponse(
        doc.archivo.open("rb"),
        content_type="application/pdf",
        as_attachment=True,
        filename=doc.nombre_original,
    )


def descargar_pdf_actuacion(request, pk: int):
    """Sirve el PDF cacheado de una actuación, descargándolo bajo demanda."""
    _bloquear_cliente(request)
    actuacion = get_object_or_404(
        ActuacionPJN.objects.select_related("expediente"),
        pk=pk,
    )
    if not _puede_descargar_actuacion(request, actuacion):
        raise PermissionDenied

    try:
        actuacion, _ = obtener_o_descargar_pdf_actuacion(actuacion)
    except SesionPJNExpirada:
        messages.warning(
            request,
            "La sesión del PJN expiró. Renovala para descargar el PDF.",
        )
        return redirect("pjn:login")
    except RateLimitPJN:
        messages.warning(
            request,
            "El PJN limitó temporalmente la descarga de documentos. "
            "Intentá nuevamente en unos minutos.",
        )
        referer = request.META.get("HTTP_REFERER")
        return redirect(referer or "pjn:indice")
    except ErrorPJN as exc:
        messages.error(request, f"No se pudo descargar el PDF: {exc}")
        referer = request.META.get("HTTP_REFERER")
        return redirect(referer or "pjn:indice")

    filename = actuacion.nombre_pdf or f"pjn_{actuacion.pjn_id}.pdf"
    return FileResponse(
        actuacion.archivo_pdf.open("rb"),
        content_type="application/pdf",
        as_attachment=False,
        filename=filename,
    )
