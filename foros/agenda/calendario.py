"""Armado del calendario mensual y del día para el dashboard."""

from __future__ import annotations

import calendar
from datetime import date
from datetime import datetime
from datetime import timedelta
from itertools import chain

from django.utils import timezone
from django.utils.formats import date_format

from foros.core.permisos import citas_visibles
from foros.core.permisos import eventos_visibles


def mes_desde(valor: str | None) -> tuple[int, int]:
    """Parsea ``YYYY-MM``; si falta o no es válido, devuelve el mes actual."""
    try:
        fecha = datetime.strptime(valor or "", "%Y-%m")  # noqa: DTZ007
    except ValueError:
        hoy = timezone.localdate()
        return hoy.year, hoy.month
    return fecha.year, fecha.month


def _titulos_por_dia(queryset) -> dict[date, list[tuple[datetime, str]]]:
    por_dia: dict[date, list[tuple[datetime, str]]] = {}
    for actividad in queryset:
        fecha = timezone.localtime(actividad.inicio).date()
        por_dia.setdefault(fecha, []).append((actividad.inicio, actividad.titulo))
    return por_dia


def construir_mes(anio: int, mes: int, usuario) -> dict:
    """Mes calendario (lunes a domingo) con eventos y citas de cada día."""
    primer_dia = date(anio, mes, 1)
    ultimo_dia = date(anio, mes, calendar.monthrange(anio, mes)[1])

    eventos = eventos_visibles(usuario).filter(
        inicio__year=anio,
        inicio__month=mes,
    )
    citas = citas_visibles(usuario).filter(
        inicio__year=anio,
        inicio__month=mes,
    )
    por_dia = _titulos_por_dia(eventos)
    for fecha, titulos in _titulos_por_dia(citas).items():
        por_dia.setdefault(fecha, []).extend(titulos)

    hoy = timezone.localdate()
    inicio_semana = primer_dia - timedelta(days=primer_dia.weekday())
    fin_semana = ultimo_dia + timedelta(days=6 - ultimo_dia.weekday())

    semanas = []
    cursor = inicio_semana
    while cursor <= fin_semana:
        semana = []
        for _ in range(7):
            en_mes = cursor.year == anio and cursor.month == mes
            titulos = sorted(por_dia.get(cursor, [])) if en_mes else []
            semana.append(
                {
                    "fecha": cursor,
                    "dia": cursor.day,
                    "en_mes": en_mes,
                    "es_hoy": cursor == hoy,
                    "cantidad": len(titulos),
                    "titulos": [titulo for _, titulo in titulos],
                },
            )
            cursor += timedelta(days=1)
        semanas.append(semana)

    return {
        "etiqueta": date_format(primer_dia, "F Y").capitalize(),
        "anterior": (primer_dia - timedelta(days=1)).strftime("%Y-%m"),
        "siguiente": (ultimo_dia + timedelta(days=1)).strftime("%Y-%m"),
        "semanas": semanas,
    }


def construir_dia(usuario, fecha: date) -> dict:
    """Actividades de un día local, ordenadas, con navegación entre días."""
    eventos = eventos_visibles(usuario).filter(
        inicio__date=fecha,
    ).select_related("causa")
    citas = citas_visibles(usuario).filter(
        inicio__date=fecha,
    ).select_related("contacto")
    actividades = sorted(chain(eventos, citas), key=lambda a: (a.inicio, a.pk))
    hoy = timezone.localdate()
    diferencia = (fecha - hoy).days

    return {
        "fecha": fecha,
        "es_hoy": diferencia == 0,
        "etiqueta": {0: "HOY", -1: "AYER", 1: "MAÑANA"}.get(diferencia),
        "anterior": (fecha - timedelta(days=1)).isoformat(),
        "siguiente": (fecha + timedelta(days=1)).isoformat(),
        "actividades": actividades,
    }
