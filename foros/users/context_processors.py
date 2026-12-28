from foros.core.funciones import funcion_activa
from foros.core.funciones_catalogo import Funcion


def allauth_settings(request):
    """Expose some settings from django-allauth in templates."""
    return {
        "ACCOUNT_ALLOW_REGISTRATION": funcion_activa(Funcion.REGISTRO_PUBLICO.value),
    }


def permisos_estudio(request):
    """Expone los permisos efectivos del usuario autenticado a los templates."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated or not usuario.is_active:
        return {
            "permisos_usuario": frozenset(),
            "puede_administrar_usuarios": False,
            "puede_administrar_roles": False,
            "puede_administrar_estudio": False,
            "es_administrador_estudio": False,
            "es_usuario_cliente": False,
        }

    permisos = usuario.permisos_efectivos()
    puede_usuarios = "estudio.administrar_usuarios" in permisos
    puede_roles = "estudio.administrar_roles" in permisos
    es_admin = bool(usuario.es_administrador_estudio())
    return {
        "permisos_usuario": permisos,
        "puede_administrar_usuarios": puede_usuarios,
        "puede_administrar_roles": puede_roles,
        "puede_administrar_estudio": puede_usuarios or puede_roles or es_admin,
        "es_administrador_estudio": es_admin,
        "es_usuario_cliente": bool(usuario.es_cliente),
    }
