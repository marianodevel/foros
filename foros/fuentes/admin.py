from django.contrib import admin

from .models import Cita
from .models import Documento


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = (
        "fuente",
        "id_externo",
        "tipo",
        "titulo_corto",
        "fecha",
        "actualizado",
    )
    list_filter = ("fuente", "tipo")
    search_fields = ("id_externo", "titulo", "resumen", "organismo")
    readonly_fields = ("actualizado",)

    @admin.display(description="Título")
    def titulo_corto(self, obj: Documento) -> str:
        return obj.titulo[:80]


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ("id", "titulo_corto", "content_type", "object_id", "creada")
    list_filter = ("content_type",)
    search_fields = ("titulo_citado", "object_id")
    readonly_fields = ("creada",)

    @admin.display(description="Título citado")
    def titulo_corto(self, obj: Cita) -> str:
        return obj.titulo_citado[:80]
