from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from foros.core.forms import RolCausaForm
from foros.core.funciones import requiere_funcion
from foros.core.funciones_catalogo import Funcion
from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.permisos import causas_visibles
from foros.core.permisos import contactos_visibles
from foros.core.permisos import exigir_permiso
from foros.core.permisos import requiere_permiso
from foros.users.permisos_catalogo import PermisoEstudio

from .constants import TipoContacto
from .forms import ContactoForm
from .forms import DomicilioFormSet
from .forms import MatriculaFormSet
from .forms import MedioContactoFormSet
from .forms import SecretariaFormSet
from .forms import detalle_form_para
from .models import Contacto

if TYPE_CHECKING:
    from django import forms

POR_PAGINA = 20


@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.CONTACTOS_VER.value)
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
        "es_htmx": bool(request.headers.get("HX-Request")),
    }
    if request.headers.get("HX-Request"):
        return render(request, "contactos/lista.html#tabla", contexto)
    return render(request, "contactos/lista.html", contexto)


@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.CONTACTOS_VER.value)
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


def _formularios_para(tipo: str, contacto: Contacto, datos, usuario=None):
    detalle = contacto.detalle_de(tipo) if contacto.pk else None
    formsets = [
        {
            "titulo": "Domicilios",
            "formset": DomicilioFormSet(datos, instance=contacto, prefix="domicilios"),
        },
        {
            "titulo": "Teléfonos y emails",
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
    return (
        detalle_form_para(tipo, datos, instance=detalle, usuario=usuario),
        formsets,
    )


def _causa_de_contexto(request) -> Causa | None:
    """Causa desde la que se abrió el formulario, si se indicó."""
    causa_pk = request.GET.get("causa") or request.POST.get("causa")
    if not causa_pk:
        return None
    if not causa_pk.isdigit():
        raise Http404
    return get_object_or_404(causas_visibles(request.user), pk=int(causa_pk))


def _tipo_formulario(request, contacto: Contacto | None) -> str:
    if request.method == "POST":
        tipo = request.POST.get("tipo")
        if tipo in TipoContacto.values:
            return tipo
    if contacto is not None:
        return contacto.tipo
    tipo = request.GET.get("tipo") or TipoContacto.CLIENTE
    return tipo if tipo in TipoContacto.values else TipoContacto.CLIENTE


def _empleadoras_sugeridas(tipo: str, usuario):
    if tipo != TipoContacto.CLIENTE:
        return []
    return (
        contactos_visibles(usuario)
        .filter(tipo=TipoContacto.TERCERO)
        .order_by("nombre")
        .values_list("nombre", flat=True)
    )


@dataclass
class _FormularioContacto:
    form: ContactoForm
    detalle_form: forms.ModelForm | None
    formsets: list[dict]
    rol_form: RolCausaForm | None


def _formulario_valido(completo: _FormularioContacto) -> bool:
    valido = completo.form.is_valid()
    if completo.detalle_form is not None:
        valido = completo.detalle_form.is_valid() and valido
    if completo.rol_form is not None:
        valido = completo.rol_form.is_valid() and valido
    for bloque in completo.formsets:
        valido = bloque["formset"].is_valid() and valido
    return valido


def _guardar_contacto(
    request,
    completo: _FormularioContacto,
    causa: Causa | None,
) -> Contacto:
    contacto = completo.form.save(commit=False)
    contacto.actualizado_por = request.user
    if contacto.pk is None:
        contacto.creado_por = request.user
        contacto.estudio = request.user.estudio
    contacto.save()
    if completo.detalle_form is not None:
        detalle = completo.detalle_form.save(commit=False)
        detalle.contacto = contacto
        detalle.save()
    for bloque in completo.formsets:
        bloque["formset"].instance = contacto
        bloque["formset"].save()
    if completo.rol_form is not None:
        assert causa is not None
        CausaContacto.objects.get_or_create(
            causa=causa,
            contacto=contacto,
            rol=completo.rol_form.cleaned_data["rol"],
        )
    return contacto


def _destino_contacto(contacto: Contacto | None, causa: Causa | None) -> str:
    if causa is not None:
        return reverse("core:causa_detalle", args=[causa.pk])
    if contacto is not None:
        return reverse("contactos:detalle", args=[contacto.pk])
    return reverse("contactos:lista")


@requiere_funcion(Funcion.CONTACTOS.value)
@login_required
def formulario(request, pk: int | None = None):
    permiso_req = (
        PermisoEstudio.CONTACTOS_EDITAR.value
        if pk
        else PermisoEstudio.CONTACTOS_CREAR.value
    )
    exigir_permiso(request.user, permiso_req)
    contacto = (
        get_object_or_404(contactos_visibles(request.user), pk=pk) if pk else None
    )
    causa = _causa_de_contexto(request)
    modal = request.GET.get("modal") == "1"
    tipo = _tipo_formulario(request, contacto)

    datos = request.POST or None
    form = ContactoForm(datos, instance=contacto)
    detalle_form, formsets = _formularios_para(
        tipo,
        contacto or Contacto(),
        datos,
        usuario=request.user,
    )
    completo = _FormularioContacto(
        form=form,
        detalle_form=detalle_form,
        formsets=formsets,
        rol_form=(
            RolCausaForm(datos) if causa is not None and contacto is None else None
        ),
    )

    if request.method == "POST" and _formulario_valido(completo):
        contacto = _guardar_contacto(request, completo, causa)
        messages.success(request, "Contacto guardado.")
        destino = _destino_contacto(contacto, causa)
        if modal and request.headers.get("HX-Request"):
            respuesta = HttpResponse(status=204)
            respuesta["HX-Redirect"] = destino
            return respuesta
        return redirect(destino)
    if request.method == "POST":
        messages.error(request, "Revisá los datos del formulario.")

    contexto = {
        "form": completo.form,
        "detalle_form": completo.detalle_form,
        "formsets": completo.formsets,
        "rol_form": completo.rol_form,
        "contacto": contacto,
        "causa": causa,
        "modal": modal,
        "accion": request.get_full_path(),
        "tipo": tipo,
        "empleadoras": _empleadoras_sugeridas(tipo, request.user),
        "titulo": "Editar contacto" if contacto else "Nuevo contacto",
        "cancelar": _destino_contacto(contacto, causa),
    }
    if modal and request.headers.get("HX-Request"):
        return render(request, "contactos/_formulario_modal.html", contexto)
    return render(request, "contactos/formulario.html", contexto)


@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.CONTACTOS_ELIMINAR.value)
def eliminar(request, pk: int):
    contacto = get_object_or_404(contactos_visibles(request.user), pk=pk)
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


@requiere_funcion(Funcion.CONTACTOS.value)
@requiere_permiso(PermisoEstudio.CONTACTOS_EDITAR.value)
@require_POST
def cambiar_estado(request, pk: int):
    contacto = get_object_or_404(contactos_visibles(request.user), pk=pk)
    if contacto.es_institucional:
        raise Http404
    contacto.activo = not contacto.activo
    contacto.actualizado_por = request.user
    contacto.save(update_fields=["activo", "actualizado_por", "actualizado"])
    messages.success(
        request,
        "Contacto activado." if contacto.activo else "Contacto desactivado.",
    )
    return redirect("contactos:detalle", pk=contacto.pk)
