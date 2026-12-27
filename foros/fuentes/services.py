from __future__ import annotations

import hashlib
from dataclasses import asdict
from typing import TYPE_CHECKING

from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.search import SearchQuery
from django.contrib.postgres.search import SearchRank
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.db.models import Q

from .adapters import EN_VIVO
from .models import Cita
from .models import Documento
from .permisos import modelos_citables
from .permisos import objetos_accesibles
from .permisos import puede_acceder_objeto

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.db import models

TTL = 60 * 60 * 24


def buscar_local(
    q: str,
    fuente: str | None = None,
    limite: int = 20,
) -> list[Documento]:
    """Búsqueda local de texto completo en español ordenada por relevancia."""
    consulta = SearchQuery(q, config="spanish", search_type="websearch")
    qs = Documento.objects.filter(busqueda=consulta)
    if fuente:
        qs = qs.filter(fuente=fuente)
    return list(
        qs.annotate(rank=SearchRank(F("busqueda"), consulta)).order_by(
            "-rank",
            F("fecha").desc(nulls_last=True),
            "-pk",
        )[:limite],
    )


def buscar_en_vivo(fuente: str, q: str, limite: int = 20) -> list[Documento]:
    """Consulta externa, cacheada 24 h. Persiste lo obtenido para poder citarlo."""
    huella = hashlib.sha256(f"{q.strip().lower()}|{limite}".encode()).hexdigest()
    clave = f"fuentes:{fuente}:{huella}"
    ids = cache.get(clave)
    if ids is None:
        ids = []
        for r in EN_VIVO[fuente]().buscar(q, limite):
            datos = asdict(r)
            id_externo = str(datos.pop("id_externo"))[:200]
            datos["url"] = (datos["url"] or "")[:1000]
            datos["tipo"] = (datos["tipo"] or "")[:100]
            doc, _ = Documento.objects.update_or_create(
                fuente=fuente,
                id_externo=id_externo,
                defaults=datos,
            )
            ids.append(doc.pk)
        cache.set(clave, ids, TTL)
    docs = Documento.objects.in_bulk(ids)
    return [docs[i] for i in ids if i in docs]


def _aplicar_resultado_en_documento(documento: Documento, resultado) -> None:
    if resultado.texto:
        documento.texto = resultado.texto
    limites = {"tipo": 100, "url": 1000}
    for campo in ("tipo", "titulo", "resumen", "organismo", "url"):
        valor = getattr(resultado, campo, "") or ""
        if valor and not getattr(documento, campo):
            if campo in limites:
                valor = valor[: limites[campo]]
            setattr(documento, campo, valor)
    if resultado.fecha and not documento.fecha:
        documento.fecha = resultado.fecha
    if resultado.datos:
        documento.datos = {**(documento.datos or {}), **resultado.datos}


def completar_documento(documento: Documento) -> Documento:
    """Completa el texto de un documento bajo demanda si la fuente lo soporta (RF7).

    Cachea por 24 h tanto el éxito como el resultado ``None`` para evitar pedidos
    repetidos. Si ``obtener()`` lanza ``FuenteError``, no cachea y lo propaga.
    """
    if documento.texto or documento.fuente not in EN_VIVO:
        return documento
    clave = f"fuentes:doc:{documento.fuente}:{documento.id_externo}"
    if cache.get(clave) is not None:
        return documento

    resultado = EN_VIVO[documento.fuente]().obtener(documento.id_externo)
    if resultado is None:
        cache.set(clave, False, TTL)  # noqa: FBT003
        return documento

    _aplicar_resultado_en_documento(documento, resultado)
    documento.save()
    cache.set(clave, True, TTL)  # noqa: FBT003
    return documento


def resolver_objeto_citable(
    modelo: str,
    object_id: str | int,
) -> tuple[ContentType, models.Model]:
    """Valida el modelo contra la lista blanca y resuelve la instancia destino.

    Lanza ``ValueError`` si el modelo no es válido/citable y ``LookupError``
    si el objeto no existe.
    """
    modelo_norm = (modelo or "").strip().lower()
    if modelo_norm not in modelos_citables() or "." not in modelo_norm:
        msg = "Ese modelo no admite citas."
        raise ValueError(msg)
    app_label, model_name = modelo_norm.split(".", 1)
    try:
        ct = ContentType.objects.get_by_natural_key(app_label, model_name)
    except ContentType.DoesNotExist as exc:
        msg = "Ese modelo no admite citas."
        raise ValueError(msg) from exc
    model_class = ct.model_class()
    if model_class is None:
        msg = "Ese modelo no admite citas."
        raise ValueError(msg)
    try:
        objeto = ct.get_object_for_this_type(pk=object_id)
    except (model_class.DoesNotExist, ValueError, TypeError) as exc:
        msg = "No existe el objeto indicado."
        raise LookupError(msg) from exc
    return ct, objeto


