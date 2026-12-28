"""Vistas de la aplicación PJN (SCW v3.3.0).

La autenticación del PJN es independiente del usuario de Django, igual que en
SIPED. Solo se bloquea el acceso a usuarios de tipo cliente que hayan iniciado
sesión en Django.
"""

from __future__ import annotations

import logging
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.views.decorators.http import require_POST

from foros.core.funciones import exigir_funcion_externa
from foros.core.funciones import requiere_funcion
from foros.core.funciones_catalogo import Funcion
from foros.core.permisos import causas_visibles

from .auth import autenticar_en_pjn
from .auth import normalizar_cuit
from .constants import CODIGO_PJN
from .exceptions import ErrorPJN
from .exceptions import RateLimitPJN
from .exceptions import SesionPJNExpirada
from .forms import LoginPJNForm
from .models import ActuacionPJN
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN
from .services import crear_cliente_desde_sesion
from .services import guardar_sesion_pjn
from .services import marcar_sesion_expirada
from .services import obtener_o_descargar_pdf_actuacion
from .services import obtener_sesion_activa
from .tasks import descargar_pdfs_expediente_pjn_task
from .tasks import sincronizar_actuaciones_pjn_task
from .tasks import sincronizar_expedientes_pjn_task

logger = logging.getLogger(__name__)


def _bloquear_cliente(request) -> None:
    if request.user.is_authenticated and request.user.es_cliente:
        raise PermissionDenied


def pjn_login_required(view_func):
    """Exige sesión activa de PJN (independiente del login de Django)."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        exigir_funcion_externa(
            request,
            Funcion.PJN.value,
            request.session.get("pjn_cuit"),
        )
        _bloquear_cliente(request)
        if "pjn_cuit" not in request.session:
            messages.warning(
                request,
                "Por favor, iniciá sesión en PJN para acceder a esta página.",
            )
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


@requiere_funcion(Funcion.PJN.value)
def login_view(request):
    """Autenticación contra Keycloak SSO del PJN con PKCE S256."""
    exigir_funcion_externa(
        request,
        Funcion.PJN.value,
        request.session.get("pjn_cuit"),
    )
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
        exigir_funcion_externa(request, Funcion.PJN.value, normalizar_cuit(cuit))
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


@requiere_funcion(Funcion.PJN.value)
@require_POST
def logout_view(request):
    """Desconecta la sesión del PJN sin cerrar la sesión de Django."""
    _bloquear_cliente(request)
    _limpiar_sesion_local(request)
    messages.info(request, "Sesión de PJN desconectada.")
    return redirect("pjn:login")


@pjn_login_required
def indice(request):
    """Panel principal de sincronización y expedientes del PJN."""
    cuit = request.session["pjn_cuit"]
    sesion = SesionPJN.objects.filter(cuit=cuit).first()
    busqueda = request.GET.get("q", "").strip()
    solo_favoritos = request.GET.get("favoritos") == "1"

    expedientes = ExpedientePJN.objects.filter(cuit_usuario=cuit).order_by(
        "-fecha_ult_actuacion",
        "clave",
    )
    if busqueda:
        expedientes = expedientes.filter(
            Q(clave__icontains=busqueda) | Q(caratula__icontains=busqueda),
        )
    if solo_favoritos:
        expedientes = expedientes.filter(es_favorito=True)

    novedades = list(
        NovedadPJN.objects.filter(cuit_usuario=cuit, vista=False)
        .select_related("expediente")
        .order_by("-detectada_en")[:20],
    )

    contexto = {
        "cuit": cuit,
        "sesion": sesion,
        "sesion_activa": (
            True if sesion is None else sesion.estado == SesionPJN.Estado.ACTIVA
        ),
        "expedientes": list(expedientes),
        "novedades": novedades,
        "busqueda": busqueda,
        "solo_favoritos": solo_favoritos,
    }
    return render(request, "pjn/indice.html", contexto)


@pjn_login_required
@require_POST
def sincronizar_expedientes(request):
    """Encola la sincronización de expedientes relacionados y favoritos."""
    cuit = request.session["pjn_cuit"]
    incluir_fuera = request.POST.get("incluir_fuera_de_tramite") == "1"
    incluir_favoritos = request.POST.get("incluir_favoritos", "1") == "1"
    sincronizar_expedientes_pjn_task.delay(
        cuit,
        incluir_fuera_de_tramite=incluir_fuera,
        incluir_favoritos=incluir_favoritos,
    )
    messages.success(
        request,
        "Se encoló la sincronización de expedientes del PJN.",
    )
    return redirect("pjn:indice")


@pjn_login_required
@require_POST
def sincronizar_actuaciones(request):
    """Encola la sincronización de actuaciones de todos los expedientes."""
    cuit = request.session["pjn_cuit"]
    sincronizar_actuaciones_pjn_task.delay(cuit)
    messages.success(
        request,
        "Se encoló la sincronización de actuaciones del PJN.",
    )
    return redirect("pjn:indice")


@pjn_login_required
@require_POST
def sincronizar_expediente(request, pk: int):
    """Encola la sincronización de actuaciones de un expediente puntual."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    sincronizar_actuaciones_pjn_task.delay(cuit, expediente_pk=expediente.pk)
    messages.success(
        request,
        f"Se encoló la actualización de actuaciones para {expediente.clave}.",
    )
    return redirect("pjn:expediente_detalle", pk=expediente.pk)


