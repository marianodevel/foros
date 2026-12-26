from __future__ import annotations

from django import forms
from django.forms import inlineformset_factory

from foros.core.forms import FormularioBase

from .constants import TipoContacto
from .models import Contacto
from .models import DatosCliente
from .models import DatosContraparte
from .models import DatosJuzgado
from .models import DatosPerito
from .models import Domicilio
from .models import Matricula
from .models import MedioContacto
from .models import Secretaria


class ContactoForm(FormularioBase):
    class Meta:
        model = Contacto
        fields = ["tipo", "nombre", "notas"]
        widgets = {"notas": forms.Textarea(attrs={"rows": 3})}


class DatosClienteForm(FormularioBase):
    empleadora_nombre = forms.CharField(
        required=False,
        label="Empleadora",
        widget=forms.TextInput(
            attrs={"list": "empleadoras-terceros", "autocomplete": "off"},
        ),
        help_text="Escribí el nombre; si no existe, se crea como tercero.",
    )

    class Meta:
        model = DatosCliente
        fields = ["dni", "cuil"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.empleadora_id:
            self.initial["empleadora_nombre"] = self.instance.empleadora.nombre

    def save(self, *, commit: bool = True):
        detalle = super().save(commit=False)
        nombre = (self.cleaned_data.get("empleadora_nombre") or "").strip()
        if not nombre:
            detalle.empleadora = None
        else:
            filtro_estudio = (
                {"estudio": self.usuario.estudio}
                if self.usuario is not None
                else {}
            )
            detalle.empleadora = (
                Contacto.objects.filter(
                    tipo=TipoContacto.TERCERO,
                    nombre__iexact=nombre,
                    **filtro_estudio,
                ).first()
                or Contacto.objects.get_or_create(
                    tipo=TipoContacto.TERCERO,
                    nombre=nombre,
                    **filtro_estudio,
                    defaults={
                        "creado_por": self.usuario,
                        "actualizado_por": self.usuario,
                    },
                )[0]
            )
        if commit:
            detalle.save()
        return detalle


class DatosContraparteForm(FormularioBase):
    class Meta:
        model = DatosContraparte
        fields = ["dni"]


class DatosJuzgadoForm(FormularioBase):
    class Meta:
        model = DatosJuzgado
        fields = ["instancia", "fuero"]


class DatosPeritoForm(FormularioBase):
    class Meta:
        model = DatosPerito
        fields = ["especialidad"]


class DomicilioForm(FormularioBase):
    class Meta:
        model = Domicilio
        fields = [
            "tipo",
            "calle",
            "numero",
            "piso",
            "departamento",
            "localidad",
            "provincia",
            "codigo_postal",
        ]


class MedioContactoForm(FormularioBase):
    class Meta:
        model = MedioContacto
        fields = ["tipo", "valor", "etiqueta"]


class MatriculaForm(FormularioBase):
    class Meta:
        model = Matricula
        fields = ["colegio", "jurisdiccion", "tomo", "folio"]


class SecretariaForm(FormularioBase):
    class Meta:
        model = Secretaria
        fields = ["nombre", "email", "telefono"]


DETALLE_POR_TIPO: dict[str, type[FormularioBase]] = {
    TipoContacto.CLIENTE: DatosClienteForm,
    TipoContacto.CONTRAPARTE: DatosContraparteForm,
    TipoContacto.JUZGADO: DatosJuzgadoForm,
    TipoContacto.PERITO: DatosPeritoForm,
}

DomicilioFormSet = inlineformset_factory(
    Contacto,
    Domicilio,
    form=DomicilioForm,
    extra=1,
    can_delete=True,
)

MedioContactoFormSet = inlineformset_factory(
    Contacto,
    MedioContacto,
    form=MedioContactoForm,
    extra=1,
    can_delete=True,
)

MatriculaFormSet = inlineformset_factory(
    Contacto,
    Matricula,
    fk_name="abogado",
    form=MatriculaForm,
    extra=1,
    can_delete=True,
)

SecretariaFormSet = inlineformset_factory(
    Contacto,
    Secretaria,
    fk_name="juzgado",
    form=SecretariaForm,
    extra=1,
    can_delete=True,
)


def detalle_form_para(tipo: str, *args, **kwargs):
    formulario = DETALLE_POR_TIPO.get(tipo)
    if formulario is None:
        return None
    return formulario(*args, **kwargs)
