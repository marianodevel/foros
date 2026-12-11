"""Vistas transversales al proyecto Foros (no pertenecen a ninguna app específica)."""

from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.shortcuts import render
from django.utils import timezone

from foros.agenda.calendario import construir_dia
from foros.agenda.calendario import construir_mes
from foros.agenda.calendario import mes_desde
from foros.agenda.fechas import parsear_fecha
from foros.siped.models import Expediente


@login_required
def dashboard_view(request):
    """
    Dashboard general del estudio. Agrega información de todas las apps
    del proyecto en una vista unificada de estado operativo.

    Actualmente muestra:
    - Expedientes privados de SIPED más recientemente actualizados.

    A medida que se agreguen apps (Agenda, Recordatorios, Contactos),
    este view incorporará sus datos al contexto.
    """
    # Los expedientes pertenecen al usuario de la intranet, que es el que
    # queda guardado en la sesión al iniciar SIPED; no al usuario de Django.
    usuario_siped = request.session.get("siped_username")
    if usuario_siped:
        expedientes = Expediente.objects.filter(
            usuario_asignado=usuario_siped,
            origen="PRIVADO",
        )
        total_expedientes = expedientes.count()
        expedientes_recientes = expedientes.order_by(
            F("fecha_ult_mov").desc(nulls_last=True),
            "-id",
        )[:8]
    else:
        expedientes_recientes = []
        total_expedientes = 0

    fecha = parsear_fecha(request.GET.get("fecha")) or timezone.localdate()
    mes = request.GET.get("mes")
    if not mes and request.GET.get("fecha"):
        mes = fecha.strftime("%Y-%m")

    context = {
        "calendario": construir_mes(*mes_desde(mes), request.user),
        "agenda_dia": construir_dia(request.user, fecha),
        "expedientes_recientes": expedientes_recientes,
        "total_expedientes": total_expedientes,
        "siped_conectado": bool(usuario_siped),
    }
    return render(request, "pages/dashboard.html", context)
