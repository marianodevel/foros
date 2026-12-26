"""Rutas de la integración con PJN (SCW v3.3.0)."""

from __future__ import annotations

from django.urls import path

from . import views

app_name = "pjn"

urlpatterns = [
    path("", views.indice, name="indice"),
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
        "actuaciones/<int:pk>/pdf/",
        views.descargar_pdf_actuacion,
        name="descargar_pdf_actuacion",
    ),
]
