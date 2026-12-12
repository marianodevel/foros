"""Servicios compartidos para sincronizar CeldaTablero y agenda.Evento."""

from __future__ import annotations

from datetime import datetime
from datetime import time

from django.db import transaction
from django.utils import timezone

from foros.agenda.constants import EstadoActividad
from foros.agenda.constants import TipoEvento
from foros.agenda.models import Evento
from foros.core.constants import ColorTablero
from foros.core.models import CeldaTablero


def estado_evento_para_color(color: str) -> str:
    if color == ColorTablero.VERDE:
        return EstadoActividad.CUMPLIDO
    if color == ColorTablero.GRIS:
        return EstadoActividad.CANCELADO
    return EstadoActividad.PENDIENTE


def crear_evento_para_celda(celda: CeldaTablero, usuario) -> Evento:
    """Crea el Evento de agenda correspondiente a una celda manual del tablero."""
    fecha_evento = celda.fecha or timezone.localdate()
    inicio_dt = timezone.make_aware(datetime.combine(fecha_evento, time(9, 0)))
    return Evento.objects.create(
        causa=celda.causa,
        titulo=celda.titulo,
        inicio=inicio_dt,
        todo_el_dia=True,
        estado=estado_evento_para_color(celda.color),
        tipo=TipoEvento.OTRO,
        notas=celda.descripcion,
        creado_por=usuario,
        actualizado_por=usuario,
    )


def sincronizar_evento_desde_celda(celda: CeldaTablero, usuario) -> None:
    """Propaga cambios de una celda al evento vinculado en agenda."""
    if not celda.evento_origen_id:
        return
    campos: dict = {
        "titulo": celda.titulo,
        "notas": celda.descripcion,
        "estado": estado_evento_para_color(celda.color),
        "actualizado": timezone.now(),
        "actualizado_por": usuario,
    }
    if celda.fecha:
        campos["inicio"] = timezone.make_aware(
            datetime.combine(celda.fecha, time(9, 0)),
        )
    Evento.objects.filter(pk=celda.evento_origen_id).update(**campos)


def sincronizar_celdas_desde_evento(evento: Evento, usuario) -> None:
    """Propaga cambios de un Evento de agenda a sus celdas vinculadas en tablero."""
    campos: dict = {
        "titulo": evento.titulo[:255],
        "descripcion": evento.notas,
        "fecha": (
            timezone.localdate(evento.inicio)
            if timezone.is_aware(evento.inicio)
            else evento.inicio.date()
        ),
        "actualizado": timezone.now(),
        "actualizado_por": usuario,
    }
    if evento.estado == EstadoActividad.CUMPLIDO:
        campos["color"] = ColorTablero.VERDE
    elif evento.estado == EstadoActividad.CANCELADO:
        campos["color"] = ColorTablero.GRIS
    CeldaTablero.objects.filter(evento_origen=evento).update(**campos)


def eliminar_celda_y_evento(celda: CeldaTablero) -> None:
    """Elimina una celda del tablero y su evento vinculado de forma atómica."""
    with transaction.atomic():
        evento_id = celda.evento_origen_id
        celda.delete()
        if evento_id:
            Evento.objects.filter(pk=evento_id).delete()
