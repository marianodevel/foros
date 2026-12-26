"""Formularios del panel de administración para superusuarios (/sistema/)."""

from __future__ import annotations

from django import forms
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno

from .models import Estudio
from .models import RolEstudio
from .models import TipoUsuario
from .models import User
from .services import MENSAJE_ULTIMO_ESTUDIO_ACTIVO


def _validar_cliente_global(
    *,
    cleaned_data: dict,
    add_error,
    usuario_actual: User | None,
) -> dict:
    estudio = cleaned_data.get("estudio")
    contacto = cleaned_data.get("contacto")
    if cleaned_data.get("is_superuser"):
        add_error(
            "is_superuser",
            "Un usuario de tipo cliente no puede ser superusuario.",
        )
    if cleaned_data.get("is_staff"):
        add_error(
            "is_staff",
            "Un usuario de tipo cliente no puede tener acceso staff.",
        )
    if contacto is None:
        add_error(
            "contacto",
            "Seleccioná el contacto cliente al que se vincula este usuario.",
        )
    elif estudio is not None and (
        contacto.estudio_id != estudio.pk or contacto.tipo != TipoContacto.CLIENTE
    ):
        add_error(
            "contacto",
            "El contacto debe ser de tipo cliente y pertenecer al mismo estudio.",
        )
    if "duracion_horas" in cleaned_data and cleaned_data["duracion_horas"] is None:
        cleaned_data["duracion_horas"] = getattr(
            settings,
            "CLIENTE_TTL_HORAS_DEFECTO",
            24,
        )
    expira_en = cleaned_data.get("expira_en")
    if expira_en is not None and expira_en <= timezone.now():
        if usuario_actual is None or expira_en != usuario_actual.expira_en:
            add_error(
                "expira_en",
                "La fecha de vencimiento debe ser posterior al momento actual.",
            )
    cleaned_data["rol"] = None
    return cleaned_data


def _validar_coherencia_global(
    *,
    cleaned_data: dict,
    add_error,
    usuario_actual: User | None = None,
) -> dict:
    estudio = cleaned_data.get("estudio")
    tipo = cleaned_data.get("tipo") or TipoUsuario.MIEMBRO
    if tipo == TipoUsuario.CLIENTE:
        return _validar_cliente_global(
            cleaned_data=cleaned_data,
            add_error=add_error,
            usuario_actual=usuario_actual,
        )
    rol = cleaned_data.get("rol")
    if rol is None:
        add_error("rol", "Seleccioná un rol para el miembro del estudio.")
    elif estudio is not None and rol.estudio_id != estudio.pk:
        add_error("rol", "El rol debe pertenecer al estudio seleccionado.")
    cleaned_data["contacto"] = None
    cleaned_data["expira_en"] = None
    return cleaned_data


