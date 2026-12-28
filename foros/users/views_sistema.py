"""Panel de administración global para superusuarios (/sistema/)."""

from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count
from django.db.models import ProtectedError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.core.funciones import establecer_funcion_global
from foros.core.funciones import establecer_plan_estudio
from foros.core.funciones import estados_funciones_estudio
from foros.core.funciones import estados_funciones_globales
from foros.core.funciones import evaluar_funcion
from foros.core.funciones import funciones_deshabilitadas_entorno
from foros.core.funciones import sincronizar_desde_sistema_externo
from foros.core.funciones_catalogo import FUNCIONES_POR_SISTEMA_EXTERNO
from foros.core.funciones_catalogo import CategoriaFuncion
from foros.core.funciones_catalogo import dependientes_de
from foros.core.models import Causa
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno
from foros.core.permisos import requiere_superusuario

from .forms_sistema import EstudioCrearForm
from .forms_sistema import EstudioEditarForm
from .forms_sistema import RolContactoForm
from .forms_sistema import SistemaExternoForm
from .forms_sistema import UsuarioGlobalCrearForm
from .forms_sistema import UsuarioGlobalEditarForm
from .models import Estudio
from .models import RolEstudio
from .models import TipoUsuario
from .models import User
from .services import actualizar_usuario_global
from .services import cambiar_estado_estudio
from .services import cambiar_estado_usuario_global
from .services import crear_estudio_con_admin
from .services import crear_usuario_global
from .services import purgar_clientes_expirados

POR_PAGINA = 25


def _mensaje_error(exc: ValidationError) -> str:
    if hasattr(exc, "message_dict"):
        return " ".join(
            mensaje for lista in exc.message_dict.values() for mensaje in lista
        )
    return " ".join(exc.messages)


def _datos_selects_por_estudio(usuario_actual: User | None = None) -> dict:
    roles_por_estudio: dict[str, list[dict]] = {}
    for rol in RolEstudio.objects.order_by("-es_administrador", "nombre"):
        roles_por_estudio.setdefault(str(rol.estudio_id), []).append(
            {"id": rol.pk, "label": rol.nombre},
        )

    contactos_qs = Contacto.objects.filter(tipo=TipoContacto.CLIENTE, activo=True)
    if usuario_actual is not None and usuario_actual.pk:
        contactos_qs = contactos_qs.filter(
            Q(usuario_portal__isnull=True) | Q(usuario_portal=usuario_actual),
        )
    else:
        contactos_qs = contactos_qs.filter(usuario_portal__isnull=True)

    contactos_por_estudio: dict[str, list[dict]] = {}
    for contacto in contactos_qs.order_by("nombre"):
        contactos_por_estudio.setdefault(str(contacto.estudio_id), []).append(
            {"id": contacto.pk, "label": contacto.nombre},
        )
    return {
        "roles_por_estudio": roles_por_estudio,
        "contactos_por_estudio": contactos_por_estudio,
    }


def _contar_clientes_expirados() -> int:
    return User.objects.filter(
        tipo=TipoUsuario.CLIENTE,
        expira_en__isnull=False,
        expira_en__lte=timezone.now(),
    ).count()


@requiere_superusuario
def resumen(request):
    ahora = timezone.now()
    estudios = list(
        Estudio.objects.annotate(
            total_usuarios=Count("usuarios", distinct=True),
            usuarios_activos=Count(
                "usuarios",
                filter=Q(usuarios__is_active=True),
                distinct=True,
            ),
            total_causas=Count("causas", distinct=True),
        ).order_by("-activo", "nombre")[:10],
    )
    contexto = {
        "tab_activa": "resumen",
        "estudios_total": Estudio.objects.count(),
        "estudios_activos": Estudio.objects.filter(activo=True).count(),
        "usuarios_activos": User.objects.filter(is_active=True).count(),
        "miembros_activos": User.objects.filter(
            is_active=True,
            tipo=TipoUsuario.MIEMBRO,
        ).count(),
        "clientes_vigentes": User.objects.filter(
            tipo=TipoUsuario.CLIENTE,
        )
        .filter(Q(expira_en__isnull=True) | Q(expira_en__gt=ahora))
        .count(),
        "clientes_expirados": _contar_clientes_expirados(),
        "superusuarios_activos": User.objects.filter(
            is_active=True,
            is_superuser=True,
        ).count(),
        "total_causas": Causa.objects.count(),
        "total_contactos": Contacto.objects.count(),
        "total_sistemas": SistemaExterno.objects.count(),
        "total_roles_contacto": RolContacto.objects.count(),
        "estudios": estudios,
    }
    return render(request, "users/sistema/resumen.html", contexto)


