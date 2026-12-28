"""Vistas del tablero de causas (estilo planilla por columnas)."""

from __future__ import annotations

import json

from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from foros.agenda.constants import EstadoActividad
from foros.agenda.models import Evento
from foros.users.permisos_catalogo import PermisoEstudio

from .constants import ColorTablero
from .forms import CeldaTableroForm
from .funciones import requiere_funcion
from .funciones_catalogo import Funcion
from .models import Causa
from .models import CeldaTablero
from .permisos import causas_visibles
from .permisos import requiere_permiso
from .services_tablero import crear_evento_para_celda
from .services_tablero import eliminar_celda_y_evento
from .services_tablero import sincronizar_evento_desde_celda


def _causas_tablero_ordenadas(usuario):
    """Devuelve las causas visibles ordenadas por orden_tablero y alfabéticamente."""
    celdas_qs = CeldaTablero.objects.select_related("evento_origen").order_by(
        "orden",
        F("fecha").asc(nulls_last=True),
        "creado",
    )
    return (
        causas_visibles(usuario)
        .prefetch_related(Prefetch("celdas_tablero", queryset=celdas_qs))
        .order_by("orden_tablero", "caratula", "numero")
    )


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_VER.value)
def tablero_causas(request):
    """Muestra el tablero de causas con una columna por causa."""
    causas = list(_causas_tablero_ordenadas(request.user))
    for causa in causas:
        causa.pendientes_count = sum(
            1
            for celda in causa.celdas_tablero.all()
            if celda.color == ColorTablero.ROJO
        )
    return render(
        request,
        "core/tablero.html",
        {
            "causas": causas,
            "colores": ColorTablero.choices,
            "form_celda": CeldaTableroForm(),
        },
    )


def _render_panel_oob(request, causa: Causa):
    """Renderiza el panel de la causa y su ítem en el índice (OOB) para HTMX."""
    celdas = list(
        causa.celdas_tablero.select_related("evento_origen").order_by(
            "orden",
            F("fecha").asc(nulls_last=True),
            "creado",
        ),
    )
    pendientes_count = sum(1 for celda in celdas if celda.color == ColorTablero.ROJO)
    return render(
        request,
        "core/tablero.html#toggle_inactiva_oob",
        {
            "causa": causa,
            "celdas": celdas,
            "pendientes_count": pendientes_count,
        },
    )


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_celda_crear(request, causa_pk: int):
    """Crea una celda manual en el tablero y su evento asociado en agenda."""
    causa = get_object_or_404(causas_visibles(request.user), pk=causa_pk)
    form = CeldaTableroForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Revisá los datos de la celda.")
        if request.headers.get("HX-Request"):
            return _render_panel_oob(request, causa)
        return redirect("core:tablero_causas")

    with transaction.atomic():
        celda: CeldaTablero = form.save(commit=False)
        celda.causa = causa
        celda.creado_por = request.user
        celda.actualizado_por = request.user
        celda.evento_origen = crear_evento_para_celda(celda, request.user)
        celda.save()

    if request.headers.get("HX-Request"):
        return _render_panel_oob(request, causa)
    messages.success(request, "Celda agregada al tablero y registrada en agenda.")
    return redirect("core:tablero_causas")


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_celda_editar(request, pk: int):
    """Edita una celda del tablero (incluyendo cambio rápido de color)."""
    celda = get_object_or_404(
        CeldaTablero.objects.filter(causa__in=causas_visibles(request.user)),
        pk=pk,
    )
    # Permite actualización rápida solo de color desde el modal o edición completa
    if "solo_color" in request.POST:
        nuevo_color = request.POST.get("color", "")
        if nuevo_color in ColorTablero.values:
            with transaction.atomic():
                celda.color = nuevo_color
                celda.actualizado_por = request.user
                celda.save(update_fields=["color", "actualizado", "actualizado_por"])
                sincronizar_evento_desde_celda(celda, request.user)
            if request.headers.get("HX-Request"):
                return _render_panel_oob(request, celda.causa)
            messages.success(request, "Color actualizado.")
        else:
            messages.error(request, "Color inválido.")
        return redirect("core:tablero_causas")

    form = CeldaTableroForm(request.POST, instance=celda)
    if form.is_valid():
        with transaction.atomic():
            celda_actualizada = form.save(commit=False)
            celda_actualizada.actualizado_por = request.user
            celda_actualizada.save()
            sincronizar_evento_desde_celda(celda_actualizada, request.user)
        if request.headers.get("HX-Request"):
            return _render_panel_oob(request, celda_actualizada.causa)
        messages.success(request, "Celda actualizada.")
    else:
        messages.error(request, "No se pudo actualizar la celda.")
        if request.headers.get("HX-Request"):
            return _render_panel_oob(request, celda.causa)
    return redirect("core:tablero_causas")


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_celda_eliminar(request, pk: int):
    """Elimina una celda del tablero y su evento vinculado en agenda."""
    celda = get_object_or_404(
        CeldaTablero.objects.filter(causa__in=causas_visibles(request.user)),
        pk=pk,
    )
    causa = celda.causa
    eliminar_celda_y_evento(celda)
    if request.headers.get("HX-Request"):
        return _render_panel_oob(request, causa)
    messages.success(request, "Celda eliminada del tablero.")
    return redirect("core:tablero_causas")