class EstudioCrearForm(forms.ModelForm):
    slug = forms.SlugField(
        label="Slug",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        help_text="Identificador en URL. Si lo dejás vacío se genera desde el nombre.",
    )
    admin_username = forms.CharField(
        label="Usuario administrador",
        max_length=150,
        required=False,
        validators=[UnicodeUsernameValidator()],
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    admin_name = forms.CharField(
        label="Nombre completo",
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    admin_email = forms.EmailField(
        label="Correo electrónico",
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    admin_password = forms.CharField(
        label="Contraseña inicial (opcional)",
        required=False,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
        help_text="Si queda vacía y hay correo, se envía enlace de activación.",
    )

    class Meta:
        model = Estudio
        fields = ["nombre", "slug", "activo"]
        labels = {"nombre": "Nombre del estudio", "activo": "Estudio activo"}
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "activo": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean(self) -> dict:
        cleaned = super().clean() or {}
        nombre = (cleaned.get("nombre") or "").strip()
        slug = (cleaned.get("slug") or "").strip()
        if not slug and nombre:
            slug = slugify(nombre)
            cleaned["slug"] = slug
        if slug and Estudio.objects.filter(slug=slug).exists():
            self.add_error("slug", "Ya existe un estudio con ese slug.")

        admin_username = (cleaned.get("admin_username") or "").strip()
        tiene_datos_admin = any(
            (cleaned.get(c) or "").strip()
            for c in ("admin_name", "admin_email", "admin_password")
        )
        if tiene_datos_admin and not admin_username:
            self.add_error(
                "admin_username",
                "Indicá un usuario para crear el administrador inicial.",
            )
        if admin_username and User.objects.filter(username=admin_username).exists():
            self.add_error(
                "admin_username",
                "Ya existe un usuario con ese nombre.",
            )
        admin_password = cleaned.get("admin_password") or ""
        if admin_password:
            try:
                validate_password(admin_password)
            except forms.ValidationError as exc:
                self.add_error("admin_password", exc)
        return cleaned


class EstudioEditarForm(forms.ModelForm):
    class Meta:
        model = Estudio
        fields = ["nombre", "slug", "activo"]
        labels = {
            "nombre": "Nombre del estudio",
            "slug": "Slug",
            "activo": "Estudio activo",
        }
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "slug": forms.TextInput(attrs={"class": "form-control"}),
            "activo": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_activo(self) -> bool:
        activo = bool(self.cleaned_data.get("activo"))
        if not activo and self.instance.pk and self.instance.activo:
            otros = (
                Estudio.objects.filter(activo=True)
                .exclude(pk=self.instance.pk)
                .exists()
            )
            if not otros:
                raise forms.ValidationError(MENSAJE_ULTIMO_ESTUDIO_ACTIVO)
        return activo


class UsuarioGlobalCrearForm(forms.Form):
    estudio = forms.ModelChoiceField(
        label="Estudio",
        queryset=Estudio.objects.order_by("nombre"),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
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
        label="Rol en el estudio",
        queryset=RolEstudio.objects.select_related("estudio").order_by(
            "estudio__nombre",
            "-es_administrador",
            "nombre",
        ),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    contacto = forms.ModelChoiceField(
        label="Contacto cliente",
        queryset=Contacto.objects.filter(
            tipo=TipoContacto.CLIENTE,
            activo=True,
            usuario_portal__isnull=True,
        )
        .select_related("estudio")
        .order_by("estudio__nombre", "nombre"),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    duracion_horas = forms.IntegerField(
        label="Tiempo de vida (horas)",
        min_value=1,
        max_value=720,
        required=False,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "min": 1, "max": 720},
        ),
        help_text="Solo para clientes (por defecto 24 horas).",
    )
    is_superuser = forms.BooleanField(
        label="Superusuario del sistema",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    is_staff = forms.BooleanField(
        label="Acceso staff (Django Admin)",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    password = forms.CharField(
        label="Contraseña inicial (opcional)",
        required=False,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
        help_text="Si queda vacía y hay correo, se envía enlace de activación.",
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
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
        return _validar_coherencia_global(
            cleaned_data=cleaned,
            add_error=self.add_error,
        )


class UsuarioGlobalEditarForm(forms.ModelForm):
    expira_en = forms.DateTimeField(
        label="Vencimiento de la cuenta",
        required=False,
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local", "class": "form-control"},
            format="%Y-%m-%dT%H:%M",
        ),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        help_text="Solo para clientes.",
    )

    class Meta:
        model = User
        fields = [
            "estudio",
            "tipo",
            "name",
            "email",
            "rol",
            "contacto",
            "expira_en",
            "is_superuser",
            "is_staff",
            "is_active",
        ]
        labels = {
            "estudio": "Estudio",
            "tipo": "Tipo de usuario",
            "name": "Nombre completo",
            "email": "Correo electrónico",
            "rol": "Rol en el estudio",
            "contacto": "Contacto cliente",
            "is_superuser": "Superusuario del sistema",
            "is_staff": "Acceso staff (Django Admin)",
            "is_active": "Cuenta activa",
        }
        widgets = {
            "estudio": forms.Select(attrs={"class": "form-select"}),
            "tipo": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "rol": forms.Select(attrs={"class": "form-select"}),
            "contacto": forms.Select(attrs={"class": "form-select"}),
            "is_superuser": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_staff": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["rol"].required = False
        self.fields["rol"].queryset = RolEstudio.objects.select_related(  # type: ignore[attr-defined]
            "estudio",
        ).order_by("estudio__nombre", "-es_administrador", "nombre")
        self.fields["contacto"].required = False
        contactos_qs = Contacto.objects.filter(
            tipo=TipoContacto.CLIENTE,
            activo=True,
        ).select_related("estudio")
        if self.instance.pk:
            contactos_qs = contactos_qs.filter(
                Q(usuario_portal__isnull=True) | Q(usuario_portal=self.instance),
            )
        else:
            contactos_qs = contactos_qs.filter(usuario_portal__isnull=True)
        self.fields["contacto"].queryset = contactos_qs.order_by(  # type: ignore[attr-defined]
            "estudio__nombre",
            "nombre",
        )
        if self.instance.pk and self.instance.expira_en and not self.is_bound:
            self.initial["expira_en"] = timezone.localtime(self.instance.expira_en)

    def clean(self) -> dict:
        cleaned = super().clean() or {}
        return _validar_coherencia_global(
            cleaned_data=cleaned,
            add_error=self.add_error,
            usuario_actual=self.instance if self.instance.pk else None,
        )


class SistemaExternoForm(forms.ModelForm):
    class Meta:
        model = SistemaExterno
        fields = ["codigo", "nombre", "activo"]
        labels = {"codigo": "Código", "nombre": "Nombre", "activo": "Activo"}
        widgets = {
            "codigo": forms.TextInput(attrs={"class": "form-control"}),
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "activo": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class RolContactoForm(forms.ModelForm):
    class Meta:
        model = RolContacto
        fields = ["nombre", "tipo_contacto"]
        labels = {"nombre": "Nombre", "tipo_contacto": "Tipo de contacto (opcional)"}
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "tipo_contacto": forms.Select(attrs={"class": "form-select"}),
        }
