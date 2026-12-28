"""Rutas REST de PJN."""

from django.urls import path

from . import views

urlpatterns = [
    path("estado/", views.PjnEstadoAPIView.as_view(), name="api-pjn-estado"),
    path("login/", views.PjnLoginAPIView.as_view(), name="api-pjn-login"),
    path("logout/", views.PjnLogoutAPIView.as_view(), name="api-pjn-logout"),
    path(
        "expedientes/",
        views.PjnExpedientesAPIView.as_view(),
        name="api-pjn-expedientes",
    ),
    path(
        "expedientes/<int:pk>/actuaciones/",
        views.PjnActuacionesAPIView.as_view(),
        name="api-pjn-actuaciones",
    ),
    path(
        "novedades/",
        views.PjnNovedadesAPIView.as_view(),
        name="api-pjn-novedades",
    ),
    path(
        "novedades/vistas/",
        views.PjnMarcarNovedadesVistasAPIView.as_view(),
        name="api-pjn-novedades-vistas",
    ),
    path(
        "sincronizar/",
        views.PjnSincronizarAPIView.as_view(),
        name="api-pjn-sincronizar",
    ),
]
