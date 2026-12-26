from __future__ import annotations

from allauth.account.forms import SignupForm
from allauth.socialaccount.forms import SignupForm as SocialSignupForm
from django import forms
from django.conf import settings
from django.contrib.auth import forms as admin_forms
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto

from .models import Estudio
from .models import RolEstudio
from .models import TipoUsuario
from .models import User
from .permisos_catalogo import PERMISOS_ADMINISTRACION
from .permisos_catalogo import ROL_CLIENTE
from .permisos_catalogo import PermisoEstudio
from .permisos_catalogo import normalizar_permisos


class UserAdminChangeForm(admin_forms.UserChangeForm):
    class Meta(admin_forms.UserChangeForm.Meta):
        model = User


class UserAdminCreationForm(admin_forms.AdminUserCreationForm):
    """
    Form for User Creation in the Admin Area.
    To change user signup, see UserSignupForm and UserSocialSignupForm.
    """

    class Meta(admin_forms.UserCreationForm.Meta):
        model = User
        error_messages = {
            "username": {"unique": _("This username has already been taken.")},
        }


class UserSignupForm(SignupForm):
    """
    Form that will be rendered on a user sign up section/screen.
    Default fields will be added automatically.
    Check UserSocialSignupForm for accounts created from social.
    """


class UserSocialSignupForm(SocialSignupForm):
    """
    Renders the form when user has signed up using social accounts.
    Default fields will be added automatically.
    See UserSignupForm otherwise.
    """


def _opciones_permisos() -> list[tuple[str, str]]:
    return list(PermisoEstudio.choices)


def _contactos_cliente_disponibles(
    estudio: Estudio,
    *,
    usuario_actual: User | None = None,
):
    qs = Contacto.objects.filter(
        estudio=estudio,
        tipo=TipoContacto.CLIENTE,
        activo=True,
    )
    if usuario_actual is not None and usuario_actual.pk:
        qs = qs.filter(
            Q(usuario_portal__isnull=True) | Q(usuario_portal=usuario_actual),
        )
    else:
        qs = qs.filter(usuario_portal__isnull=True)
    return qs.order_by("nombre")


def _validar_tipo_rol_y_contacto(
    *,
    estudio: Estudio,
    cleaned_data: dict,
    add_error,
) -> dict:
    tipo = cleaned_data.get("tipo") or TipoUsuario.MIEMBRO
    contacto = cleaned_data.get("contacto")
    rol = cleaned_data.get("rol")
    if tipo == TipoUsuario.CLIENTE:
        if contacto is None:
            add_error(
                "contacto",
                "Seleccioná el contacto cliente al que se vincula este usuario.",
            )
        if "duracion_horas" in cleaned_data and cleaned_data["duracion_horas"] is None:
            cleaned_data["duracion_horas"] = getattr(
                settings,
                "CLIENTE_TTL_HORAS_DEFECTO",
                24,
            )
        expira_en = cleaned_data.get("expira_en")
        if expira_en is not None and expira_en <= timezone.now():
            add_error(
                "expira_en",
                "La fecha de vencimiento debe ser posterior al momento actual.",
            )
        cleaned_data["rol"] = estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE)
        cleaned_data["permisos_extra"] = []
        cleaned_data["permisos_denegados"] = []
    else:
        if rol is None:
            add_error("rol", "Seleccioná un rol para el miembro del estudio.")
        cleaned_data["contacto"] = None
        cleaned_data["expira_en"] = None
    return cleaned_data