def crear_cita(
    *,
    usuario,
    documento: Documento,
    modelo: str,
    object_id: str | int,
) -> Cita:
    """Crea una cita copiando título, texto y URL del documento actual."""
    ct, objeto = resolver_objeto_citable(modelo, object_id)
    if not puede_acceder_objeto(usuario, objeto, accion="crear"):
        msg = "No tenés permiso para citar en este expediente."
        raise PermissionDenied(msg)
    return Cita.objects.create(
        documento=documento,
        content_type=ct,
        object_id=str(objeto.pk),
        titulo_citado=documento.titulo,
        texto_citado=documento.texto or documento.resumen,
        url_citada=documento.url,
    )


def listar_citas_de_objeto(objeto: models.Model) -> models.QuerySet[Cita]:
    """Devuelve las citas asociadas a un objeto ya autorizado."""
    ct = ContentType.objects.get_for_model(objeto)
    return (
        Cita.objects.filter(content_type=ct, object_id=str(objeto.pk))
        .select_related("documento", "content_type")
        .order_by("-creada", "-pk")
    )


def _iter_modelos_citables(
    etiquetas: list[str],
) -> Iterator[tuple[str, ContentType, type[models.Model]]]:
    for etiqueta in etiquetas:
        if "." not in etiqueta:
            continue
        app_label, model_name = etiqueta.split(".", 1)
        try:
            ct = ContentType.objects.get_by_natural_key(app_label, model_name)
        except ContentType.DoesNotExist:
            continue
        model_class = ct.model_class()
        if model_class is None:
            continue
        yield etiqueta, ct, model_class


def _filtro_citas_usuario(usuario, etiquetas: list[str]) -> Q:
    filtro = Q()
    for _, ct, model_class in _iter_modelos_citables(etiquetas):
        pks = [
            str(pk)
            for pk in objetos_accesibles(
                usuario,
                model_class,
                accion="ver",
            ).values_list("pk", flat=True)
        ]
        if pks:
            filtro |= Q(content_type=ct, object_id__in=pks)
    return filtro


def citas_accesibles_para_usuario(
    usuario,
    *,
    modelo: str | None = None,
    object_id: str | None = None,
) -> models.QuerySet[Cita]:
    """Devuelve las citas que el usuario puede ver según sus permisos."""
    if object_id:
        if not modelo:
            msg = "Indicá el modelo junto con object_id."
            raise ValueError(msg)
        ct, objeto = resolver_objeto_citable(modelo, object_id)
        if not puede_acceder_objeto(usuario, objeto, accion="ver"):
            msg = "No tenés permiso para ver las citas de este expediente."
            raise PermissionDenied(msg)
        return (
            Cita.objects.filter(content_type=ct, object_id=str(objeto.pk))
            .select_related("documento", "content_type")
            .order_by("-creada", "-pk")
        )

    if modelo:
        modelo_norm = modelo.strip().lower()
        if modelo_norm not in modelos_citables():
            msg = "Ese modelo no admite citas."
            raise ValueError(msg)
        lista_modelos = [modelo_norm]
    else:
        lista_modelos = modelos_citables()

    filtro = _filtro_citas_usuario(usuario, lista_modelos)
    if not filtro:
        return Cita.objects.none()
    return (
        Cita.objects.filter(filtro)
        .select_related("documento", "content_type")
        .order_by("-creada", "-pk")
    )


def destinos_citables_para_usuario(
    usuario,
    accion: str = "crear",
) -> list[tuple[str, models.Model]]:
    """Lista ``(app_label.modelo, instancia)`` sobre los que el usuario puede actuar."""
    destinos: list[tuple[str, models.Model]] = []
    for etiqueta, _, model_class in _iter_modelos_citables(modelos_citables()):
        destinos.extend(
            (etiqueta, obj)
            for obj in objetos_accesibles(usuario, model_class, accion=accion)
        )
    return destinos
