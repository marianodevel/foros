from django.urls import path

from . import views

app_name = "agenda"
urlpatterns = [
    path("", views.agenda_lista, name="lista"),
    path("calendario/", views.calendario, name="calendario"),
    path("dia/", views.agenda_dia, name="dia"),
    path("eventos/nuevo/", views.evento_formulario, name="evento_crear"),
    path("eventos/<int:pk>/", views.evento_detalle, name="evento_detalle"),
    path("eventos/<int:pk>/editar/", views.evento_formulario, name="evento_editar"),
    path("eventos/<int:pk>/eliminar/", views.evento_eliminar, name="evento_eliminar"),
    path("citas/nueva/", views.cita_formulario, name="cita_crear"),
    path("citas/<int:pk>/", views.cita_detalle, name="cita_detalle"),
    path("citas/<int:pk>/editar/", views.cita_formulario, name="cita_editar"),
    path("citas/<int:pk>/eliminar/", views.cita_eliminar, name="cita_eliminar"),
]
