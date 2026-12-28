from __future__ import annotations

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import CharField
from django.db.models import Value
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from foros.core.funciones import requiere_funcion
from foros.core.funciones_catalogo import Funcion
from foros.core.permisos import causas_visibles
from foros.core.permisos import citas_visibles
from foros.core.permisos import eventos_visibles
from foros.core.permisos import exigir_permiso
from foros.core.permisos import requiere_permiso
from foros.core.services_tablero import sincronizar_celdas_desde_evento
from foros.users.permisos_catalogo import PermisoEstudio

from .calendario import construir_dia
from .calendario import construir_mes
from .calendario import mes_desde
from .constants import EstadoActividad
from .fechas import parsear_fecha
from .forms import CitaForm
from .forms import EventoForm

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
    grupos: list[tuple] = []
    for actividad in actividades:
        fecha = timezone.localtime(actividad.inicio).date()
        if grupos and grupos[-1][0] == fecha:
            grupos[-1][1].append(actividad)
        else:
            grupos.append((fecha, [actividad]))
    return grupos


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_VER.value)
def agenda_lista(request):
    rango = request.GET.get("rango", "pendientes").strip() or "pendientes"
    tipo = request.GET.get("tipo", "todos").strip() or "todos"
    estado = request.GET.get("estado", "").strip()
    causa_id = request.GET.get("causa", "").strip()
    busqueda = request.GET.get("q", "").strip()
    desde = parsear_fecha(request.GET.get("desde", ""))
    hasta = parsear_fecha(request.GET.get("hasta", ""))

    eventos = eventos_visibles(request.user).select_related("causa")
    citas = citas_visibles(request.user).select_related("contacto")

    # Un filtro explícito de estado o de fechas manda sobre el rango por defecto.
    rango_efectivo = (
        "todas" if rango == "pendientes" and (estado or desde or hasta) else rango
    )
    eventos = _filtrar_por_rango(eventos, rango_efectivo, desde, hasta)
    citas = _filtrar_por_rango(citas, rango_efectivo, desde, hasta)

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

    eventos_vals = eventos.annotate(
        tipo_reg=Value("evento", output_field=CharField()),
    ).values("pk", "inicio", "tipo_reg")
    citas_vals = citas.annotate(
        tipo_reg=Value("cita", output_field=CharField()),
    ).values("pk", "inicio", "tipo_reg")
    combinado = eventos_vals.union(citas_vals, all=True).order_by("inicio", "pk")

    pagina = Paginator(combinado, POR_PAGINA).get_page(request.GET.get("page"))
    items_pagina = list(pagina.object_list)
    evento_ids = [i["pk"] for i in items_pagina if i["tipo_reg"] == "evento"]
    cita_ids = [i["pk"] for i in items_pagina if i["tipo_reg"] == "cita"]
    eventos_map = (
        eventos.filter(pk__in=evento_ids).in_bulk() if evento_ids else {}
    )
    citas_map = citas.filter(pk__in=cita_ids).in_bulk() if cita_ids else {}
    pagina.object_list = [
        eventos_map[i["pk"]] if i["tipo_reg"] == "evento" else citas_map[i["pk"]]
        for i in items_pagina
        if (i["tipo_reg"] == "evento" and i["pk"] in eventos_map)
        or (i["tipo_reg"] == "cita" and i["pk"] in citas_map)
    ]

    contexto = {
        "pagina": pagina,
        "dias": _agrupar_por_dia(pagina.object_list),
        "rango": rango_efectivo,
        "rango_cambio": rango_efectivo != rango,
        "tipo": tipo,
        "causa": causa_id,
        "estado": estado,
        "q": busqueda,
        "desde": desde,
        "hasta": hasta,
        "estados": EstadoActividad.choices,
        "causas": causas_visibles(request.user).order_by("numero"),
        "es_htmx": bool(request.headers.get("HX-Request")),
    }
    if request.headers.get("HX-Request"):
        return render(request, "agenda/lista.html#tabla", contexto)
    return render(request, "agenda/lista.html", contexto)


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_VER.value)
def agenda_dia(request):
    """Fragmento con las actividades del día para el widget del dashboard."""
    fecha = parsear_fecha(request.GET.get("fecha")) or timezone.localdate()
    return render(
        request,
        "agenda/_dia.html",
        {"dia": construir_dia(request.user, fecha)},
    )


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_VER.value)
def evento_detalle(request, pk: int):
    evento = get_object_or_404(
        eventos_visibles(request.user).select_related("causa"),
        pk=pk,
    )
    return render(request, "agenda/evento_detalle.html", {"evento": evento})


