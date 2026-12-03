from django.contrib import admin

from .models import Cita
from .models import Evento


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = ["titulo", "inicio", "tipo", "estado", "causa"]
    list_filter = ["tipo", "estado"]
    search_fields = ["titulo", "causa__numero", "causa__caratula"]
    autocomplete_fields = ["causa"]
    date_hierarchy = "inicio"


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ["titulo", "inicio", "estado", "contacto"]
    list_filter = ["estado"]
    search_fields = ["titulo", "contacto__nombre"]
    autocomplete_fields = ["contacto"]
    date_hierarchy = "inicio"
