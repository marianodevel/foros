"""Rutas REST de SIPED."""

from django.urls import path

from . import views

urlpatterns = [
    path("estado/", views.SipedEstadoAPIView.as_view(), name="api-siped-estado"),
    path("login/", views.SipedLoginAPIView.as_view(), name="api-siped-login"),
    path("logout/", views.SipedLogoutAPIView.as_view(), name="api-siped-logout"),
    path(
        "expedientes/",
        views.SipedExpedientesAPIView.as_view(),
        name="api-siped-expedientes",
    ),
    path(
        "expedientes/<int:pk>/movimientos/",
        views.SipedMovimientosAPIView.as_view(),
        name="api-siped-movimientos",
    ),
    path(
        "novedades/",
        views.SipedNovedadesAPIView.as_view(),
        name="api-siped-novedades",
    ),
    path(
        "novedades/vistas/",
        views.SipedMarcarNovedadesVistasAPIView.as_view(),
        name="api-siped-novedades-vistas",
    ),
    path(
        "sincronizar/",
        views.SipedSincronizarAPIView.as_view(),
        name="api-siped-sincronizar",
    ),
]