@requiere_funcion(Funcion.TABLERO.value)
@requiere_funcion(Funcion.AGENDA.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_importar_eventos(request, causa_pk: int):
    """Importa cualquier evento de agenda de la causa que aún no esté en el tablero."""
    causa = get_object_or_404(causas_visibles(request.user), pk=causa_pk)
    eventos_existentes = set(
        CeldaTablero.objects.filter(
            causa=causa,
            evento_origen__isnull=False,
        ).values_list(
            "evento_origen_id",
            flat=True,
        ),
    )
    eventos = Evento.objects.filter(causa=causa).exclude(pk__in=eventos_existentes)
    nuevas = []
    for evento in eventos:
        color = (
            ColorTablero.VERDE
            if evento.estado == EstadoActividad.CUMPLIDO
            else ColorTablero.ROJO
        )
        nuevas.append(
            CeldaTablero(
                causa=causa,
                titulo=evento.titulo,
                descripcion=evento.notas,
                fecha=timezone.localdate(evento.inicio)
                if timezone.is_aware(evento.inicio)
                else evento.inicio.date(),
                color=color,
                evento_origen=evento,
                creado_por=request.user,
                actualizado_por=request.user,
            ),
        )
    if nuevas:
        CeldaTablero.objects.bulk_create(nuevas)
        messages.success(
            request,
            f"Se importaron {len(nuevas)} evento(s) de agenda a la causa.",
        )
    else:
        messages.info(request, "No hay eventos nuevos para importar en esta causa.")
    return redirect("core:tablero_causas")


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_reordenar_columna(request, causa_pk: int):
    """Mueve una columna (causa) a la izquierda o derecha."""
    direccion = request.POST.get("direccion")
    causas = list(_causas_tablero_ordenadas(request.user))
    idx = next((i for i, c in enumerate(causas) if c.pk == causa_pk), None)
    if idx is None:
        return redirect("core:tablero_causas")

    if direccion == "izq" and idx > 0:
        causas[idx], causas[idx - 1] = causas[idx - 1], causas[idx]
    elif direccion == "der" and idx < len(causas) - 1:
        causas[idx], causas[idx + 1] = causas[idx + 1], causas[idx]

    for pos, c in enumerate(causas, start=1):
        if c.orden_tablero != pos:
            Causa.objects.filter(pk=c.pk).update(orden_tablero=pos)
    return redirect("core:tablero_causas")


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_reordenar_celda(request, pk: int):
    """Mueve una celda arriba o abajo dentro de su columna."""
    celda = get_object_or_404(
        CeldaTablero.objects.filter(causa__in=causas_visibles(request.user)),
        pk=pk,
    )
    direccion = request.POST.get("direccion")
    celdas = list(
        CeldaTablero.objects.filter(causa=celda.causa).order_by(
            "orden",
            F("fecha").asc(nulls_last=True),
            "creado",
        ),
    )
    idx = next((i for i, c in enumerate(celdas) if c.pk == celda.pk), None)
    if idx is None:
        return redirect("core:tablero_causas")

    if direccion == "arriba" and idx > 0:
        celdas[idx], celdas[idx - 1] = celdas[idx - 1], celdas[idx]
    elif direccion == "abajo" and idx < len(celdas) - 1:
        celdas[idx], celdas[idx + 1] = celdas[idx + 1], celdas[idx]

    for pos, c in enumerate(celdas, start=1):
        if c.orden != pos:
            CeldaTablero.objects.filter(pk=c.pk).update(orden=pos)
    if request.headers.get("HX-Request"):
        return _render_panel_oob(request, celda.causa)
    return redirect("core:tablero_causas")


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_toggle_inactiva(request, causa_pk: int):
    """Marca o desmarca una causa como inactiva (gris) en el tablero."""
    causa = get_object_or_404(causas_visibles(request.user), pk=causa_pk)
    causa.inactiva_tablero = not causa.inactiva_tablero
    causa.save(update_fields=["inactiva_tablero", "actualizado"])
    if request.headers.get("HX-Request"):
        return _render_panel_oob(request, causa)
    estado = "inactiva" if causa.inactiva_tablero else "activa"
    messages.success(request, f"Causa marcada como {estado} en el tablero.")
    return redirect("core:tablero_causas")


def _leer_orden_y_causa(request) -> tuple[list[int], int | None]:
    if request.content_type == "application/json":
        data = json.loads(request.body)
        orden = [int(pk) for pk in data.get("orden", [])]
        causa_pk = int(data["causa_pk"]) if "causa_pk" in data else None
        return orden, causa_pk
    orden = [int(pk) for pk in request.POST.getlist("orden")]
    causa_raw = request.POST.get("causa_pk")
    causa_pk = int(causa_raw) if causa_raw is not None else None
    return orden, causa_pk


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_reordenar_columnas_json(request):
    """Persiste el orden de columnas enviado por drag & drop."""
    try:
        orden, _ = _leer_orden_y_causa(request)
    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({"ok": False, "error": "Datos inválidos"}, status=400)

    visibles = set(causas_visibles(request.user).values_list("pk", flat=True))
    causas_a_actualizar = [
        Causa(pk=pk, orden_tablero=pos)
        for pos, pk in enumerate(orden, start=1)
        if pk in visibles
    ]
    if causas_a_actualizar:
        Causa.objects.bulk_update(causas_a_actualizar, ["orden_tablero"])
    return JsonResponse({"ok": True})


@requiere_funcion(Funcion.TABLERO.value)
@requiere_permiso(PermisoEstudio.TABLERO_EDITAR.value)
@require_POST
def tablero_reordenar_celdas_json(request):
    """Persiste el orden de celdas dentro de una misma columna."""
    try:
        orden, causa_pk = _leer_orden_y_causa(request)
        if causa_pk is None:
            return JsonResponse({"ok": False, "error": "Datos inválidos"}, status=400)
    except (KeyError, ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({"ok": False, "error": "Datos inválidos"}, status=400)

    causa = get_object_or_404(causas_visibles(request.user), pk=causa_pk)
    validas = set(
        CeldaTablero.objects.filter(causa=causa, pk__in=orden).values_list(
            "pk",
            flat=True,
        ),
    )
    celdas_a_actualizar = [
        CeldaTablero(pk=pk, orden=pos)
        for pos, pk in enumerate(orden, start=1)
        if pk in validas
    ]
    if celdas_a_actualizar:
        CeldaTablero.objects.bulk_update(celdas_a_actualizar, ["orden"])
    return JsonResponse({"ok": True})