@requiere_superusuario
def estudios_lista(request):
    estudios = Estudio.objects.annotate(
        total_usuarios=Count("usuarios", distinct=True),
        usuarios_activos=Count(
            "usuarios",
            filter=Q(usuarios__is_active=True),
            distinct=True,
        ),
        total_roles=Count("roles", distinct=True),
        total_causas=Count("causas", distinct=True),
    ).order_by("-activo", "nombre")
    return render(
        request,
        "users/sistema/estudios_lista.html",
        {"tab_activa": "estudios", "estudios": estudios},
    )


@requiere_superusuario
def estudio_crear(request):
    form = EstudioCrearForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            estudio, admin = crear_estudio_con_admin(
                nombre=datos["nombre"],
                slug=datos["slug"],
                activo=datos.get("activo", True),
                admin_username=datos.get("admin_username", ""),
                admin_name=datos.get("admin_name", ""),
                admin_email=datos.get("admin_email", ""),
                admin_password=datos.get("admin_password", ""),
                request=request,
            )
        except ValidationError as exc:
            form.add_error(None, _mensaje_error(exc))
        else:
            if admin is not None:
                messages.success(
                    request,
                    f"Estudio {estudio.nombre} creado con administrador "
                    f"{admin.username}.",
                )
            else:
                messages.success(request, f"Estudio {estudio.nombre} creado.")
            return redirect("sistema:estudio_detalle", pk=estudio.pk)

    return render(
        request,
        "users/sistema/estudio_form.html",
        {
            "tab_activa": "estudios",
            "form": form,
            "es_nuevo": True,
            "titulo": "Nuevo estudio",
            "cancelar": reverse("sistema:estudios_lista"),
        },
    )


@requiere_superusuario
def estudio_detalle(request, pk: int):
    estudio = get_object_or_404(Estudio, pk=pk)
    usuarios = estudio.usuarios.select_related("rol", "contacto").order_by(
        "-is_active",
        "tipo",
        "username",
    )
    roles = estudio.roles.annotate(total_usuarios=Count("usuarios")).order_by(
        "-es_administrador",
        "-es_predefinido",
        "nombre",
    )
    return render(
        request,
        "users/sistema/estudio_detalle.html",
        {
            "tab_activa": "estudios",
            "estudio": estudio,
            "usuarios": usuarios,
            "roles": roles,
            "total_causas": estudio.causas.count(),
            "total_contactos": estudio.contactos.count(),
            "total_citas": estudio.citas.count(),
            "funciones_estudio": estados_funciones_estudio(
                estudio,
                usar_cache=False,
            ),
        },
    )


@requiere_superusuario
def estudio_editar(request, pk: int):
    estudio = get_object_or_404(Estudio, pk=pk)
    form = EstudioEditarForm(request.POST or None, instance=estudio)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Estudio {estudio.nombre} actualizado.")
        return redirect("sistema:estudio_detalle", pk=estudio.pk)

    return render(
        request,
        "users/sistema/estudio_form.html",
        {
            "tab_activa": "estudios",
            "form": form,
            "estudio": estudio,
            "es_nuevo": False,
            "titulo": f"Editar estudio: {estudio.nombre}",
            "cancelar": reverse("sistema:estudio_detalle", args=[estudio.pk]),
        },
    )


@requiere_superusuario
@require_POST
def estudio_cambiar_estado(request, pk: int):
    estudio = get_object_or_404(Estudio, pk=pk)
    nuevo_estado = not estudio.activo
    try:
        cambiar_estado_estudio(estudio=estudio, activo=nuevo_estado)
    except ValidationError as exc:
        messages.error(request, _mensaje_error(exc))
    else:
        accion = "activado" if nuevo_estado else "desactivado"
        messages.success(request, f"Estudio {estudio.nombre} {accion}.")
    return redirect("sistema:estudio_detalle", pk=estudio.pk)


