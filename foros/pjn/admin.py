"""Registro de modelos PJN en el admin de Django."""

from __future__ import annotations

from django.contrib import admin

from .models import ActuacionPJN
from .models import DocumentoConsolidadoPJN
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN


@admin.register(SesionPJN)
class SesionPJNAdmin(admin.ModelAdmin):
    list_display = (
        "cuit",
        "nombre_usuario",
        "estado",
        "perfil_activo",
        "incluir_fuera_de_tramite",
        "ultimo_polling",
        "fallos_consecutivos",
    )
    list_filter = ("estado", "incluir_fuera_de_tramite")
    search_fields = ("cuit", "nombre_usuario")
    exclude = ("tokens_cifrados",)


@admin.register(ExpedientePJN)
class ExpedientePJNAdmin(admin.ModelAdmin):
    list_display = (
        "clave",
        "cuit_usuario",
        "situacion",
        "es_relacionado",
        "es_favorito",
        "fuera_de_tramite",
        "fecha_ult_actuacion",
    )
    list_filter = (
        "es_relacionado",
        "es_favorito",
        "fuera_de_tramite",
        "camara_abreviatura",
    )
    search_fields = ("clave", "caratula", "cuit_usuario")


@admin.register(ActuacionPJN)
class ActuacionPJNAdmin(admin.ModelAdmin):
    list_display = (
        "expediente",
        "pjn_id",
        "tipo",
        "fecha_actuacion",
        "tiene_documento",
    )
    list_filter = ("tiene_documento", "tipo")
    search_fields = ("detalle", "expediente__clave")


@admin.register(NovedadPJN)
class NovedadPJNAdmin(admin.ModelAdmin):
    list_display = (
        "expediente",
        "cuit_usuario",
        "tipo",
        "cantidad_actuaciones",
        "procesada",
        "vista",
        "detectada_en",
    )
    list_filter = ("tipo", "procesada", "vista")
    search_fields = ("expediente__clave", "cuit_usuario", "detalle")


@admin.register(DocumentoConsolidadoPJN)
class DocumentoConsolidadoPJNAdmin(admin.ModelAdmin):
    list_display = (
        "expediente",
        "nombre_original",
        "cantidad_documentos",
        "total_documentos_expediente",
        "es_parcial",
        "fecha_creacion",
    )
    list_filter = ("es_parcial",)
    search_fields = (
        "nombre_original",
        "expediente__clave",
        "expediente__cuit_usuario",
    )
