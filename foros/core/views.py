from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import F
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto

from .constants import EstadoCausa
from .espejo import CODIGO_SIPED
from .forms import CausaContactoForm
from .forms import CausaForm
from .forms import CuentaExternaForm
from .models import Causa
from .models import CausaContacto
from .models import CuentaExterna
from .permisos import causas_visibles

POR_PAGINA = 20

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


@login_required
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
    if solo_mias:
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
            tipo=TipoContacto.JUZGADO,
            causas_juzgado__in=visibles,
        )
        .distinct()
        .order_by("nombre"),
    }
    if request.headers.get("HX-Request"):
        return render(request, "core/causa_lista.html#tabla", contexto)
    return render(request, "core/causa_lista.html", contexto)


def _contexto_contactos(causa: Causa, form: CausaContactoForm | None = None):
    return {
        "causa": causa,
        "vinculos": causa.contactos.select_related("contacto", "rol"),
        "form_contacto": form or CausaContactoForm(),
    }


def _expediente_y_movimientos_siped(causa: Causa):
    """Devuelve el expediente SIPED y sus movimientos si la causa está vinculada."""
    if (
        not causa.sistema
        or causa.sistema.codigo != CODIGO_SIPED
        or not causa.referencia_externa.isdigit()
    ):
        return None, []

    from foros.siped.models import Expediente  # noqa: PLC0415
    from foros.siped.models import Movimiento  # noqa: PLC0415

    expediente = Expediente.objects.filter(pk=int(causa.referencia_externa)).first()
    if expediente is None:
        return None, []

    movimientos = (
        Movimiento.objects.filter(expediente=expediente)
        .annotate(
            fecha_evento=Coalesce(
                "fecha_publicacion",
                "fecha_firma",
                "fecha_presentacion",
            ),
        )
        .prefetch_related("documentos")
        .order_by(
            F("fecha_evento").desc(nulls_last=True),
            F("fecha_firma").desc(nulls_last=True),
            F("fecha_presentacion").desc(nulls_last=True),
            "-id",
        )
    )
    return expediente, list(movimientos)


@login_required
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
    expediente_siped, movimientos = _expediente_y_movimientos_siped(causa)
    contexto = _contexto_contactos(causa)
    contexto["usuarios"] = list(causa.usuarios.select_related("usuario"))
    contexto["eventos"] = list(causa.eventos.order_by("inicio"))
    contexto["expediente_siped"] = expediente_siped
    contexto["movimientos"] = movimientos
    contexto["tab_inicial"] = "movimientos" if expediente_siped else "eventos"
    return render(request, "core/causa_detalle.html", contexto)


@login_required
def causa_formulario(request, pk: int | None = None):
    causa = (
        get_object_or_404(causas_visibles(request.user), pk=pk)
        if pk
        else None
    )
    form = CausaForm(request.POST or None, instance=causa)

    if request.method == "POST" and form.is_valid():
        causa = form.save(commit=False)
        causa.actualizado_por = request.user
        if causa.pk is None:
            causa.creado_por = request.user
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


@login_required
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
        },
    )


@login_required
@require_POST
def causa_contacto_agregar(request, pk: int):
    causa = get_object_or_404(causas_visibles(request.user), pk=pk)
    form = CausaContactoForm(request.POST)
    if form.is_valid():
        vinculo = form.save(commit=False)
        vinculo.causa = causa
        vinculo.save()
        messages.success(request, "Contacto vinculado.")
    else:
        messages.error(request, "No se pudo vincular el contacto.")

    if request.headers.get("HX-Request"):
        contexto = _contexto_contactos(causa, form)
        return render(request, "core/causa_detalle.html#contactos", contexto)
    return redirect("core:causa_detalle", pk=causa.pk)


@login_required
@require_POST
def causa_contacto_quitar(request, pk: int, vinculo_pk: int):
    causa = get_object_or_404(causas_visibles(request.user), pk=pk)
    CausaContacto.objects.filter(pk=vinculo_pk, causa=causa).delete()
    messages.success(request, "Vínculo eliminado.")

    if request.headers.get("HX-Request"):
        return render(
            request,
            "core/causa_detalle.html#contactos",
            _contexto_contactos(causa),
        )
    return redirect("core:causa_detalle", pk=causa.pk)


@login_required
def cuentas(request):
    form = CuentaExternaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cuenta = form.save(commit=False)
        cuenta.usuario = request.user
        cuenta.save()
        messages.success(request, "Cuenta externa agregada.")
        return redirect("core:cuentas")

    return render(
        request,
        "core/cuentas.html",
        {
            "form": form,
            "cuentas": request.user.cuentas_externas.select_related("sistema"),
        },
    )


@login_required
@require_POST
def cuenta_eliminar(request, pk: int):
    CuentaExterna.objects.filter(pk=pk, usuario=request.user).delete()
    messages.success(request, "Cuenta externa eliminada.")
    return redirect("core:cuentas")
