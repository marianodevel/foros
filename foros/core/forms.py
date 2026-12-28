from __future__ import annotations

from typing import cast

from crispy_forms.helper import FormHelper
from django import forms

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto

from .constants import EstadoCausa
from .funciones import funcion_activa
from .funciones_catalogo import FUNCIONES_POR_SISTEMA_EXTERNO
from .models import Causa
from .models import CausaContacto
from .models import CeldaTablero
from .models import CuentaExterna
from .models import SistemaExterno
from .permisos import contactos_visibles


class FormularioBase(forms.ModelForm):
    """ModelForm con crispy sin etiqueta ``<form>`` propia."""

    def __init__(self, *args, usuario=None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.label_class = "form-label"


class CausaForm(FormularioBase):
    class Meta:
        model = Causa
        fields = [
            "tipo",
            "numero",
            "caratula",
            "estado",
            "notas",
            "juzgado",
            "secretaria",
            "organismo",
        ]
        widgets = {
            "estado": forms.TextInput(attrs={"list": "estados-causa"}),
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
            self.fields["juzgado"],
        ).queryset = contactos_qs.filter(
            tipo=TipoContacto.JUZGADO,
            activo=True,
        )
        cast(
            "forms.ModelChoiceField",
            self.fields["organismo"],
        ).queryset = contactos_qs.filter(
            tipo=TipoContacto.ORGANISMO,
            activo=True,
        )
        self.estados_sugeridos = EstadoCausa.values


class CausaContactoForm(FormularioBase):
    class Meta:
        model = CausaContacto
        fields = ["contacto", "rol"]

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
        ).queryset = contactos_qs.filter(activo=True)


class RolCausaForm(FormularioBase):
    """Rol con el que un contacto nuevo se vincula a una causa."""

    class Meta:
        model = CausaContacto
        fields = ["rol"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        campo_rol = self.fields["rol"]
        campo_rol.label = "Rol en la causa"
        campo_rol.help_text = "Carácter con el que el contacto participa en esta causa."


class CuentaExternaForm(FormularioBase):
    class Meta:
        model = CuentaExterna
        fields = ["sistema", "identificador"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        campo_sistema = cast("forms.ModelChoiceField", self.fields["sistema"])
        estudio_id = (
            self.usuario.estudio_id
            if self.usuario is not None and self.usuario.is_authenticated
            else None
        )
        codigos_inactivos = [
            codigo_sistema
            for codigo_sistema, codigo_funcion in FUNCIONES_POR_SISTEMA_EXTERNO.items()
            if not funcion_activa(codigo_funcion, estudio=estudio_id)
        ]
        campo_sistema.queryset = SistemaExterno.objects.filter(activo=True).exclude(
            codigo__in=codigos_inactivos,
        )


class CeldaTableroForm(FormularioBase):
    """Formulario para crear o editar una celda del tablero de causas."""

    class Meta:
        model = CeldaTablero
        fields = ["titulo", "descripcion", "fecha", "color"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "descripcion": forms.Textarea(attrs={"rows": 3}),
        }