@requiere_superusuario
def usuarios_lista(request):
    estudio_id = request.GET.get("estudio", "").strip()
    tipo = request.GET.get("tipo", "").strip()
    estado = request.GET.get("estado", "").strip()
    busqueda = request.GET.get("q", "").strip()

    usuarios = User.objects.select_related("estudio", "rol", "contacto").order_by(
        "-is_active",
        "estudio__nombre",
        "username",
    )
    if estudio_id.isdigit():
        usuarios = usuarios.filter(estudio_id=int(estudio_id))
    if tipo in TipoUsuario.values:
        usuarios = usuarios.filter(tipo=tipo)
    if estado == "activos":
        usuarios = usuarios.filter(is_active=True)
    elif estado == "inactivos":
        usuarios = usuarios.filter(is_active=False)
    if busqueda:
        usuarios = usuarios.filter(
            Q(username__icontains=busqueda)
            | Q(name__icontains=busqueda)
            | Q(email__icontains=busqueda),
        )

    pagina = Paginator(usuarios, POR_PAGINA).get_page(request.GET.get("page"))
    return render(
        request,
        "users/sistema/usuarios_lista.html",
        {
            "tab_activa": "usuarios",
            "pagina": pagina,
            "estudios": Estudio.objects.order_by("nombre"),
            "estudio_filtro": estudio_id,
            "tipo_filtro": tipo,
            "estado_filtro": estado,
            "q": busqueda,
            "tipos": TipoUsuario.choices,
            "clientes_expirados": _contar_clientes_expirados(),
        },
    )


@requiere_superusuario
def usuario_crear(request):
    initial = {}
    estudio_param = request.GET.get("estudio", "").strip()
    if estudio_param.isdigit():
        initial["estudio"] = int(estudio_param)
    form = UsuarioGlobalCrearForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            usuario = crear_usuario_global(
                estudio=datos["estudio"],
                username=datos["username"],
                name=datos.get("name", ""),
                email=datos.get("email", ""),
                tipo=datos["tipo"],
                rol=datos.get("rol"),
                contacto=datos.get("contacto"),
                is_superuser=bool(datos.get("is_superuser")),
                is_staff=bool(datos.get("is_staff")),
                password=datos.get("password") or "",
                duracion_horas=datos.get("duracion_horas"),
                request=request,
            )
        except ValidationError as exc:
            form.add_error(None, _mensaje_error(exc))
        else:
            messages.success(
                request,
                f"Usuario {usuario.username} creado en {usuario.estudio.nombre}.",
            )
            return redirect("sistema:usuarios_lista")

    contexto = {
        "tab_activa": "usuarios",
        "form": form,
        "es_nuevo": True,
        "titulo": "Nuevo usuario",
        "cancelar": reverse("sistema:usuarios_lista"),
        **_datos_selects_por_estudio(),
    }
    return render(request, "users/sistema/usuario_form.html", contexto)


@requiere_superusuario
def usuario_editar(request, pk: int):
    objetivo = get_object_or_404(
        User.objects.select_related("estudio", "rol", "contacto"),
        pk=pk,
    )
    form = UsuarioGlobalEditarForm(request.POST or None, instance=objetivo)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            actualizar_usuario_global(
                actor=request.user,
                objetivo=objetivo,
                estudio=datos["estudio"],
                name=datos.get("name", ""),
                email=datos.get("email", ""),
                tipo=datos["tipo"],
                rol=datos.get("rol"),
                contacto=datos.get("contacto"),
                expira_en=datos.get("expira_en"),
                is_superuser=bool(datos.get("is_superuser")),
                is_staff=bool(datos.get("is_staff")),
                is_active=bool(datos.get("is_active")),
            )
        except ValidationError as exc:
            form.add_error(None, _mensaje_error(exc))
        else:
            messages.success(request, f"Usuario {objetivo.username} actualizado.")
            return redirect("sistema:usuarios_lista")

    contexto = {
        "tab_activa": "usuarios",
        "form": form,
        "objetivo": objetivo,
        "es_nuevo": False,
        "titulo": f"Editar usuario: {objetivo.username}",
        "cancelar": reverse("sistema:usuarios_lista"),
        **_datos_selects_por_estudio(objetivo),
    }
    return render(request, "users/sistema/usuario_form.html", contexto)


