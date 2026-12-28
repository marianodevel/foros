from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import F
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.users.permisos_catalogo import PermisoEstudio

from .constants import ColorTablero
from .constants import EstadoCausa
from .forms import CausaContactoForm
from .forms import CausaForm
from .forms import CuentaExternaForm
from .funciones import funciones_activas
from .funciones import requiere_funcion
from .funciones_catalogo import Funcion
from .models import Causa
from .models import CausaContacto
from .models import CuentaExterna
from .permisos import causas_visibles
from .permisos import exigir_permiso
from .permisos import puede_autorizar_clientes
from .permisos import requiere_permiso
from .sistemas import items_menu_sistemas
from .sistemas import obtener_detalle_y_movimientos

POR_PAGINA = 20
MENSAJE_SIN_SISTEMAS_EXTERNOS = (
    "No hay sistemas externos activos para este estudio."
)

ORDEN_DEFECTO = "movimiento_desc"
# clave: (etiqueta para el selector, campos de ``order_by``)
ORDENES = {
    "movimiento_desc": (
        "Último movimiento (más reciente)",
        (F("fecha_ult_mov").desc(nulls_last=True), "-pk"),
    ),
    "movimiento_asc": (
        "Último movimiento (más antiguo)",
        (F("fecha_ult_mov").asc(nulls_last=True), "pk"),
    ),
    "numero_asc": ("Número (A-Z)", ("numero", "pk")),
    "numero_desc": ("Número (Z-A)", ("-numero", "-pk")),
    "caratula_asc": ("Carátula (A-Z)", ("caratula", "pk")),
    "caratula_desc": ("Carátula (Z-A)", ("-caratula", "-pk")),
    "estado_asc": ("Estado (A-Z)", ("estado", "pk")),
    "actualizado_desc": ("Actualización (más reciente)", ("-actualizado", "-pk")),
}


def _ordenar_causas(causas, orden: str):
    """Aplica un orden de la lista blanca, con desempate estable."""
    _, campos = ORDENES.get(orden, ORDENES[ORDEN_DEFECTO])
    return causas.order_by(*campos)


@requiere_funcion(Funcion.CAUSAS.value)
@requiere_permiso(PermisoEstudio.CAUSAS_VER.value)
def causa_lista(request):
    visibles = causas_visibles(request.user)
    causas = visibles.select_related(
        "sistema",
        "juzgado",
        "organismo",
    )
    busqueda = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "").strip()
    juzgado_id = request.GET.get("juzgado", "").strip()
    solo_mias = request.GET.get("mias") == "1"
    orden = request.GET.get("orden", ORDEN_DEFECTO)
    if orden not in ORDENES:
        orden = ORDEN_DEFECTO

    if busqueda:
        causas = causas.filter(
            Q(numero__icontains=busqueda) | Q(caratula__icontains=busqueda),
        )
    if estado:
        causas = causas.filter(estado__iexact=estado)
    if juzgado_id.isdigit():
        causas = causas.filter(juzgado_id=int(juzgado_id))
    if solo_mias and not request.user.es_cliente:
        causas = causas.filter(usuarios__usuario=request.user).distinct()

    causas = _ordenar_causas(causas, orden)
    pagina = Paginator(causas, POR_PAGINA).get_page(request.GET.get("page"))
    contexto = {
        "pagina": pagina,
        "q": busqueda,
        "estado": estado,
        "juzgado": juzgado_id,
        "mias": solo_mias,
        "orden": orden,
        "ordenes": {clave: etiqueta for clave, (etiqueta, _) in ORDENES.items()},
        "estados": (
            visibles.exclude(estado="")
            .order_by("estado")
            .values_list("estado", flat=True)
            .distinct()
        ),
        # El filtro refleja los nombres tal como llegan de SIPED. Por eso puede
        # mostrar dos "civil uno" (ver ``espejo._juzgado``): es una
        # inconsistencia de nomenclatura del origen y se conserva a propósito.
        "juzgados": Contacto.objects.filter(
            estudio=request.user.estudio,
            tipo=TipoContacto.JUZGADO,
            causas_juzgado__in=visibles,
        )
        .distinct()
        .order_by("nombre"),
        "es_cliente": bool(request.user.es_cliente),
        "es_htmx": bool(request.headers.get("HX-Request")),
    }
    if request.headers.get("HX-Request"):
        return render(request, "core/causa_lista.html#tabla", contexto)
    return render(request, "core/causa_lista.html", contexto)


def _contexto_contactos(
    causa: Causa,
    form: CausaContactoForm | None = None,
    usuario=None,
):
    return {
        "causa": causa,
        "vinculos": causa.contactos.select_related(
            "contacto",
            "contacto__usuario_portal",
            "rol",
            "autorizado_por",
        ),
        "form_contacto": form or CausaContactoForm(usuario=usuario),
        "puede_autorizar_clientes": (
            puede_autorizar_clientes(usuario) if usuario is not None else False
        ),
    }


