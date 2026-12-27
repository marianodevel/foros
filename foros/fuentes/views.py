from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .adapters import EN_VIVO
from .adapters.base import FuenteError
from .catalogo import CATALOGO
from .catalogo import Modo
from .models import Cita
from .models import Documento
from .permisos import puede_acceder_objeto
from .permisos import solo_miembros

MIN_QUERY_LEN = 2
MAX_QUERY_LEN = 200
MIN_LIMITE = 1
MAX_LIMITE = 25
DEFAULT_LIMITE = 20

_API_KEYS_POR_FUENTE = {
    "juridica": "JURIDICA_API_KEY",
    "legalize": "LEGALIZE_API_KEY",
}

_ETIQUETAS_DATOS = {
    "expediente": "Expediente",
    "tomo_reg_folio": "Tomo / Reg. / Folio",
    "voces": "Voces",
    "protocolo": "Protocolo",
    "has_pdf": "PDF disponible",
    "pdf_url": "Enlace al PDF",
    "provincia_nombre": "Provincia",
    "provincia_id": "Código de provincia",
    "numero_norma": "Número de norma",
    "estado_vigencia": "Estado de vigencia",
    "informacion_digesto": "Información de digesto",
    "categorias": "Categorías",
    "autor": "Autor",
    "status": "Estado",
    "text_state": "Estado del texto",
    "article_count": "Artículos",
    "reform_count": "Reformas",
    "kind": "Tipo de texto",
    "warning": "Advertencia",
    "last_updated": "Última actualización",
    "content_url": "Archivo Markdown",
    "id_infojus": "ID SAIJ",
    "tipo_documento": "Tipo de documento",
    "jurisdiccion": "Jurisdicción",
    "provincia": "Provincia",
    "estado": "Estado",
    "numero": "Número",
    "descriptores": "Descriptores",
    "magistrados": "Magistrados",
    "sumarios_relacionados": "Sumarios relacionados",
    "publicacion": "Publicación",
    "editorial": "Editorial",
    "fecha_publicacion": "Fecha de publicación",
    "codigo_sumario": "Sumario",
    "id_fallo": "ID de fallo",
    "materia": "Materia",
    "caratula": "Carátula",
    "tribunal_origen": "Tribunal de origen",
    "referencia_fallo": "Referencia del fallo",
    "nro_registro": "N.º de registro",
    "causa": "Causa",
    "observacion": "Observación",
    "seccion": "Sección",
    "boletin": "Boletín",
}


def _fuente_requiere_api_key_faltante(clave: str) -> bool:
    setting_name = _API_KEYS_POR_FUENTE.get(clave)
    if not setting_name:
        return False
    return not str(getattr(settings, setting_name, "") or "").strip()


def _formatear_datos_extra(datos: dict | None) -> list[dict]:
    if not isinstance(datos, dict):
        return []
    salida: list[dict] = []
    for clave, valor in datos.items():
        if valor is None or valor in ("", []):
            continue
        etiqueta = _ETIQUETAS_DATOS.get(clave, clave.replace("_", " ").capitalize())
        if isinstance(valor, bool):
            salida.append(
                {
                    "etiqueta": etiqueta,
                    "tipo": "texto",
                    "valor": "Sí" if valor else "No",
                },
            )
        elif isinstance(valor, list):
            items = [str(v).strip() for v in valor if str(v).strip()]
            if items:
                salida.append({"etiqueta": etiqueta, "tipo": "lista", "valor": items})
        elif isinstance(valor, str) and valor.strip().startswith(("http://", "https://")):
            salida.append({"etiqueta": etiqueta, "tipo": "url", "valor": valor.strip()})
        else:
            salida.append({"etiqueta": etiqueta, "tipo": "texto", "valor": str(valor)})
    return salida


