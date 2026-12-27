from django.urls import path

from . import views

app_name = "fuentes_api"

urlpatterns = [
    path("", views.FuentesView.as_view(), name="catalogo"),
    path("buscar/", views.BuscarView.as_view(), name="buscar"),
    path(
        "documentos/<int:pk>/",
        views.DocumentoView.as_view(),
        name="documento-detalle",
    ),
    path("citas/", views.CitaListCreateView.as_view(), name="cita-lista"),
    path("citas/<int:pk>/", views.CitaDetailView.as_view(), name="cita-detalle"),
]
