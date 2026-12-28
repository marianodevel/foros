from django.urls import path

from . import views_estudio

app_name = "estudio"
urlpatterns = [
    path("", views_estudio.inicio_estudio, name="inicio"),
    path("usuarios/", views_estudio.usuarios_lista, name="usuarios_lista"),
    path("usuarios/nuevo/", views_estudio.usuario_crear, name="usuario_crear"),
    path(
        "usuarios/<int:pk>/editar/",
        views_estudio.usuario_editar,
        name="usuario_editar",
    ),
    path(
        "usuarios/<int:pk>/estado/",
        views_estudio.usuario_cambiar_estado,
        name="usuario_cambiar_estado",
    ),
    path("roles/", views_estudio.roles_lista, name="roles_lista"),
    path("roles/nuevo/", views_estudio.rol_crear, name="rol_crear"),
    path("roles/<int:pk>/editar/", views_estudio.rol_editar, name="rol_editar"),
    path("roles/<int:pk>/eliminar/", views_estudio.rol_eliminar, name="rol_eliminar"),
    path(
        "roles-contacto/",
        views_estudio.roles_contacto_lista,
        name="roles_contacto_lista",
    ),
    path(
        "roles-contacto/nuevo/",
        views_estudio.rol_contacto_crear,
        name="rol_contacto_crear",
    ),
    path("funciones/", views_estudio.funciones_lista, name="funciones_lista"),
    path(
        "funciones/<str:codigo>/estado/",
        views_estudio.funcion_cambiar_estado,
        name="funcion_cambiar_estado",
    ),
]