@requiere_funcion(Funcion.AGENDA.value)
@login_required
def evento_formulario(request, pk: int | None = None):
    permiso_req = (
        PermisoEstudio.AGENDA_EDITAR.value
        if pk
        else PermisoEstudio.AGENDA_CREAR.value
    )
    exigir_permiso(request.user, permiso_req)
    evento = get_object_or_404(eventos_visibles(request.user), pk=pk) if pk else None
    initial = {}
    if evento is None:
        causa_id = request.GET.get("causa", "")
        if (
            causa_id.isdigit()
            and causas_visibles(request.user).filter(pk=causa_id).exists()
        ):
            initial["causa"] = int(causa_id)

    form = EventoForm(
        request.POST or None,
        instance=evento,
        initial=initial,
        usuario=request.user,
    )
    if request.method == "POST" and form.is_valid():
        evento = form.save(commit=False)
        evento.actualizado_por = request.user
        if evento.pk is None:
            evento.creado_por = request.user
        evento.save()
        sincronizar_celdas_desde_evento(evento, request.user)
        messages.success(request, "Evento guardado.")
        return redirect("agenda:evento_detalle", pk=evento.pk)

    contexto = {
        "form": form,
        "titulo": "Editar evento" if evento else "Nuevo evento",
        "cancelar": reverse("agenda:evento_detalle", args=[evento.pk])
        if evento
        else reverse("agenda:lista"),
    }
    return render(request, "agenda/formulario.html", contexto)


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_ELIMINAR.value)
def evento_eliminar(request, pk: int):
    evento = get_object_or_404(eventos_visibles(request.user), pk=pk)
    if request.method == "POST":
        evento.delete()
        messages.success(request, "Evento eliminado.")
        return redirect("agenda:lista")
    return render(
        request,
        "agenda/confirmar_eliminar.html",
        {
            "objeto": evento,
            "titulo": "Eliminar evento",
            "cancelar": reverse("agenda:evento_detalle", args=[evento.pk]),
        },
    )


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_VER.value)
def cita_detalle(request, pk: int):
    cita = get_object_or_404(
        citas_visibles(request.user).select_related("contacto"),
        pk=pk,
    )
    return render(request, "agenda/cita_detalle.html", {"cita": cita})


@requiere_funcion(Funcion.AGENDA.value)
@login_required
def cita_formulario(request, pk: int | None = None):
    permiso_req = (
        PermisoEstudio.AGENDA_EDITAR.value
        if pk
        else PermisoEstudio.AGENDA_CREAR.value
    )
    exigir_permiso(request.user, permiso_req)
    cita = get_object_or_404(citas_visibles(request.user), pk=pk) if pk else None
    form = CitaForm(request.POST or None, instance=cita, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        cita = form.save(commit=False)
        cita.actualizado_por = request.user
        if cita.pk is None:
            cita.creado_por = request.user
            cita.estudio = request.user.estudio
        cita.save()
        messages.success(request, "Cita guardada.")
        return redirect("agenda:cita_detalle", pk=cita.pk)

    contexto = {
        "form": form,
        "titulo": "Editar cita" if cita else "Nueva cita",
        "cancelar": reverse("agenda:cita_detalle", args=[cita.pk])
        if cita
        else reverse("agenda:lista"),
    }
    return render(request, "agenda/formulario.html", contexto)


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_ELIMINAR.value)
def cita_eliminar(request, pk: int):
    cita = get_object_or_404(citas_visibles(request.user), pk=pk)
    if request.method == "POST":
        cita.delete()
        messages.success(request, "Cita eliminada.")
        return redirect("agenda:lista")
    return render(
        request,
        "agenda/confirmar_eliminar.html",
        {
            "objeto": cita,
            "titulo": "Eliminar cita",
            "cancelar": reverse("agenda:cita_detalle", args=[cita.pk]),
        },
    )


@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.AGENDA_VER.value)
def calendario(request):
    anio, mes = mes_desde(request.GET.get("mes"))
    return render(
        request,
        "agenda/_calendario.html",
        {"calendario": construir_mes(anio, mes, request.user)},
    )
