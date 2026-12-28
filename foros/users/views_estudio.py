"""Vistas de administración del estudio: usuarios, roles y permisos."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from foros.contactos.constants import TipoContacto
from foros.core.funciones import establecer_funcion_estudio
from foros.core.funciones import estados_funciones_estudio
from foros.core.funciones import evaluar_funcion
from foros.core.funciones import requiere_funcion
from foros.core.funciones_catalogo import CategoriaFuncion
from foros.core.funciones_catalogo import Funcion
from foros.core.models import RolContacto
from foros.core.permisos import puede_administrar_roles
from foros.core.permisos import puede_administrar_usuarios
from foros.core.permisos import requiere_administrador_estudio
from foros.core.permisos import requiere_permiso

from .forms import RolEstudioForm
from .forms import UsuarioEstudioCrearForm
from .forms import UsuarioEstudioEditarForm
from .forms_sistema import RolContactoForm
from .models import RolEstudio
from .models import User
from .permisos_catalogo import ETIQUETAS_PERMISOS
from .permisos_catalogo import PERMISOS_POR_MODULO
from .permisos_catalogo import PermisoEstudio
from .services import actualizar_usuario_en_estudio
from .services import cambiar_estado_usuario
from .services import crear_usuario_en_estudio
from .services import eliminar_rol_estudio
from .services import purgar_clientes_expirados


def _etiquetas_de(codigos: list[str]) -> list[str]:
    return [ETIQUETAS_PERMISOS.get(codigo, codigo) for codigo in codigos]


def _extraer_mensaje_validacion(exc: ValidationError) -> str:
    if hasattr(exc, "message_dict"):
        partes = [
            mensaje
            for lista in exc.message_dict.values()
            for mensaje in lista
        ]
        return " ".join(partes)
    return " ".join(exc.messages)


@login_required
def inicio_estudio(request):
    if puede_administrar_usuarios(request.user):
        return redirect("estudio:usuarios_lista")
    if puede_administrar_roles(request.user):
        return redirect("estudio:roles_lista")
    if request.user.es_administrador_estudio():
        return redirect("estudio:funciones_lista")
    raise PermissionDenied


@requiere_permiso(PermisoEstudio.ADMINISTRAR_USUARIOS.value)
def usuarios_lista(request):
    estudio = request.user.estudio
    purgar_clientes_expirados(estudio=estudio)
    usuarios = list(
        estudio.usuarios.select_related("rol", "contacto").order_by(
            "-is_active",
            "username",
        ),
    )
    for usuario in usuarios:
        usuario.extra_etiquetas = _etiquetas_de(usuario.permisos_extra)
        usuario.denegados_etiquetas = _etiquetas_de(usuario.permisos_denegados)
    return render(
        request,
        "users/estudio/usuarios_lista.html",
        {
            "estudio": estudio,
            "usuarios": usuarios,
            "tab_activa": "usuarios",
        },
    )


@requiere_permiso(PermisoEstudio.ADMINISTRAR_USUARIOS.value)
def usuario_crear(request):
    estudio = request.user.estudio
    form = UsuarioEstudioCrearForm(request.POST or None, estudio=estudio)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        password = datos.get("password") or ""
        try:
            usuario = crear_usuario_en_estudio(
                estudio=estudio,
                username=datos["username"],
                name=datos.get("name", ""),
                email=datos.get("email", ""),
                tipo=datos.get("tipo", "miembro"),
                contacto=datos.get("contacto"),
                rol=datos.get("rol"),
                permisos_extra=datos.get("permisos_extra", []),
                permisos_denegados=datos.get("permisos_denegados", []),
                password=password,
                enviar_invitacion=not password,
                request=request,
                duracion_horas=datos.get("duracion_horas"),
            )
        except ValidationError as exc:
            form.add_error(None, _extraer_mensaje_validacion(exc))
        else:
            if password:
                messages.success(
                    request,
                    f"Usuario {usuario.username} creado con contraseña inicial.",
                )
            elif usuario.email:
                messages.success(
                    request,
                    f"Usuario {usuario.username} creado. "
                    "Se envió un correo para configurar su contraseña.",
                )
            else:
                messages.success(
                    request,
                    f"Usuario {usuario.username} creado sin contraseña.",
                )
            return redirect("estudio:usuarios_lista")

    return render(
        request,
        "users/estudio/usuario_form.html",
        {
            "estudio": estudio,
            "form": form,
            "es_nuevo": True,
            "titulo": "Nuevo usuario",
            "cancelar": reverse("estudio:usuarios_lista"),
            "modulos_permisos": PERMISOS_POR_MODULO,
            "tab_activa": "usuarios",
        },
    )


@requiere_permiso(PermisoEstudio.ADMINISTRAR_USUARIOS.value)
def usuario_editar(request, pk: int):
    estudio = request.user.estudio
    objetivo = get_object_or_404(
        User.objects.select_related("rol").filter(estudio=estudio),
        pk=pk,
    )
    if objetivo.esta_expirado:
        objetivo.delete()
        raise Http404
    form = UsuarioEstudioEditarForm(
        request.POST or None,
        instance=objetivo,
        estudio=estudio,
    )
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            actualizar_usuario_en_estudio(
                objetivo,
                name=datos.get("name", ""),
                email=datos.get("email", ""),
                tipo=datos.get("tipo"),
                contacto=datos.get("contacto"),
                rol=datos.get("rol"),
                permisos_extra=datos.get("permisos_extra", []),
                permisos_denegados=datos.get("permisos_denegados", []),
                expira_en=datos.get("expira_en"),
            )
        except ValidationError as exc:
            form.add_error(None, _extraer_mensaje_validacion(exc))
        else:
            messages.success(
                request,
                f"Usuario {objetivo.username} actualizado.",
            )
            return redirect("estudio:usuarios_lista")

    return render(
        request,
        "users/estudio/usuario_form.html",
        {
            "estudio": estudio,
            "form": form,
            "objetivo": objetivo,
            "es_nuevo": False,
            "titulo": f"Editar usuario: {objetivo.username}",
            "cancelar": reverse("estudio:usuarios_lista"),
            "modulos_permisos": PERMISOS_POR_MODULO,
            "tab_activa": "usuarios",
        },
    )


@requiere_permiso(PermisoEstudio.ADMINISTRAR_USUARIOS.value)
@require_POST
def usuario_cambiar_estado(request, pk: int):
    estudio = request.user.estudio
    objetivo = get_object_or_404(
        User.objects.select_related("rol").filter(estudio=estudio),
        pk=pk,
    )
    nuevo_estado = not objetivo.is_active
    try:
        cambiar_estado_usuario(
            actor=request.user,
            objetivo=objetivo,
            activo=nuevo_estado,
        )
    except ValidationError as exc:
        messages.error(request, _extraer_mensaje_validacion(exc))
    else:
        accion = "reactivado" if nuevo_estado else "desactivado"
        messages.success(request, f"Usuario {objetivo.username} {accion}.")
    return redirect("estudio:usuarios_lista")


@requiere_permiso(PermisoEstudio.ADMINISTRAR_ROLES.value)
def roles_lista(request):
    estudio = request.user.estudio
    roles = list(
        estudio.roles.annotate(total_usuarios=Count("usuarios")).order_by(
            "-es_administrador",
            "-es_predefinido",
            "nombre",
        ),
    )
    for rol in roles:
        rol.permisos_etiquetas = _etiquetas_de(rol.permisos)
    return render(
        request,
        "users/estudio/roles_lista.html",
        {
            "estudio": estudio,
            "roles": roles,
            "tab_activa": "roles",
        },
    )


@requiere_permiso(PermisoEstudio.ADMINISTRAR_ROLES.value)
def rol_crear(request):
    estudio = request.user.estudio
    form = RolEstudioForm(request.POST or None, estudio=estudio)
    if request.method == "POST" and form.is_valid():
        rol = form.save(commit=False)
        rol.estudio = estudio
        try:
            rol.full_clean()
            rol.save()
        except ValidationError as exc:
            form.add_error(None, _extraer_mensaje_validacion(exc))
        else:
            messages.success(request, f"Rol {rol.nombre} creado.")
            return redirect("estudio:roles_lista")

    return render(
        request,
        "users/estudio/rol_form.html",
        {
            "estudio": estudio,
            "form": form,
            "titulo": "Nuevo rol",
            "cancelar": reverse("estudio:roles_lista"),
            "modulos_permisos": PERMISOS_POR_MODULO,
            "tab_activa": "roles",
        },
    )


@requiere_permiso(PermisoEstudio.ADMINISTRAR_ROLES.value)
def rol_editar(request, pk: int):
    estudio = request.user.estudio
    rol = get_object_or_404(RolEstudio.objects.filter(estudio=estudio), pk=pk)
    form = RolEstudioForm(request.POST or None, instance=rol, estudio=estudio)
    if request.method == "POST" and form.is_valid():
        rol_editado = form.save(commit=False)
        try:
            rol_editado.full_clean()
            rol_editado.save()
        except ValidationError as exc:
            form.add_error(None, _extraer_mensaje_validacion(exc))
        else:
            messages.success(request, f"Rol {rol_editado.nombre} actualizado.")
            return redirect("estudio:roles_lista")

    return render(
        request,
        "users/estudio/rol_form.html",
        {
            "estudio": estudio,
            "form": form,
            "rol": rol,
            "titulo": f"Editar rol: {rol.nombre}",
            "cancelar": reverse("estudio:roles_lista"),
            "modulos_permisos": PERMISOS_POR_MODULO,
            "tab_activa": "roles",
        },
    )


@requiere_permiso(PermisoEstudio.ADMINISTRAR_ROLES.value)
@require_POST
def rol_eliminar(request, pk: int):
    estudio = request.user.estudio
    rol = get_object_or_404(RolEstudio.objects.filter(estudio=estudio), pk=pk)
    try:
        nombre = rol.nombre
        eliminar_rol_estudio(rol)
    except ValidationError as exc:
        messages.error(request, _extraer_mensaje_validacion(exc))
    else:
        messages.success(request, f"Rol {nombre} eliminado.")
    return redirect("estudio:roles_lista")


@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.ADMINISTRAR_ROLES.value)
def roles_contacto_lista(request):
    estudio = request.user.estudio
    nombres_base = set(TipoContacto.labels)
    roles = list(
        RolContacto.objects.annotate(
            total_vinculos=Count("vinculos"),
        ).order_by("nombre"),
    )
    for rol in roles:
        rol.es_base = rol.nombre in nombres_base
    return render(
        request,
        "users/estudio/roles_contacto_lista.html",
        {
            "estudio": estudio,
            "roles": roles,
            "tab_activa": "roles_contacto",
        },
    )


@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.ADMINISTRAR_ROLES.value)
def rol_contacto_crear(request):
    estudio = request.user.estudio
    form = RolContactoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        rol = form.save()
        messages.success(request, f"Rol de contacto {rol.nombre} creado.")
        return redirect("estudio:roles_contacto_lista")
    return render(
        request,
        "users/estudio/rol_contacto_form.html",
        {
            "estudio": estudio,
            "form": form,
            "titulo": "Nuevo rol de contacto",
            "cancelar": reverse("estudio:roles_contacto_lista"),
            "tab_activa": "roles_contacto",
        },
    )


@requiere_administrador_estudio
def funciones_lista(request):
    estudio = request.user.estudio
    estados = estados_funciones_estudio(estudio, usar_cache=False)
    grupos = []
    for valor, etiqueta in CategoriaFuncion.choices:
        items = [e for e in estados if e.definicion.categoria == valor]
        if items:
            grupos.append({"categoria": etiqueta, "items": items})
    return render(
        request,
        "users/estudio/funciones_lista.html",
        {
            "estudio": estudio,
            "grupos": grupos,
            "tab_activa": "funciones",
        },
    )


@requiere_administrador_estudio
@require_POST
def funcion_cambiar_estado(request, codigo: str):
    estudio = request.user.estudio
    try:
        actual = evaluar_funcion(codigo, estudio=estudio, usar_cache=False)
    except KeyError:
        messages.error(request, f"La función «{codigo}» no existe en el catálogo.")
        return redirect("estudio:funciones_lista")

    nuevo_estado = not actual.activa_estudio
    try:
        establecer_funcion_estudio(
            estudio,
            codigo,
            activa=nuevo_estado,
            actor=request.user,
        )
    except ValidationError as exc:
        messages.error(request, _extraer_mensaje_validacion(exc))
    else:
        accion = "activado" if nuevo_estado else "desactivado"
        messages.success(
            request,
            f"Módulo «{actual.definicion.nombre}» {accion} para tu estudio.",
        )
    return redirect("estudio:funciones_lista")
