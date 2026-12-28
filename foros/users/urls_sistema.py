from django.urls import path

from . import views_sistema

app_name = "sistema"
urlpatterns = [
    path("", views_sistema.resumen, name="resumen"),
    path("estudios/", views_sistema.estudios_lista, name="estudios_lista"),
    path("estudios/nuevo/", views_sistema.estudio_crear, name="estudio_crear"),
    path(
        "estudios/<int:pk>/",
        views_sistema.estudio_detalle,
        name="estudio_detalle",
    ),
    path(
        "estudios/<int:pk>/editar/",
        views_sistema.estudio_editar,
        name="estudio_editar",
    ),
    path(
        "estudios/<int:pk>/estado/",
        views_sistema.estudio_cambiar_estado,
        name="estudio_cambiar_estado",
    ),
    path("usuarios/", views_sistema.usuarios_lista, name="usuarios_lista"),
    path("usuarios/nuevo/", views_sistema.usuario_crear, name="usuario_crear"),
    path(
        "usuarios/purgar-clientes/",
        views_sistema.purgar_clientes,
        name="purgar_clientes",
    ),
    path(
        "usuarios/<int:pk>/editar/",
        views_sistema.usuario_editar,
        name="usuario_editar",
    ),
    path(
        "usuarios/<int:pk>/estado/",
        views_sistema.usuario_cambiar_estado,
        name="usuario_cambiar_estado",
    ),
    path(
        "sistemas-externos/",
        views_sistema.sistemas_lista,
        name="sistemas_lista",
    ),
    path(
        "sistemas-externos/nuevo/",
        views_sistema.sistema_crear,
        name="sistema_crear",
    ),
    path(
        "sistemas-externos/<int:pk>/editar/",
        views_sistema.sistema_editar,
        name="sistema_editar",
    ),
    path(
        "sistemas-externos/<int:pk>/estado/",
        views_sistema.sistema_cambiar_estado,
        name="sistema_cambiar_estado",
    ),
    path(
        "roles-contacto/",
        views_sistema.roles_contacto_lista,
        name="roles_contacto_lista",
    ),
    path(
        "roles-contacto/nuevo/",
        views_sistema.rol_contacto_crear,
        name="rol_contacto_crear",
    ),
    path(
        "roles-contacto/<int:pk>/editar/",
        views_sistema.rol_contacto_editar,
        name="rol_contacto_editar",
    ),
    path(
        "roles-contacto/<int:pk>/eliminar/",
        views_sistema.rol_contacto_eliminar,
        name="rol_contacto_eliminar",
    ),
    path("funciones/", views_sistema.funciones_lista, name="funciones_lista"),
    path(
        "funciones/<str:codigo>/estado/",
        views_sistema.funcion_cambiar_estado,
        name="funcion_cambiar_estado",
    ),
    path(
        "estudios/<int:pk>/funciones/<str:codigo>/plan/",
        views_sistema.estudio_funcion_cambiar_plan,
        name="estudio_funcion_cambiar_plan",
    ),
]