@requiere_funcion(Funcion.CAUSAS.value)
@requiere_permiso(PermisoEstudio.CAUSAS_VER.value)
def causa_detalle(request, pk: int):
    causa = get_object_or_404(
        causas_visibles(request.user).select_related(
            "sistema",
            "juzgado",
            "secretaria",
            "organismo",
        ),
        pk=pk,
    )
    activas = funciones_activas(request.user.estudio)
    detalle_externo, movimientos = obtener_detalle_y_movimientos(causa)
    if causa.sistema_id and detalle_externo is None:
        mostrar_tab_movimientos = False
    else:
        mostrar_tab_movimientos = bool(detalle_externo) or bool(
            items_menu_sistemas(estudio=request.user.estudio),
        )
    mostrar_tab_eventos = Funcion.AGENDA.value in activas
    mostrar_tab_pendientes = (not request.user.es_cliente) and (
        Funcion.TABLERO.value in activas
    )
    mostrar_tab_contactos = (not request.user.es_cliente) and (
        Funcion.CONTACTOS.value in activas
    )
    eventos = list(causa.eventos.order_by("inicio")) if mostrar_tab_eventos else []

    if detalle_externo and mostrar_tab_movimientos:
        tab_inicial = "movimientos"
    elif mostrar_tab_eventos:
        tab_inicial = "eventos"
    elif mostrar_tab_pendientes:
        tab_inicial = "pendientes"
    elif mostrar_tab_contactos:
        tab_inicial = "contactos"
    elif mostrar_tab_movimientos:
        tab_inicial = "movimientos"
    else:
        tab_inicial = ""

    if request.user.es_cliente:
        contexto = {
            "causa": causa,
            "vinculos": [],
            "form_contacto": None,
            "usuarios": [],
            "eventos": eventos,
            "pendientes": [],
            "pendientes_activos_count": 0,
            "detalle_externo": detalle_externo,
            "movimientos": movimientos,
            "mostrar_tab_movimientos": mostrar_tab_movimientos,
            "mostrar_tab_eventos": mostrar_tab_eventos,
            "mostrar_tab_pendientes": False,
            "mostrar_tab_contactos": False,
            "tab_inicial": tab_inicial,
            "es_cliente": True,
            "puede_autorizar_clientes": False,
        }
        return render(request, "core/causa_detalle.html", contexto)

    if mostrar_tab_contactos:
        contexto = _contexto_contactos(causa, usuario=request.user)
    else:
        contexto = {
            "causa": causa,
            "vinculos": [],
            "form_contacto": None,
            "puede_autorizar_clientes": False,
        }
    pendientes = (
        list(
            causa.celdas_tablero.order_by(
                "orden",
                F("fecha").asc(nulls_last=True),
                "creado",
            ),
        )
        if mostrar_tab_pendientes
        else []
    )
    contexto["usuarios"] = list(causa.usuarios.select_related("usuario"))
    contexto["eventos"] = eventos
    contexto["pendientes"] = pendientes
    contexto["pendientes_activos_count"] = sum(
        1 for p in pendientes if p.color == ColorTablero.ROJO
    )
    contexto["detalle_externo"] = detalle_externo
    contexto["movimientos"] = movimientos
    contexto["mostrar_tab_movimientos"] = mostrar_tab_movimientos
    contexto["mostrar_tab_eventos"] = mostrar_tab_eventos
    contexto["mostrar_tab_pendientes"] = mostrar_tab_pendientes
    contexto["mostrar_tab_contactos"] = mostrar_tab_contactos
    contexto["tab_inicial"] = tab_inicial
    contexto["es_cliente"] = False
    return render(request, "core/causa_detalle.html", contexto)


@requiere_funcion(Funcion.CAUSAS.value)
@login_required
def causa_formulario(request, pk: int | None = None):
    permiso_req = (
        PermisoEstudio.CAUSAS_EDITAR.value
        if pk
        else PermisoEstudio.CAUSAS_CREAR.value
    )
    exigir_permiso(request.user, permiso_req)
    causa = (
        get_object_or_404(causas_visibles(request.user), pk=pk)
        if pk
        else None
    )
    form = CausaForm(request.POST or None, instance=causa, usuario=request.user)

    if request.method == "POST" and form.is_valid():
        causa = form.save(commit=False)
        causa.actualizado_por = request.user
        if causa.pk is None:
            causa.creado_por = request.user
            causa.estudio = request.user.estudio
        causa.save()
        messages.success(request, "Causa guardada.")
        return redirect("core:causa_detalle", pk=causa.pk)

    contexto = {
        "form": form,
        "causa": causa,
        "titulo": "Editar causa" if causa else "Nueva causa",
        "cancelar": reverse("core:causa_detalle", args=[causa.pk])
        if causa
        else reverse("core:causa_lista"),
        "estados": EstadoCausa.values,
    }
    return render(request, "core/causa_formulario.html", contexto)


