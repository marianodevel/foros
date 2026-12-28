from django.contrib import admin

from .models import Causa
from .models import CausaContacto
from .models import CausaUsuario
from .models import CuentaExterna
from .models import EstadoFuncionEstudio
from .models import EstadoFuncionGlobal
from .models import RolContacto
from .models import SistemaExterno


@admin.register(SistemaExterno)
class SistemaExternoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "codigo", "activo"]
    list_filter = ["activo"]
    search_fields = ["nombre", "codigo"]


@admin.register(RolContacto)
class RolContactoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "tipo_contacto"]
    list_filter = ["tipo_contacto"]
    search_fields = ["nombre"]


class CausaUsuarioInline(admin.TabularInline):
    model = CausaUsuario
    extra = 0
    autocomplete_fields = ["usuario"]


class CausaContactoInline(admin.TabularInline):
    model = CausaContacto
    extra = 0
    autocomplete_fields = ["contacto", "rol"]
    fields = ["contacto", "rol", "autorizado_portal"]


@admin.register(Causa)
class CausaAdmin(admin.ModelAdmin):
    list_display = ["numero", "caratula", "tipo", "estado", "juzgado", "sistema"]
    list_filter = ["tipo", "estado", "sistema"]
    search_fields = ["numero", "caratula"]
    autocomplete_fields = ["juzgado", "organismo"]
    inlines = [CausaUsuarioInline, CausaContactoInline]


@admin.register(CuentaExterna)
class CuentaExternaAdmin(admin.ModelAdmin):
    list_display = ["usuario", "sistema", "identificador", "activo"]
    list_filter = ["sistema", "activo"]
    search_fields = ["usuario__username", "identificador"]
    autocomplete_fields = ["usuario", "sistema"]


@admin.register(EstadoFuncionGlobal)
class EstadoFuncionGlobalAdmin(admin.ModelAdmin):
    list_display = ["codigo", "activa", "motivo", "actualizado"]
    list_filter = ["activa"]
    search_fields = ["codigo", "motivo"]


@admin.register(EstadoFuncionEstudio)
class EstadoFuncionEstudioAdmin(admin.ModelAdmin):
    list_display = [
        "estudio",
        "codigo",
        "habilitada_sistema",
        "activa_estudio",
        "actualizado",
    ]
    list_filter = ["codigo", "habilitada_sistema", "activa_estudio", "estudio"]
    search_fields = ["estudio__nombre", "codigo"]
    autocomplete_fields = ["estudio"]
