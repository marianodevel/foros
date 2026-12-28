"""Vistas transversales al proyecto Foros (no pertenecen a ninguna app específica)."""

from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.shortcuts import redirect
from django.shortcuts import render
from django.utils import timezone

from foros.agenda.calendario import construir_dia
from foros.agenda.calendario import construir_mes
from foros.agenda.calendario import mes_desde
from foros.agenda.fechas import parsear_fecha
from foros.core.constants import ColorTablero
from foros.core.funciones import funciones_activas
from foros.core.funciones_catalogo import Funcion
from foros.core.models import CeldaTablero
from foros.core.permisos import causas_visibles
from foros.core.permisos import tiene_permiso
from foros.core.sistemas import estados_dashboard
from foros.users.permisos_catalogo import PermisoEstudio


def home_view(request):
    """Portada pública o redirección al dashboard/causas según tipo de usuario."""
    if request.user.is_authenticated:
        if request.user.es_cliente:
            return redirect("core:causa_lista")
        return redirect("dashboard")
    return render(request, "pages/home.html")


@login_required
def dashboard_view(request):
    """
    Dashboard general del estudio. Agrega información de todas las apps
    del proyecto en una vista unificada de estado operativo.
    """
    if request.user.es_cliente:
        return redirect("core:causa_lista")

    activas = funciones_activas(request.user.estudio)
    causas_activa = Funcion.CAUSAS.value in activas
    tablero_activo = Funcion.TABLERO.value in activas
    agenda_activa = Funcion.AGENDA.value in activas

    if causas_activa:
        causas = causas_visibles(request.user)
        total_causas = causas.count()
        causas_recientes = list(
            causas.select_related("juzgado").order_by(
                F("fecha_ult_mov").desc(nulls_last=True),
                "-actualizado",
                "-id",
            )[:8],
        )
    else:
        causas = None
        total_causas = 0
        causas_recientes = []

    if (
        tablero_activo
        and causas is not None
        and tiene_permiso(request.user, PermisoEstudio.TABLERO_VER.value)
    ):
        pendientes_qs = (
            CeldaTablero.objects.filter(
                causa__in=causas,
                causa__inactiva_tablero=False,
                color=ColorTablero.ROJO,
            )
            .select_related("causa")
            .order_by(F("fecha").asc(nulls_last=True), "orden", "id")
        )
    else:
        pendientes_qs = CeldaTablero.objects.none()
    total_pendientes_tablero = pendientes_qs.count()
    pendientes_tablero = list(pendientes_qs[:6])

    if agenda_activa:
        fecha = parsear_fecha(request.GET.get("fecha")) or timezone.localdate()
        mes = request.GET.get("mes")
        if not mes and request.GET.get("fecha"):
            mes = fecha.strftime("%Y-%m")
        calendario = construir_mes(
            *mes_desde(mes),
            request.user,
            fecha_seleccionada=fecha,
        )
        agenda_dia = construir_dia(request.user, fecha)
    else:
        calendario = None
        agenda_dia = None

    context = {
        "calendario": calendario,
        "agenda_dia": agenda_dia,
        "causas_recientes": causas_recientes,
        "total_causas": total_causas,
        "pendientes_tablero": pendientes_tablero,
        "total_pendientes_tablero": total_pendientes_tablero,
        "sistemas_dashboard": estados_dashboard(request),
    }
    return render(request, "pages/dashboard.html", context)