@requiere_superusuario
@require_POST
def usuario_cambiar_estado(request, pk: int):
    objetivo = get_object_or_404(
        User.objects.select_related("estudio", "rol"),
        pk=pk,
    )
    nuevo_estado = not objetivo.is_active
    try:
        cambiar_estado_usuario_global(
            actor=request.user,
            objetivo=objetivo,
            activo=nuevo_estado,
        )
    except ValidationError as exc:
        messages.error(request, _mensaje_error(exc))
    else:
        accion = "reactivado" if nuevo_estado else "desactivado"
        messages.success(request, f"Usuario {objetivo.username} {accion}.")
    return redirect("sistema:usuarios_lista")


@requiere_superusuario
@require_POST
def purgar_clientes(request):
    eliminados = purgar_clientes_expirados()
    if eliminados:
        messages.success(
            request,
            f"Se eliminaron {eliminados} cuenta(s) cliente expirada(s).",
        )
    else:
        messages.info(request, "No había cuentas cliente expiradas para eliminar.")
    destino = request.POST.get("next") or reverse("sistema:usuarios_lista")
    if destino not in {reverse("sistema:resumen"), reverse("sistema:usuarios_lista")}:
        destino = reverse("sistema:usuarios_lista")
    return redirect(destino)


@requiere_superusuario
def sistemas_lista(request):
    sistemas = list(
        SistemaExterno.objects.annotate(
            total_causas=Count("causas", distinct=True),
            total_cuentas=Count("cuentas", distinct=True),
        ).order_by("nombre"),
    )
    deshabilitadas_env = funciones_deshabilitadas_entorno()
    for sis in sistemas:
        codigo_funcion = FUNCIONES_POR_SISTEMA_EXTERNO.get(sis.codigo)
        sis.deshabilitado_entorno = bool(
            codigo_funcion and codigo_funcion in deshabilitadas_env,
        )
    return render(
        request,
        "users/sistema/sistemas_lista.html",
        {"tab_activa": "sistemas", "sistemas": sistemas},
    )


@requiere_superusuario
def sistema_crear(request):
    form = SistemaExternoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        sistema = form.save()
        messages.success(request, f"Sistema externo {sistema.nombre} creado.")
        return redirect("sistema:sistemas_lista")
    return render(
        request,
        "users/sistema/sistema_form.html",
        {
            "tab_activa": "sistemas",
            "form": form,
            "titulo": "Nuevo sistema externo",
            "cancelar": reverse("sistema:sistemas_lista"),
        },
    )


@requiere_superusuario
def sistema_editar(request, pk: int):
    sistema = get_object_or_404(SistemaExterno, pk=pk)
    form = SistemaExternoForm(request.POST or None, instance=sistema)
    if request.method == "POST" and form.is_valid():
        actualizado = form.save(commit=False)
        anterior_activo = sistema.activo
        try:
            actualizado.save()
            sincronizar_desde_sistema_externo(actualizado, actor=request.user)
        except ValidationError as exc:
            actualizado.activo = anterior_activo
            actualizado.save(update_fields=["activo"])
            messages.error(request, _mensaje_error(exc))
            return redirect("sistema:sistemas_lista")
        messages.success(request, f"Sistema externo {actualizado.nombre} actualizado.")
        return redirect("sistema:sistemas_lista")
    return render(
        request,
        "users/sistema/sistema_form.html",
        {
            "tab_activa": "sistemas",
            "form": form,
            "sistema": sistema,
            "titulo": f"Editar sistema: {sistema.nombre}",
            "cancelar": reverse("sistema:sistemas_lista"),
        },
    )


@requiere_superusuario
@require_POST
def sistema_cambiar_estado(request, pk: int):
    sistema = get_object_or_404(SistemaExterno, pk=pk)
    nuevo_estado = not sistema.activo
    sistema.activo = nuevo_estado
    try:
        sincronizar_desde_sistema_externo(sistema, actor=request.user)
    except ValidationError as exc:
        messages.error(request, _mensaje_error(exc))
        return redirect("sistema:sistemas_lista")
    sistema.save(update_fields=["activo"])
    accion = "activado" if sistema.activo else "desactivado"
    messages.success(request, f"Sistema {sistema.nombre} {accion}.")
    return redirect("sistema:sistemas_lista")


@requiere_superusuario
def roles_contacto_lista(request):
    roles = RolContacto.objects.annotate(
        total_vinculos=Count("vinculos"),
    ).order_by("nombre")
    return render(
        request,
        "users/sistema/roles_contacto_lista.html",
        {"tab_activa": "roles_contacto", "roles": roles},
    )


