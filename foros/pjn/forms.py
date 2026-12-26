"""Formularios para la integración con PJN."""

from __future__ import annotations

from typing import override

from django import forms
from django.db.models import F

from .auth import normalizar_cuit
from .models import ExpedientePJN

_MIN_LARGO_CUIT = 7


class LoginPJNForm(forms.Form):
    cuit = forms.CharField(
        label="CUIT / CUIL",
        max_length=20,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "20123456789",
                "autocomplete": "username",
                "inputmode": "numeric",
            },
        ),
    )
    password = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Contraseña del Portal PJN",
                "autocomplete": "current-password",
            },
        ),
    )

    def clean_cuit(self) -> str:
        cuit = normalizar_cuit(self.cleaned_data.get("cuit", ""))
        if len(cuit) < _MIN_LARGO_CUIT:
            msg = "Ingresá un CUIT/CUIL válido (solo números o con guiones)."
            raise forms.ValidationError(msg)
        return cuit


class ExpedientePJNSelectWidget(forms.Select):
    """Select que incluye metadatos del expediente PJN para búsqueda local."""

    @override
    def create_option(
        self,
        name,
        value,
        label,
        selected,
        index,
        subindex=None,
        attrs=None,
    ):
        option = super().create_option(
            name,
            value,
            label,
            selected,
            index,
            subindex=subindex,
            attrs=attrs,
        )
        instancia = getattr(value, "instance", None)
        if instancia is not None:
            option["attrs"]["data-numero"] = instancia.clave
            option["attrs"]["data-caratula"] = instancia.caratula or ""
            option["attrs"]["data-dependencia"] = instancia.oficina_descripcion or ""
            option["attrs"]["data-fecha"] = (
                instancia.fecha_ult_actuacion.strftime("%d/%m/%Y")
                if instancia.fecha_ult_actuacion
                else ""
            )
        return option


class SincronizacionIndividualPJNForm(forms.Form):
    """Selección de un expediente PJN para sincronizar y consolidar sus PDFs."""

    expediente_seleccionado = forms.ModelChoiceField(
        queryset=ExpedientePJN.objects.none(),
        empty_label="Seleccione un expediente...",
        widget=ExpedientePJNSelectWidget(
            attrs={"class": "form-select", "required": True},
        ),
    )

    def __init__(self, *args, **kwargs) -> None:
        cuit = kwargs.pop("cuit", None)
        super().__init__(*args, **kwargs)
        if cuit:
            self.fields["expediente_seleccionado"].queryset = (
                ExpedientePJN.objects.filter(cuit_usuario=cuit).order_by(
                    F("fecha_ult_actuacion").desc(nulls_last=True),
                    "clave",
                )
            )
        self.fields["expediente_seleccionado"].label_from_instance = (
            lambda obj: f"{obj.clave} - {obj.caratula}"
        )
