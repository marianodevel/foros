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
from foros.core.models import CeldaTablero
from foros.core.permisos import causas_visibles
from foros.core.permisos import tiene_permiso
from foros.siped.models import NovedadSIPED
from foros.siped.models import SesionSIPED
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
    usuario_siped = request.session.get("siped_username")
    causas = causas_visibles(request.user)
    total_causas = causas.count()
    causas_recientes = list(
        causas.select_related("juzgado").order_by(
            F("fecha_ult_mov").desc(nulls_last=True),
            "-actualizado",
            "-id",
        )[:8],
    )

    if tiene_permiso(request.user, PermisoEstudio.TABLERO_VER.value):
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

    siped_sesion_activa = False
    siped_novedades_sin_ver = 0
    if usuario_siped:
        sesion = SesionSIPED.objects.filter(username_intranet=usuario_siped).first()
        siped_sesion_activa = (
            True if sesion is None else sesion.estado == SesionSIPED.Estado.ACTIVA
        )
        siped_novedades_sin_ver = (
            NovedadSIPED.objects.filter(
                usuario_asignado=usuario_siped,
                procesada=True,
                vista=False,
            )
            .exclude(cantidad_movimientos=0)
            .values("expediente_id")
            .distinct()
            .count()
        )

    fecha = parsear_fecha(request.GET.get("fecha")) or timezone.localdate()
    mes = request.GET.get("mes")
    if not mes and request.GET.get("fecha"):
        mes = fecha.strftime("%Y-%m")

    context = {
        "calendario": construir_mes(
            *mes_desde(mes),
            request.user,
            fecha_seleccionada=fecha,
        ),
        "agenda_dia": construir_dia(request.user, fecha),
        "causas_recientes": causas_recientes,
        "total_causas": total_causas,
        "pendientes_tablero": pendientes_tablero,
        "total_pendientes_tablero": total_pendientes_tablero,
        "siped_conectado": bool(usuario_siped),
        "siped_sesion_activa": siped_sesion_activa,
        "siped_novedades_sin_ver": siped_novedades_sin_ver,
    }
    return render(request, "pages/dashboard.html", context)
