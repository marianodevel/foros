from django.urls import path

from . import views

app_name = "fuentes"

urlpatterns = [
    path("", views.buscar, name="buscar"),
    path("catalogo/", views.catalogo, name="catalogo"),
    path("documentos/<int:pk>/", views.documento_detalle, name="documento_detalle"),
    path("citas/crear/", views.cita_crear, name="cita_crear"),
    path("citas/<int:pk>/eliminar/", views.cita_eliminar, name="cita_eliminar"),
]
