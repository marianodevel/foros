from __future__ import annotations

from typing import cast

from django import forms

from foros.contactos.models import Contacto
from foros.core.forms import FormularioBase
from foros.core.models import Causa
from foros.core.permisos import causas_visibles
from foros.core.permisos import contactos_visibles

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
        causas_qs = (
            causas_visibles(self.usuario)
            if self.usuario is not None
            else Causa.objects.all()
        )
        cast(
            "forms.ModelChoiceField",
            self.fields["causa"],
        ).queryset = causas_qs.order_by("numero")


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
        contactos_qs = (
            contactos_visibles(self.usuario)
            if self.usuario is not None
            else Contacto.objects.all()
        )
        cast(
            "forms.ModelChoiceField",
            self.fields["contacto"],
        ).queryset = contactos_qs.filter(activo=True).order_by("nombre")