@pjn_login_required
@require_POST
def descargar_pdfs_expediente(request, pk: int):
    """Encola la descarga controlada de PDFs de un expediente."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    descargar_pdfs_expediente_pjn_task.delay(cuit, expediente.pk)
    messages.success(
        request,
        f"Se encoló la descarga de PDFs para {expediente.clave}.",
    )
    return redirect("pjn:expediente_detalle", pk=expediente.pk)


@pjn_login_required
@require_POST
def marcar_novedades_vistas(request):
    """Marca como vistas todas las novedades pendientes del CUIT conectado."""
    cuit = request.session["pjn_cuit"]
    NovedadPJN.objects.filter(cuit_usuario=cuit, vista=False).update(vista=True)
    messages.success(request, "Novedades marcadas como vistas.")
    return redirect("pjn:indice")


@pjn_login_required
def expediente_detalle(request, pk: int):
    """Muestra el detalle y actuaciones de un expediente PJN."""
    cuit = request.session["pjn_cuit"]
    expediente = get_object_or_404(ExpedientePJN, pk=pk, cuit_usuario=cuit)
    actuaciones = list(expediente.actuaciones.ordenadas_por_fecha())
    return render(
        request,
        "pjn/expediente_detalle.html",
        {
            "cuit": cuit,
            "expediente": expediente,
            "actuaciones": actuaciones,
        },
    )


def _puede_descargar_actuacion(request, actuacion: ActuacionPJN) -> bool:
    if request.user.is_authenticated and request.user.es_cliente:
        return False
    cuit_sesion = request.session.get("pjn_cuit")
    if cuit_sesion and cuit_sesion == actuacion.expediente.cuit_usuario:
        return True
    if request.user.is_authenticated:
        return causas_visibles(request.user).filter(
            sistema__codigo=CODIGO_PJN,
            referencia_externa=str(actuacion.expediente.pjn_id),
        ).exists()
    return False


@requiere_funcion(Funcion.PJN.value)
def descargar_pdf_actuacion(request, pk: int):
    """Sirve el PDF cacheado de una actuación, descargándolo bajo demanda."""
    _bloquear_cliente(request)
    actuacion = get_object_or_404(
        ActuacionPJN.objects.select_related("expediente"),
        pk=pk,
    )
    exigir_funcion_externa(
        request,
        Funcion.PJN.value,
        actuacion.expediente.cuit_usuario,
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
