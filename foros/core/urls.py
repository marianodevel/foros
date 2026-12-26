from django.urls import path

from . import views
from . import views_tablero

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
    path(
        "causas/<int:pk>/contactos/<int:vinculo_pk>/autorizar/",
        views.causa_contacto_autorizar,
        name="causa_contacto_autorizar",
    ),
    path("cuentas/", views.cuentas, name="cuentas"),
    path(
        "cuentas/<int:pk>/eliminar/",
        views.cuenta_eliminar,
        name="cuenta_eliminar",
    ),
    path("tablero/", views_tablero.tablero_causas, name="tablero_causas"),
    path(
        "tablero/causa/<int:causa_pk>/celda/nueva/",
        views_tablero.tablero_celda_crear,
        name="tablero_celda_crear",
    ),
    path(
        "tablero/celda/<int:pk>/editar/",
        views_tablero.tablero_celda_editar,
        name="tablero_celda_editar",
    ),
    path(
        "tablero/celda/<int:pk>/eliminar/",
        views_tablero.tablero_celda_eliminar,
        name="tablero_celda_eliminar",
    ),
    path(
        "tablero/causa/<int:causa_pk>/importar/",
        views_tablero.tablero_importar_eventos,
        name="tablero_importar_eventos",
    ),
    path(
        "tablero/causa/<int:causa_pk>/mover/",
        views_tablero.tablero_reordenar_columna,
        name="tablero_reordenar_columna",
    ),
    path(
        "tablero/celda/<int:pk>/mover/",
        views_tablero.tablero_reordenar_celda,
        name="tablero_reordenar_celda",
    ),
    path(
        "tablero/causa/<int:causa_pk>/inactiva/",
        views_tablero.tablero_toggle_inactiva,
        name="tablero_toggle_inactiva",
    ),
    path(
        "tablero/reordenar-columnas/",
        views_tablero.tablero_reordenar_columnas_json,
        name="tablero_reordenar_columnas_json",
    ),
    path(
        "tablero/reordenar-celdas/",
        views_tablero.tablero_reordenar_celdas_json,
        name="tablero_reordenar_celdas_json",
    ),
]