class UsuarioEstudioCrearForm(forms.Form):
    tipo = forms.ChoiceField(
        label="Tipo de usuario",
        choices=TipoUsuario.choices,
        initial=TipoUsuario.MIEMBRO,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    username = forms.CharField(
        label="Usuario",
        max_length=150,
        validators=[UnicodeUsernameValidator()],
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    name = forms.CharField(
        label="Nombre completo",
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    email = forms.EmailField(
        label="Correo electrónico",
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    rol = forms.ModelChoiceField(
        label="Rol",
        queryset=RolEstudio.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    contacto = forms.ModelChoiceField(
        label="Contacto cliente",
        queryset=Contacto.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
        help_text=(
            "Solo para usuarios de tipo Cliente. Verá únicamente las causas "
            "vinculadas a este contacto y expresamente autorizadas."
        ),
    )
    duracion_horas = forms.IntegerField(
        label="Tiempo de vida (horas)",
        min_value=1,
        max_value=720,
        required=False,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "min": 1, "max": 720},
        ),
        help_text=(
            "Solo para clientes. Pasado este tiempo la cuenta se elimina "
            "automáticamente (por defecto 24 horas)."
        ),
    )
    password = forms.CharField(
        label="Contraseña inicial (opcional)",
        required=False,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
        help_text=(
            "Si la dejás vacía y cargás un correo, se enviará un enlace "
            "para configurar la contraseña."
        ),
    )
    permisos_extra = forms.MultipleChoiceField(
        label="Permisos adicionales",
        choices=_opciones_permisos,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    permisos_denegados = forms.MultipleChoiceField(
        label="Permisos denegados",
        choices=_opciones_permisos,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, estudio: Estudio, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.estudio = estudio
        self.fields["rol"].queryset = estudio.roles.order_by(  # type: ignore[attr-defined]
            "-es_administrador",
            "nombre",
        )
        self.fields["contacto"].queryset = _contactos_cliente_disponibles(  # type: ignore[attr-defined]
            estudio,
        )
        if not self.is_bound:
            self.initial["duracion_horas"] = getattr(
                settings,
                "CLIENTE_TTL_HORAS_DEFECTO",
                24,
            )

    def clean_username(self) -> str:
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username=username).exists():
            msg = "Ya existe un usuario con ese nombre."
            raise forms.ValidationError(msg)
        return username

    def clean_password(self) -> str:
        password = self.cleaned_data.get("password") or ""
        if password:
            validate_password(password)
        return password

    def clean(self) -> dict:
        cleaned = super().clean() or {}
        return _validar_tipo_rol_y_contacto(
            estudio=self.estudio,
            cleaned_data=cleaned,
            add_error=self.add_error,
        )


class UsuarioEstudioEditarForm(forms.ModelForm):
    expira_en = forms.DateTimeField(
        label="Vencimiento de la cuenta",
        required=False,
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local", "class": "form-control"},
            format="%Y-%m-%dT%H:%M",
        ),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        help_text="Solo para clientes. Pasada esta fecha la cuenta se elimina.",
    )
    permisos_extra = forms.MultipleChoiceField(
        label="Permisos adicionales",
        choices=_opciones_permisos,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    permisos_denegados = forms.MultipleChoiceField(
        label="Permisos denegados",
        choices=_opciones_permisos,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = User
        fields = [
            "tipo",
            "name",
            "email",
            "rol",
            "contacto",
            "expira_en",
            "permisos_extra",
            "permisos_denegados",
        ]
        labels = {
            "tipo": "Tipo de usuario",
            "name": "Nombre completo",
            "email": "Correo electrónico",
            "rol": "Rol",
            "contacto": "Contacto cliente",
        }
        widgets = {
            "tipo": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "rol": forms.Select(attrs={"class": "form-select"}),
            "contacto": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, estudio: Estudio, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.estudio = estudio
        self.fields["rol"].required = False
        self.fields["rol"].queryset = estudio.roles.order_by(  # type: ignore[attr-defined]
            "-es_administrador",
            "nombre",
        )
        self.fields["contacto"].required = False
        self.fields["contacto"].queryset = _contactos_cliente_disponibles(  # type: ignore[attr-defined]
            estudio,
            usuario_actual=self.instance if self.instance.pk else None,
        )
        if self.instance.pk and not self.is_bound:
            self.initial["permisos_extra"] = list(self.instance.permisos_extra)
            self.initial["permisos_denegados"] = list(
                self.instance.permisos_denegados,
            )
            if self.instance.expira_en is not None:
                self.initial["expira_en"] = timezone.localtime(self.instance.expira_en)

    def clean(self) -> dict:
        cleaned = super().clean() or {}
        return _validar_tipo_rol_y_contacto(
            estudio=self.estudio,
            cleaned_data=cleaned,
            add_error=self.add_error,
        )


class RolEstudioForm(forms.ModelForm):
    permisos = forms.MultipleChoiceField(
        label="Permisos",
        choices=_opciones_permisos,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = RolEstudio
        fields = ["nombre", "descripcion", "permisos"]
        labels = {
            "nombre": "Nombre del rol",
            "descripcion": "Descripción",
        }
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, estudio: Estudio, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.estudio = estudio
        if self.instance.pk and not self.is_bound:
            self.initial["permisos"] = list(self.instance.permisos)

    def clean_nombre(self) -> str:
        nombre = self.cleaned_data["nombre"].strip()
        qs = RolEstudio.objects.filter(estudio=self.estudio, nombre=nombre)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            msg = "Ya existe un rol con ese nombre en el estudio."
            raise forms.ValidationError(msg)
        return nombre

    def clean_permisos(self) -> list[str]:
        permisos = set(normalizar_permisos(self.cleaned_data.get("permisos")))
        if self.instance.pk and self.instance.es_administrador:
            permisos.update(PERMISOS_ADMINISTRACION)
        return normalizar_permisos(permisos)
