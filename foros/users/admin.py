from allauth.account.decorators import secure_admin_login
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import admin as auth_admin
from django.utils.translation import gettext_lazy as _

from .forms import UserAdminChangeForm
from .forms import UserAdminCreationForm
from .models import Estudio
from .models import RolEstudio
from .models import User

if settings.DJANGO_ADMIN_FORCE_ALLAUTH:
    # Force the `admin` sign in process to go through the `django-allauth` workflow:
    # https://docs.allauth.org/en/latest/common/admin.html#admin
    admin.autodiscover()
    admin.site.login = secure_admin_login(admin.site.login)  # type: ignore[method-assign]


@admin.register(Estudio)
class EstudioAdmin(admin.ModelAdmin):
    list_display = ["nombre", "slug", "activo", "creado"]
    list_filter = ["activo"]
    search_fields = ["nombre", "slug"]
    prepopulated_fields = {"slug": ("nombre",)}


@admin.register(RolEstudio)
class RolEstudioAdmin(admin.ModelAdmin):
    list_display = ["nombre", "estudio", "es_administrador", "es_predefinido"]
    list_filter = ["estudio", "es_administrador", "es_predefinido"]
    search_fields = ["nombre", "estudio__nombre"]


@admin.register(User)
class UserAdmin(auth_admin.UserAdmin):
    form = UserAdminChangeForm
    add_form = UserAdminCreationForm
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (_("Personal info"), {"fields": ("name", "email")}),
        (
            _("Estudio y permisos"),
            {
                "fields": (
                    "estudio",
                    "tipo",
                    "contacto",
                    "expira_en",
                    "rol",
                    "permisos_extra",
                    "permisos_denegados",
                ),
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    list_display = [
        "username",
        "name",
        "estudio",
        "tipo",
        "rol",
        "expira_en",
        "is_active",
        "is_superuser",
    ]
    list_filter = ["estudio", "tipo", "rol", "is_active", "is_staff", "is_superuser"]
    search_fields = ["username", "name", "email"]