def _redirigir_seguro(request, fallback: str):
    destino = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if destino and url_has_allowed_host_and_scheme(
        url=destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(destino)
    return redirect(fallback)


def _parsear_limite(valor: str | None) -> int:
    try:
        numero = int(valor) if valor else DEFAULT_LIMITE
    except (TypeError, ValueError):
        return DEFAULT_LIMITE
    return max(MIN_LIMITE, min(MAX_LIMITE, numero))


def _destinos_con_preseleccion(usuario, causa_id: str):
    destinos = services.destinos_citables_para_usuario(usuario, accion="crear")
    causa_preseleccionada = None
    causa_preseleccionada_obj = None
    causa_id_norm = (causa_id or "").strip()
    if causa_id_norm:
        for modelo, obj in destinos:
            if modelo == "core.causa" and str(obj.pk) == causa_id_norm:
                causa_preseleccionada = (modelo, str(obj.pk))
                causa_preseleccionada_obj = obj
                break
    return destinos, causa_preseleccionada, causa_preseleccionada_obj


@solo_miembros
def buscar(request):
    """Buscador web de fuentes jurídicas (local por defecto, en vivo a pedido)."""
    q = (request.GET.get("q") or "").strip()
    clave = (request.GET.get("fuente") or "").strip()
    limite = _parsear_limite(request.GET.get("limite"))
    causa_param = (request.GET.get("causa") or "").strip()

    (
        destinos_citables,
        causa_preseleccionada,
        causa_preseleccionada_obj,
    ) = _destinos_con_preseleccion(request.user, causa_param)

    resultados: list[Documento] = []
    enlace_fuente = None
    error_busqueda = ""
    busqueda_ejecutada = False
    fuente_obj = CATALOGO.get(clave) if clave else None
    fuentes_sin_clave = {
        k for k in _API_KEYS_POR_FUENTE if _fuente_requiere_api_key_faltante(k)
    }

    if clave and fuente_obj is None:
        error_busqueda = "La fuente seleccionada no existe."
    elif fuente_obj and fuente_obj.modo == Modo.ENLACE:
        enlace_fuente = fuente_obj
    elif q:
        if len(q) < MIN_QUERY_LEN or len(q) > MAX_QUERY_LEN:
            error_busqueda = (
                f"La consulta debe tener entre {MIN_QUERY_LEN} y "
                f"{MAX_QUERY_LEN} caracteres."
            )
        else:
            busqueda_ejecutada = True
            try:
                if clave in EN_VIVO:
                    resultados = services.buscar_en_vivo(clave, q, limite)
                else:
                    resultados = services.buscar_local(q, clave or None, limite)
            except FuenteError as exc:
                error_busqueda = str(exc)

    total_docs_locales = Documento.objects.count()
    contexto = {
        "q": q,
        "fuente_seleccionada": clave,
        "fuente_obj": fuente_obj,
        "limite": limite,
        "fuentes_buscables": [
            f for f in CATALOGO.values() if f.modo in (Modo.INGESTA, Modo.EN_VIVO)
        ],
        "fuentes_enlace": [f for f in CATALOGO.values() if f.modo == Modo.ENLACE],
        "fuentes_sin_clave": fuentes_sin_clave,
        "resultados": resultados,
        "enlace_fuente": enlace_fuente,
        "error_busqueda": error_busqueda,
        "busqueda_ejecutada": busqueda_ejecutada,
        "destinos_citables": destinos_citables,
        "causa_preseleccionada": causa_preseleccionada,
        "causa_preseleccionada_obj": causa_preseleccionada_obj,
        "causa_param": causa_param,
        "total_docs_locales": total_docs_locales,
        "total_docs_locales_fmt": f"{total_docs_locales:,}".replace(",", "."),
    }
    if request.headers.get("HX-Request"):
        return render(request, "fuentes/_resultados.html", contexto)
    return render(request, "fuentes/buscar.html", contexto)


@solo_miembros
def catalogo(request):
    """Catálogo completo de fuentes jurídicas configuradas."""
    fuentes_catalogo = [
        {
            "fuente": f,
            "falta_clave": _fuente_requiere_api_key_faltante(f.clave),
        }
        for f in CATALOGO.values()
    ]
    conteo_modos = {
        "ingesta": sum(1 for f in CATALOGO.values() if f.modo == Modo.INGESTA),
        "en_vivo": sum(1 for f in CATALOGO.values() if f.modo == Modo.EN_VIVO),
        "enlace": sum(1 for f in CATALOGO.values() if f.modo == Modo.ENLACE),
    }
    contexto = {
        "fuentes_catalogo": fuentes_catalogo,
        "conteo_modos": conteo_modos,
    }
    return render(request, "fuentes/catalogo.html", contexto)


@solo_miembros
def documento_detalle(request, pk: int):
    """Detalle completo de un documento jurídico con opción de citarlo."""
    documento = get_object_or_404(Documento, pk=pk)
    error_texto_completo = ""
    try:
        documento = services.completar_documento(documento)
    except FuenteError as exc:
        error_texto_completo = str(exc)
    fuente_info = CATALOGO.get(documento.fuente)
    causa_param = (request.GET.get("causa") or "").strip()
    (
        destinos_citables,
        causa_preseleccionada,
        causa_preseleccionada_obj,
    ) = _destinos_con_preseleccion(request.user, causa_param)
    contexto = {
        "documento": documento,
        "fuente_info": fuente_info,
        "error_texto_completo": error_texto_completo,
        "datos_formateados": _formatear_datos_extra(documento.datos),
        "destinos_citables": destinos_citables,
        "causa_preseleccionada": causa_preseleccionada,
        "causa_preseleccionada_obj": causa_preseleccionada_obj,
        "causa_param": causa_param,
    }
    return render(request, "fuentes/documento_detalle.html", contexto)


@solo_miembros
@require_POST
def cita_crear(request):
    """Crea una cita jurídica vinculada a un objeto citable (causa)."""
    documento_id = (request.POST.get("documento") or "").strip()
    if not documento_id.isdigit():
        messages.error(request, "Indicá un documento válido para citar.")
        return _redirigir_seguro(request, reverse("fuentes:buscar"))

    documento = get_object_or_404(Documento, pk=int(documento_id))
    modelo = (request.POST.get("modelo") or "core.causa").strip()
    object_id = (request.POST.get("object_id") or "").strip()
    if not object_id:
        messages.error(request, "Seleccioná una causa para registrar la cita.")
        return _redirigir_seguro(
            request,
            reverse("fuentes:documento_detalle", args=[documento.pk]),
        )

    try:
        services.crear_cita(
            usuario=request.user,
            documento=documento,
            modelo=modelo,
            object_id=object_id,
        )
    except PermissionDenied:
        raise
    except (ValueError, LookupError) as exc:
        messages.error(request, str(exc))
        return _redirigir_seguro(
            request,
            reverse("fuentes:documento_detalle", args=[documento.pk]),
        )

    messages.success(request, "Cita jurídica agregada a la causa.")
    return _redirigir_seguro(
        request,
        reverse("fuentes:documento_detalle", args=[documento.pk]),
    )


@solo_miembros
@require_POST
def cita_eliminar(request, pk: int):
    """Elimina una cita jurídica si el usuario tiene permiso de edición."""
    cita = get_object_or_404(
        Cita.objects.select_related("documento", "content_type"),
        pk=pk,
    )
    if not puede_acceder_objeto(request.user, cita.destino, accion="eliminar"):
        raise PermissionDenied
    cita.delete()
    messages.success(request, "Cita jurídica eliminada.")
    return _redirigir_seguro(request, reverse("fuentes:buscar"))
