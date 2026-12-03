from __future__ import annotations

from datetime import timedelta
from itertools import chain

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date

from foros.core.permisos import causas_visibles
from foros.core.permisos import citas_visibles
from foros.core.permisos import eventos_visibles

from .constants import EstadoActividad

POR_PAGINA = 20


def _filtrar_por_rango(queryset, rango: str, desde, hasta):
    if desde:
        queryset = queryset.filter(inicio__date__gte=desde)
    if hasta:
        queryset = queryset.filter(inicio__date__lte=hasta)
    if desde or hasta:
        return queryset

    hoy = timezone.localdate()
    if rango == "hoy":
        return queryset.filter(inicio__date=hoy)
    if rango == "semana":
        return queryset.filter(inicio__date__range=(hoy, hoy + timedelta(days=6)))
    if rango == "mes":
        return queryset.filter(inicio__year=hoy.year, inicio__month=hoy.month)
    if rango == "pendientes":
        return queryset.filter(estado=EstadoActividad.PENDIENTE)
    return queryset


def _agrupar_por_dia(actividades):
    grupos = []
    for actividad in actividades:
        fecha = timezone.localtime(actividad.inicio).date()
        if grupos and grupos[-1][0] == fecha:
            grupos[-1][1].append(actividad)
        else:
            grupos.append((fecha, [actividad]))
    return grupos


@login_required
def agenda_lista(request):
    rango = request.GET.get("rango", "pendientes").strip() or "pendientes"
    tipo = request.GET.get("tipo", "todos").strip() or "todos"
    estado = request.GET.get("estado", "").strip()
    causa_id = request.GET.get("causa", "").strip()
    busqueda = request.GET.get("q", "").strip()
    desde = parse_date(request.GET.get("desde", ""))
    hasta = parse_date(request.GET.get("hasta", ""))

    eventos = eventos_visibles(request.user).select_related("causa")
    citas = citas_visibles(request.user).select_related("contacto")

    eventos = _filtrar_por_rango(eventos, rango, desde, hasta)
    citas = _filtrar_por_rango(citas, rango, desde, hasta)

    if estado:
        eventos = eventos.filter(estado=estado)
        citas = citas.filter(estado=estado)
    if busqueda:
        eventos = eventos.filter(titulo__icontains=busqueda)
        citas = citas.filter(titulo__icontains=busqueda)
    if causa_id.isdigit():
        eventos = eventos.filter(causa_id=int(causa_id))
        citas = citas.none()
    if tipo == "eventos":
        citas = citas.none()
    elif tipo == "citas":
        eventos = eventos.none()

    actividades = sorted(chain(eventos, citas), key=lambda a: (a.inicio, a.pk))
    pagina = Paginator(actividades, POR_PAGINA).get_page(request.GET.get("page"))

    contexto = {
        "pagina": pagina,
        "dias": _agrupar_por_dia(pagina.object_list),
        "rango": rango,
        "tipo": tipo,
        "causa": causa_id,
        "estado": estado,
        "q": busqueda,
        "estados": EstadoActividad.choices,
        "causas": causas_visibles(request.user).order_by("numero"),
    }
    if request.headers.get("HX-Request"):
        return render(request, "agenda/lista.html#tabla", contexto)
    return render(request, "agenda/lista.html", contexto)
