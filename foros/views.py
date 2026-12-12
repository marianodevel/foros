"""Vistas transversales al proyecto Foros (no pertenecen a ninguna app específica)."""

from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.shortcuts import render
from django.utils import timezone

from foros.agenda.calendario import construir_dia
from foros.agenda.calendario import construir_mes
from foros.agenda.calendario import mes_desde
from foros.agenda.fechas import parsear_fecha
from foros.core.permisos import causas_visibles


@login_required
def dashboard_view(request):
    """
    Dashboard general del estudio. Agrega información de todas las apps
    del proyecto en una vista unificada de estado operativo.
    """
    usuario_siped = request.session.get("siped_username")
    causas = causas_visibles(request.user)
    total_causas = causas.count()
    causas_recientes = list(
        causas.order_by(
            F("fecha_ult_mov").desc(nulls_last=True),
            "-actualizado",
            "-id",
        )[:8],
    )

    fecha = parsear_fecha(request.GET.get("fecha")) or timezone.localdate()
    mes = request.GET.get("mes")
    if not mes and request.GET.get("fecha"):
        mes = fecha.strftime("%Y-%m")

    context = {
        "calendario": construir_mes(*mes_desde(mes), request.user),
        "agenda_dia": construir_dia(request.user, fecha),
        "causas_recientes": causas_recientes,
        "expedientes_recientes": causas_recientes,
        "total_expedientes": total_causas,
        "siped_conectado": bool(usuario_siped),
    }
    return render(request, "pages/dashboard.html", context)
