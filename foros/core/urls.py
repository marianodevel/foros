from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("causas/", views.causa_lista, name="causa_lista"),
    path("causas/nueva/", views.causa_formulario, name="causa_crear"),
    path("causas/<int:pk>/", views.causa_detalle, name="causa_detalle"),
    path("causas/<int:pk>/editar/", views.causa_formulario, name="causa_editar"),
    path("causas/<int:pk>/eliminar/", views.causa_eliminar, name="causa_eliminar"),
    path(
        "causas/<int:pk>/contactos/agregar/",
        views.causa_contacto_agregar,
        name="causa_contacto_agregar",
    ),
    path(
        "causas/<int:pk>/contactos/<int:vinculo_pk>/quitar/",
        views.causa_contacto_quitar,
        name="causa_contacto_quitar",
    ),
    path("cuentas/", views.cuentas, name="cuentas"),
    path(
        "cuentas/<int:pk>/eliminar/",
        views.cuenta_eliminar,
        name="cuenta_eliminar",
    ),
]
