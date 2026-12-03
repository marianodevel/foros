from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto

from .constants import EstadoCausa
from .forms import CausaContactoForm
from .forms import CausaForm
from .forms import CuentaExternaForm
from .models import Causa
from .models import CausaContacto
from .models import CuentaExterna
from .permisos import causas_visibles

POR_PAGINA = 20


@login_required
def causa_lista(request):
    causas = causas_visibles(request.user).select_related(
        "sistema",
        "juzgado",
        "organismo",
    )
    busqueda = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "").strip()
    juzgado_id = request.GET.get("juzgado", "").strip()
    solo_mias = request.GET.get("mias") == "1"

    if busqueda:
        causas = causas.filter(
            Q(numero__icontains=busqueda) | Q(caratula__icontains=busqueda),
        )
    if estado:
        causas = causas.filter(estado=estado)
    if juzgado_id.isdigit():
        causas = causas.filter(juzgado_id=int(juzgado_id))
    if solo_mias:
        causas = causas.filter(usuarios__usuario=request.user).distinct()

    pagina = Paginator(causas, POR_PAGINA).get_page(request.GET.get("page"))
    contexto = {
        "pagina": pagina,
        "q": busqueda,
        "estado": estado,
        "juzgado": juzgado_id,
        "mias": solo_mias,
        "estados": EstadoCausa.values,
        "juzgados": Contacto.objects.filter(tipo=TipoContacto.JUZGADO, activo=True),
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
    contexto = _contexto_contactos(causa)
    contexto["usuarios"] = causa.usuarios.select_related("usuario")
    contexto["eventos"] = causa.eventos.order_by("inicio")
    return render(request, "core/causa_detalle.html", contexto)


@login_required
def causa_formulario(request, pk: int | None = None):
    causa = get_object_or_404(Causa, pk=pk) if pk else None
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
    causa = get_object_or_404(Causa, pk=pk)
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
    causa = get_object_or_404(Causa, pk=pk)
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
    causa = get_object_or_404(Causa, pk=pk)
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
