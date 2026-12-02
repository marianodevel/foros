from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from foros.core.permisos import contactos_visibles

from .constants import TipoContacto
from .forms import ContactoForm
from .forms import DomicilioFormSet
from .forms import MatriculaFormSet
from .forms import MedioContactoFormSet
from .forms import SecretariaFormSet
from .forms import detalle_form_para
from .models import Contacto

POR_PAGINA = 20


@login_required
def lista(request):
    contactos = (
        contactos_visibles(request.user)
        .select_related(
            "cliente",
            "contraparte",
            "juzgado",
            "perito",
        )
        .prefetch_related("medios")
    )
    busqueda = request.GET.get("q", "").strip()
    tipo = request.GET.get("tipo", "")
    if busqueda:
        contactos = contactos.filter(nombre__icontains=busqueda)
    if tipo in TipoContacto.values:
        contactos = contactos.filter(tipo=tipo)

    pagina = Paginator(contactos, POR_PAGINA).get_page(request.GET.get("page"))
    contexto = {
        "pagina": pagina,
        "q": busqueda,
        "tipo": tipo,
        "tipos": TipoContacto.choices,
    }
    if request.headers.get("HX-Request"):
        return render(request, "contactos/lista.html#tabla", contexto)
    return render(request, "contactos/lista.html", contexto)


@login_required
def detalle(request, pk: int):
    contacto = get_object_or_404(
        contactos_visibles(request.user).prefetch_related(
            "domicilios",
            "medios",
            "matriculas",
            "secretarias",
            "vinculos_causa__causa",
            "vinculos_causa__rol",
        ),
        pk=pk,
    )
    return render(request, "contactos/detalle.html", {"contacto": contacto})


def _formularios_para(tipo: str, contacto: Contacto, datos):
    detalle = contacto.detalle if contacto.pk else None
    formsets = [
        {
            "titulo": "Domicilios",
            "formset": DomicilioFormSet(datos, instance=contacto, prefix="domicilios"),
        },
        {
            "titulo": "Teléfonos, emails y domicilios electrónicos",
            "formset": MedioContactoFormSet(datos, instance=contacto, prefix="medios"),
        },
    ]
    if tipo == TipoContacto.ABOGADO:
        formsets.append(
            {
                "titulo": "Matrículas",
                "formset": MatriculaFormSet(
                    datos,
                    instance=contacto,
                    prefix="matriculas",
                ),
            },
        )
    if tipo == TipoContacto.JUZGADO:
        formsets.append(
            {
                "titulo": "Secretarías",
                "formset": SecretariaFormSet(
                    datos,
                    instance=contacto,
                    prefix="secretarias",
                ),
            },
        )
    return detalle_form_para(tipo, datos, instance=detalle), formsets


@login_required
def formulario(request, pk: int | None = None):
    contacto = get_object_or_404(Contacto, pk=pk) if pk else None
    if contacto is not None:
        tipo = contacto.tipo
    else:
        tipo = (
            request.POST.get("tipo") or request.GET.get("tipo") or TipoContacto.CLIENTE
        )
        if tipo not in TipoContacto.values:
            tipo = TipoContacto.CLIENTE

    datos = request.POST or None
    form = ContactoForm(datos, instance=contacto)
    detalle_form, formsets = _formularios_para(tipo, contacto or Contacto(), datos)

    if request.method == "POST":
        valido = form.is_valid()
        if detalle_form is not None:
            valido = detalle_form.is_valid() and valido
        for bloque in formsets:
            valido = bloque["formset"].is_valid() and valido

        if valido:
            contacto = form.save(commit=False)
            contacto.actualizado_por = request.user
            if contacto.pk is None:
                contacto.creado_por = request.user
            contacto.save()
            if detalle_form is not None:
                detalle = detalle_form.save(commit=False)
                detalle.contacto = contacto
                detalle.save()
            for bloque in formsets:
                bloque["formset"].instance = contacto
                bloque["formset"].save()
            messages.success(request, "Contacto guardado.")
            return redirect("contactos:detalle", pk=contacto.pk)
        messages.error(request, "Revisá los datos del formulario.")

    contexto = {
        "form": form,
        "detalle_form": detalle_form,
        "formsets": formsets,
        "contacto": contacto,
        "tipo": tipo,
        "titulo": "Editar contacto" if contacto else "Nuevo contacto",
        "cancelar": reverse("contactos:detalle", args=[contacto.pk])
        if contacto
        else reverse("contactos:lista"),
    }
    return render(request, "contactos/formulario.html", contexto)


@login_required
def eliminar(request, pk: int):
    contacto = get_object_or_404(Contacto, pk=pk)
    if request.method == "POST":
        contacto.delete()
        messages.success(request, "Contacto eliminado.")
        return redirect("contactos:lista")
    return render(
        request,
        "contactos/confirmar_eliminar.html",
        {
            "objeto": contacto,
            "cancelar": reverse("contactos:detalle", args=[contacto.pk]),
        },
    )


@login_required
@require_POST
def cambiar_estado(request, pk: int):
    contacto = get_object_or_404(Contacto, pk=pk)
    contacto.activo = not contacto.activo
    contacto.actualizado_por = request.user
    contacto.save(update_fields=["activo", "actualizado_por", "actualizado"])
    messages.success(
        request,
        "Contacto activado." if contacto.activo else "Contacto desactivado.",
    )
    return redirect("contactos:detalle", pk=contacto.pk)
