from __future__ import annotations

from typing import cast

from django import forms

from foros.contactos.models import Contacto
from foros.core.forms import FormularioBase
from foros.core.models import Causa

from .models import Cita
from .models import Evento

FECHA_HORA = forms.DateTimeInput(
    attrs={"type": "datetime-local"},
    format="%Y-%m-%dT%H:%M",
)


class EventoForm(FormularioBase):
    class Meta:
        model = Evento
        fields = [
            "causa",
            "tipo",
            "titulo",
            "inicio",
            "fin",
            "todo_el_dia",
            "estado",
            "notas",
        ]
        widgets = {
            "inicio": FECHA_HORA,
            "fin": FECHA_HORA,
            "notas": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        cast(
            "forms.ModelChoiceField",
            self.fields["causa"],
        ).queryset = Causa.objects.order_by("numero")


class CitaForm(FormularioBase):
    class Meta:
        model = Cita
        fields = [
            "titulo",
            "inicio",
            "fin",
            "todo_el_dia",
            "lugar",
            "contacto",
            "estado",
            "notas",
        ]
        widgets = {
            "inicio": FECHA_HORA,
            "fin": FECHA_HORA,
            "notas": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        cast(
            "forms.ModelChoiceField",
            self.fields["contacto"],
        ).queryset = Contacto.objects.filter(activo=True).order_by("nombre")