@requiere_funcion(Funcion.CAUSAS.value)
@requiere_permiso(PermisoEstudio.CAUSAS_ELIMINAR.value)
def causa_eliminar(request, pk: int):
    causa = get_object_or_404(causas_visibles(request.user), pk=pk)
    if request.method == "POST":
        causa.delete()
        messages.success(request, "Causa eliminada.")
        return redirect("core:causa_lista")
    return render(
        request,
        "core/causa_confirmar_eliminar.html",
        {
            "objeto": causa,
            "cancelar": reverse("core:causa_detalle", args=[causa.pk]),
            "total_eventos": causa.eventos.count(),
            "total_celdas": causa.celdas_tablero.count(),
            "total_contactos": causa.contactos.count(),
        },
    )


@requiere_funcion(Funcion.CAUSAS.value)
@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.CAUSAS_EDITAR.value)
@require_POST
def causa_contacto_agregar(request, pk: int):
    causa = get_object_or_404(causas_visibles(request.user), pk=pk)
    form = CausaContactoForm(request.POST, usuario=request.user)
    if form.is_valid():
        vinculo = form.save(commit=False)
        vinculo.causa = causa
        vinculo.save()
        messages.success(request, "Contacto vinculado.")
    else:
        messages.error(request, "No se pudo vincular el contacto.")

    if request.headers.get("HX-Request"):
        contexto = _contexto_contactos(causa, form, usuario=request.user)
        return render(request, "core/causa_detalle.html#contactos", contexto)
    return redirect("core:causa_detalle", pk=causa.pk)


@requiere_funcion(Funcion.CAUSAS.value)
@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.CAUSAS_EDITAR.value)
@require_POST
def causa_contacto_quitar(request, pk: int, vinculo_pk: int):
    causa = get_object_or_404(causas_visibles(request.user), pk=pk)
    CausaContacto.objects.filter(pk=vinculo_pk, causa=causa).delete()
    messages.success(request, "Vínculo eliminado.")

    if request.headers.get("HX-Request"):
        return render(
            request,
            "core/causa_detalle.html#contactos",
            _contexto_contactos(causa, usuario=request.user),
        )
    return redirect("core:causa_detalle", pk=causa.pk)


@requiere_funcion(Funcion.PORTAL_CLIENTES.value)
@requiere_permiso(PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value)
@require_POST
def causa_contacto_autorizar(request, pk: int, vinculo_pk: int):
    causa = get_object_or_404(causas_visibles(request.user), pk=pk)
    vinculo = get_object_or_404(
        CausaContacto.objects.select_related("contacto"),
        pk=vinculo_pk,
        causa=causa,
    )
    if vinculo.contacto.tipo != TipoContacto.CLIENTE:
        messages.error(
            request,
            "Solo se puede autorizar acceso al portal a contactos de tipo cliente.",
        )
    else:
        nuevo_estado = not vinculo.autorizado_portal
        vinculo.autorizado_portal = nuevo_estado
        vinculo.autorizado_por = request.user if nuevo_estado else None
        vinculo.autorizado_en = timezone.now() if nuevo_estado else None
        vinculo.save(
            update_fields=["autorizado_portal", "autorizado_por", "autorizado_en"],
        )
        if nuevo_estado:
            messages.success(
                request,
                f"Se autorizó el acceso de {vinculo.contacto.nombre} a esta causa.",
            )
        else:
            messages.success(
                request,
                f"Se revocó el acceso de {vinculo.contacto.nombre} a esta causa.",
            )

    if request.headers.get("HX-Request"):
        return render(
            request,
            "core/causa_detalle.html#contactos",
            _contexto_contactos(causa, usuario=request.user),
        )
    return redirect("core:causa_detalle", pk=causa.pk)


@login_required
def cuentas(request):
    if not items_menu_sistemas(estudio=request.user.estudio):
        raise PermissionDenied(MENSAJE_SIN_SISTEMAS_EXTERNOS)
    form = CuentaExternaForm(request.POST or None, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        cuenta = form.save(commit=False)
        cuenta.usuario = request.user
        cuenta.save()
        messages.success(request, "Cuenta externa agregada.")
        return redirect("core:cuentas")

    habilitados = {
        item.codigo for item in items_menu_sistemas(estudio=request.user.estudio)
    }
    cuentas_usuario = list(request.user.cuentas_externas.select_related("sistema"))
    for item in cuentas_usuario:
        item.sistema_habilitado = item.sistema.codigo in habilitados

    return render(
        request,
        "core/cuentas.html",
        {
            "form": form,
            "cuentas": cuentas_usuario,
        },
    )


@login_required
@require_POST
def cuenta_eliminar(request, pk: int):
    if not items_menu_sistemas(estudio=request.user.estudio):
        raise PermissionDenied(MENSAJE_SIN_SISTEMAS_EXTERNOS)
    CuentaExterna.objects.filter(pk=pk, usuario=request.user).delete()
    messages.success(request, "Cuenta externa eliminada.")
    return redirect("core:cuentas")
