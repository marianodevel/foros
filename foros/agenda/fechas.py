"""Lectura tolerante de fechas de filtro."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.utils.dateparse import parse_date

if TYPE_CHECKING:
    from datetime import date


def parsear_fecha(valor: str | None) -> date | None:
    """Devuelve la fecha o ``None``; una fecha malformada no rompe la vista."""
    if not valor:
        return None
    try:
        return parse_date(valor)
    except ValueError:
        return None