@requiere_superusuario
def rol_contacto_crear(request):
    form = RolContactoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        rol = form.save()
        messages.success(request, f"Rol de contacto {rol.nombre} creado.")
        return redirect("sistema:roles_contacto_lista")
    return render(
        request,
        "users/sistema/rol_contacto_form.html",
        {
            "tab_activa": "roles_contacto",
            "form": form,
            "titulo": "Nuevo rol de contacto",
            "cancelar": reverse("sistema:roles_contacto_lista"),
        },
    )


@requiere_superusuario
def rol_contacto_editar(request, pk: int):
    rol = get_object_or_404(RolContacto, pk=pk)
    form = RolContactoForm(request.POST or None, instance=rol)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Rol de contacto {rol.nombre} actualizado.")
        return redirect("sistema:roles_contacto_lista")
    return render(
        request,
        "users/sistema/rol_contacto_form.html",
        {
            "tab_activa": "roles_contacto",
            "form": form,
            "rol": rol,
            "titulo": f"Editar rol de contacto: {rol.nombre}",
            "cancelar": reverse("sistema:roles_contacto_lista"),
        },
    )


@requiere_superusuario
@require_POST
def rol_contacto_eliminar(request, pk: int):
    rol = get_object_or_404(RolContacto, pk=pk)
    nombre = rol.nombre
    try:
        rol.delete()
    except ProtectedError:
        messages.error(
            request,
            f"No se puede eliminar {nombre} porque está siendo utilizado en causas.",
        )
    else:
        messages.success(request, f"Rol de contacto {nombre} eliminado.")
    return redirect("sistema:roles_contacto_lista")


def _agrupar_por_categoria(estados, *, incluir_dependientes: bool = False):
    grupos = []
    for valor, etiqueta in CategoriaFuncion.choices:
        items = []
        for estado in estados:
            if estado.definicion.categoria != valor:
                continue
            item = {"estado": estado}
            if incluir_dependientes:
                item["dependientes"] = dependientes_de(estado.definicion.codigo)
            items.append(item)
        if items:
            grupos.append({"categoria": etiqueta, "items": items})
    return grupos


@requiere_superusuario
def funciones_lista(request):
    estados = estados_funciones_globales(usar_cache=False)
    return render(
        request,
        "users/sistema/funciones_lista.html",
        {
            "tab_activa": "funciones",
            "grupos": _agrupar_por_categoria(estados, incluir_dependientes=True),
        },
    )


@requiere_superusuario
@require_POST
def funcion_cambiar_estado(request, codigo: str):
    try:
        actual = evaluar_funcion(codigo, usar_cache=False)
    except KeyError:
        messages.error(request, f"La función «{codigo}» no existe en el catálogo.")
        return redirect("sistema:funciones_lista")

    nuevo_estado = not actual.activa_global
    motivo = request.POST.get("motivo")
    try:
        establecer_funcion_global(
            codigo,
            activa=nuevo_estado,
            actor=request.user,
            motivo=motivo,
        )
    except ValidationError as exc:
        messages.error(request, _mensaje_error(exc))
    else:
        accion = "activado" if nuevo_estado else "desactivado"
        messages.success(
            request,
            f"Módulo «{actual.definicion.nombre}» {accion} globalmente.",
        )
    return redirect("sistema:funciones_lista")


@requiere_superusuario
@require_POST
def estudio_funcion_cambiar_plan(request, pk: int, codigo: str):
    estudio = get_object_or_404(Estudio, pk=pk)
    try:
        actual = evaluar_funcion(codigo, estudio=estudio, usar_cache=False)
    except KeyError:
        messages.error(request, f"La función «{codigo}» no existe en el catálogo.")
        return redirect("sistema:estudio_detalle", pk=estudio.pk)

    nuevo_estado = not actual.habilitada_sistema
    try:
        establecer_plan_estudio(
            estudio,
            codigo,
            habilitada=nuevo_estado,
            actor=request.user,
        )
    except ValidationError as exc:
        messages.error(request, _mensaje_error(exc))
    else:
        accion = "incluido en" if nuevo_estado else "excluido de"
        messages.success(
            request,
            (
                f"Módulo «{actual.definicion.nombre}» {accion} "
                f"el plan de {estudio.nombre}."
            ),
        )
    return redirect("sistema:estudio_detalle", pk=estudio.pk)
