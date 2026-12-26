"""Formularios para la integración con PJN."""

from __future__ import annotations

from django import forms

from .auth import normalizar_cuit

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
