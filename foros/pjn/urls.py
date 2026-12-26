"""Rutas de la integración con PJN (SCW v3.3.0)."""

from __future__ import annotations

from django.urls import path

from . import views

app_name = "pjn"

urlpatterns = [
    path("", views.indice, name="indice"),
    path("novedades/", views.novedades, name="novedades"),
    path("novedades/limpiar/", views.limpiar_novedades, name="limpiar_novedades"),
    path("sincronizar/", views.sincronizar, name="sincronizar"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path(
        "sincronizar/expedientes/",
        views.sincronizar_expedientes,
        name="sincronizar_expedientes",
    ),
    path(
        "sincronizar/actuaciones/",
        views.sincronizar_actuaciones,
        name="sincronizar_actuaciones",
    ),
    path(
        "descargar/documentos/",
        views.descargar_documentos_todos,
        name="descargar_documentos_todos",
    ),
    path(
        "descargar/individual/",
        views.iniciar_descarga_individual,
        name="iniciar_descarga_individual",
    ),
    path(
        "estado/<str:nombre_fase>/",
        views.fragmento_estado,
        name="fragmento_estado",
    ),
    path(
        "estado/<str:nombre_fase>/cancelar/",
        views.cancelar_tarea,
        name="cancelar_tarea",
    ),
    path(
        "estado/<str:nombre_fase>/resetear/",
        views.resetear_estado,
        name="resetear_estado",
    ),
    path(
        "fragmentos/pdfs/",
        views.fragmento_pdfs,
        name="fragmento_pdfs",
    ),
    path(
        "exportar/expedientes/",
        views.exportar_expedientes_csv,
        name="exportar_expedientes_csv",
    ),
    path(
        "novedades/vistas/",
        views.marcar_novedades_vistas,
        name="marcar_novedades_vistas",
    ),
    path(
        "expedientes/<int:pk>/",
        views.expediente_detalle,
        name="expediente_detalle",
    ),
    path(
        "expedientes/<int:pk>/sincronizar/",
        views.sincronizar_expediente,
        name="sincronizar_expediente",
    ),
    path(
        "expedientes/<int:pk>/descargar-pdfs/",
        views.descargar_pdfs_expediente,
        name="descargar_pdfs_expediente",
    ),
    path(
        "expedientes/<int:pk>/consolidar/",
        views.consolidar_expediente,
        name="consolidar_expediente",
    ),
    path(
        "expedientes/<int:pk>/consolidado/",
        views.descargar_consolidado_por_expediente,
        name="descargar_consolidado_por_expediente",
    ),
    path(
        "consolidados/<int:pk>/descargar/",
        views.descargar_consolidado,
        name="descargar_consolidado",
    ),
    path(
        "actuaciones/<int:pk>/pdf/",
        views.descargar_pdf_actuacion,
        name="descargar_pdf_actuacion",
    ),
]
