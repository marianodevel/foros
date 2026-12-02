from django.contrib import admin

from .models import Contacto
from .models import DatosCliente
from .models import DatosContraparte
from .models import DatosJuzgado
from .models import DatosPerito
from .models import Domicilio
from .models import Matricula
from .models import MedioContacto
from .models import Secretaria


class DomicilioInline(admin.TabularInline):
    model = Domicilio
    extra = 0


class MedioContactoInline(admin.TabularInline):
    model = MedioContacto
    extra = 0


class MatriculaInline(admin.TabularInline):
    model = Matricula
    fk_name = "abogado"
    extra = 0


class SecretariaInline(admin.TabularInline):
    model = Secretaria
    fk_name = "juzgado"
    extra = 0


@admin.register(Contacto)
class ContactoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "tipo", "activo"]
    list_filter = ["tipo", "activo"]
    search_fields = ["nombre"]
    inlines = [
        DomicilioInline,
        MedioContactoInline,
        MatriculaInline,
        SecretariaInline,
    ]


@admin.register(DatosCliente)
class DatosClienteAdmin(admin.ModelAdmin):
    list_display = ["contacto", "dni", "cuil", "empleadora"]
    search_fields = ["contacto__nombre", "dni", "cuil"]
    autocomplete_fields = ["contacto", "empleadora"]


@admin.register(DatosContraparte)
class DatosContraparteAdmin(admin.ModelAdmin):
    list_display = ["contacto", "dni"]
    search_fields = ["contacto__nombre", "dni"]
    autocomplete_fields = ["contacto"]


@admin.register(DatosJuzgado)
class DatosJuzgadoAdmin(admin.ModelAdmin):
    list_display = ["contacto", "instancia", "fuero"]
    search_fields = ["contacto__nombre"]
    autocomplete_fields = ["contacto"]


@admin.register(DatosPerito)
class DatosPeritoAdmin(admin.ModelAdmin):
    list_display = ["contacto", "especialidad"]
    search_fields = ["contacto__nombre", "especialidad"]
    autocomplete_fields = ["contacto"]
