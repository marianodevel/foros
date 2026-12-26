"""Servicios de persistencia, sincronización y caché de PDFs para PJN."""

from __future__ import annotations

import logging
import time
from typing import Any

from django.core.files.base import ContentFile
from django.utils.dateparse import parse_datetime

from .auth import normalizar_cuit
from .client import ClientePJN
from .constants import PAUSA_DESCARGA_PDF_SEGUNDOS
from .constants import PERFIL_DEFECTO
from .cripto import ErrorCifradoPJN
from .cripto import cifrar_sesion
from .cripto import descifrar_sesion
from .exceptions import ErrorPJN
from .exceptions import RateLimitPJN
from .exceptions import SesionPJNExpirada
from .models import ActuacionPJN
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN

logger = logging.getLogger(__name__)


def _parsear_fecha(valor: Any):
    if not valor:
        return None
    if not isinstance(valor, str):
        return valor
    return parse_datetime(valor)


def guardar_sesion_pjn(
    cuit: str,
    datos_sesion: dict[str, Any],
    *,
    perfil_activo: str | None = None,
    incluir_fuera_de_tramite: bool | None = None,
) -> SesionPJN:
    """Persiste o actualiza una ``SesionPJN`` con sus tokens cifrados."""
    cuit_norm = normalizar_cuit(str(datos_sesion.get("cuit") or cuit))
    defaults: dict[str, Any] = {
        "nombre_usuario": str(datos_sesion.get("nombre_usuario") or ""),
        "tokens_cifrados": cifrar_sesion(datos_sesion),
        "estado": SesionPJN.Estado.ACTIVA,
        "ultimo_error": "",
        "fallos_consecutivos": 0,
        "proximo_intento": None,
    }
    if perfil_activo:
        defaults["perfil_activo"] = perfil_activo
    if incluir_fuera_de_tramite is not None:
        defaults["incluir_fuera_de_tramite"] = incluir_fuera_de_tramite
    sesion, _ = SesionPJN.objects.update_or_create(
        cuit=cuit_norm,
        defaults=defaults,
    )
    return sesion


def marcar_sesion_expirada(cuit: str, ultimo_error: str = "") -> None:
    """Marca la sesión como expirada y borra el material cifrado."""
    cuit_norm = normalizar_cuit(cuit)
    SesionPJN.objects.filter(cuit=cuit_norm).update(
        estado=SesionPJN.Estado.EXPIRADA,
        tokens_cifrados="",
        ultimo_error=ultimo_error,
    )


def obtener_sesion_activa(cuit: str) -> SesionPJN:
    """Devuelve la sesión activa para ``cuit`` o lanza ``SesionPJNExpirada``."""
    cuit_norm = normalizar_cuit(cuit)
    sesion = SesionPJN.objects.filter(cuit=cuit_norm).first()
    if (
        sesion is None
        or sesion.estado != SesionPJN.Estado.ACTIVA
        or not sesion.tokens_cifrados
    ):
        raise SesionPJNExpirada
    return sesion


def crear_cliente_desde_sesion(sesion: SesionPJN) -> ClientePJN:
    """Construye un ``ClientePJN`` que persiste automáticamente los tokens nuevos."""
    try:
        datos = descifrar_sesion(sesion.tokens_cifrados)
    except ErrorCifradoPJN as exc:
        marcar_sesion_expirada(sesion.cuit, str(exc))
        raise SesionPJNExpirada(str(exc)) from exc

    def _persistir(nuevos_datos: dict[str, Any]) -> None:
        SesionPJN.objects.filter(pk=sesion.pk).update(
            tokens_cifrados=cifrar_sesion(nuevos_datos),
            estado=SesionPJN.Estado.ACTIVA,
            ultimo_error="",
        )

    return ClientePJN(datos, al_actualizar_sesion=_persistir)


def _resolver_perfil(cliente: ClientePJN, sesion: SesionPJN) -> str:
    try:
        info = cliente.obtener_info_usuario()
    except SesionPJNExpirada:
        raise
    except ErrorPJN:
        logger.warning(
            "No se pudo obtener /api/usuario/info para %s; se usa %s.",
            sesion.cuit,
            sesion.perfil_activo or PERFIL_DEFECTO,
        )
        return sesion.perfil_activo or PERFIL_DEFECTO

    perfil_inicial = info.get("perfilInicial") or {}
    perfil = str(perfil_inicial.get("id") or "").strip()
    if perfil and perfil != sesion.perfil_activo:
        sesion.perfil_activo = perfil
        sesion.save(update_fields=["perfil_activo"])
    return perfil or sesion.perfil_activo or PERFIL_DEFECTO


def guardar_expediente_pjn(
    cuit: str,
    item: dict[str, Any],
    *,
    es_relacionado: bool | None = None,
    es_favorito: bool | None = None,
    fuera_de_tramite: bool | None = None,
) -> tuple[ExpedientePJN, bool]:
    """Crea o actualiza un ``ExpedientePJN`` a partir de un JSON de SCW."""
    cuit_norm = normalizar_cuit(cuit)
    pjn_id = int(item["id"])
    camara = item.get("camara") or {}
    oficina = item.get("oficinaActual") or {}

    defaults: dict[str, Any] = {
        "clave": str(item.get("clave") or "").strip(),
        "numero": item.get("numero"),
        "anio": item.get("anio"),
        "numero_subexpediente": int(item.get("numeroSubexpediente") or 0),
        "caratula": str(item.get("caratula") or "").strip()[:500],
        "situacion": str(item.get("situacion") or "").strip(),
        "fecha_ult_actuacion": _parsear_fecha(item.get("fechaUltimaActuacion")),
        "camara_codigo": str(camara.get("codigo") or "").strip(),
        "camara_abreviatura": str(camara.get("abreviatura") or "").strip(),
        "camara_descripcion": str(camara.get("descripcion") or "").strip(),
        "oficina_codigo": str(oficina.get("codigo") or "").strip(),
        "oficina_descripcion": str(oficina.get("descripcion") or "").strip(),
    }
    if es_relacionado is not None:
        defaults["es_relacionado"] = es_relacionado
    if es_favorito is not None:
        defaults["es_favorito"] = es_favorito
    elif "esFavorito" in item:
        defaults["es_favorito"] = bool(item.get("esFavorito"))
    if fuera_de_tramite is not None:
        defaults["fuera_de_tramite"] = fuera_de_tramite

    return ExpedientePJN.objects.update_or_create(
        cuit_usuario=cuit_norm,
        pjn_id=pjn_id,
        defaults=defaults,
    )


def guardar_actuaciones_lote(
    expediente: ExpedientePJN,
    items: list[dict[str, Any]],
    *,
    novedad: NovedadPJN | None = None,
) -> tuple[int, int]:
    """Persiste un lote de actuaciones evitando duplicados por ``pjn_id``."""
    creadas = 0
    actualizadas = 0
    for item in items:
        pjn_id = int(item["id"])
        tipo_obj = item.get("tipoActuacion") or {}
        defaults: dict[str, Any] = {
            "fecha_actuacion": _parsear_fecha(item.get("fechaActuacion")),
            "tipo": str(tipo_obj.get("descripcion") or "").strip()[:150],
            "detalle": str(item.get("detalle") or "").strip(),
            "oficina": str(item.get("oficina") or "").strip()[:255],
            "codigo_oficina": str(item.get("codigoOficina") or "").strip()[:50],
            "foja_inicial": item.get("fojaInicial"),
            "cantidad_fojas": item.get("cantidadFojas"),
            "tiene_documento": bool(item.get("tieneDocumento")),
            "es_actual": bool(item.get("isActual", True)),
            "usuario_pjn": str(item.get("usuario") or "").strip()[:50],
        }
        actuacion, creada = ActuacionPJN.objects.get_or_create(
            expediente=expediente,
            pjn_id=pjn_id,
            defaults={**defaults, "novedad": novedad},
        )
        if creada:
            creadas += 1
        else:
            for campo, valor in defaults.items():
                setattr(actuacion, campo, valor)
            actuacion.save(update_fields=list(defaults.keys()))
            actualizadas += 1
    return creadas, actualizadas


def sincronizar_expedientes_pjn(
    cuit: str,
    *,
    incluir_fuera_de_tramite: bool = False,
    incluir_favoritos: bool = True,
) -> dict[str, int]:
    """Sincroniza mis relacionados (y opcionalmente favoritos) desde SCW."""
    cuit_norm = normalizar_cuit(cuit)
    sesion = obtener_sesion_activa(cuit_norm)
    cliente = crear_cliente_desde_sesion(sesion)

    try:
        perfil = _resolver_perfil(cliente, sesion)
        if incluir_fuera_de_tramite:
            en_tramite = cliente.listar_relacionados(
                perfil=perfil,
                incluir_fuera_de_tramite=False,
            )
            ids_en_tramite = {int(item["id"]) for item in en_tramite}
            relacionados = cliente.listar_relacionados(
                perfil=perfil,
                incluir_fuera_de_tramite=True,
            )
        else:
            relacionados = cliente.listar_relacionados(
                perfil=perfil,
                incluir_fuera_de_tramite=False,
            )
            ids_en_tramite = {int(item["id"]) for item in relacionados}

        favoritos = cliente.listar_favoritos() if incluir_favoritos else []
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        raise

    if sesion.incluir_fuera_de_tramite != incluir_fuera_de_tramite:
        sesion.incluir_fuera_de_tramite = incluir_fuera_de_tramite
        sesion.save(update_fields=["incluir_fuera_de_tramite"])

    creados = 0
    actualizados = 0
    ids_relacionados = set()

    for item in relacionados:
        pjn_id = int(item["id"])
        ids_relacionados.add(pjn_id)
        _, creado = guardar_expediente_pjn(
            cuit_norm,
            item,
            es_relacionado=True,
            fuera_de_tramite=pjn_id not in ids_en_tramite,
        )
        if creado:
            creados += 1
        else:
            actualizados += 1

    for item in favoritos:
        pjn_id = int(item["id"])
        es_rel = True if pjn_id in ids_relacionados else None
        _, creado = guardar_expediente_pjn(
            cuit_norm,
            item,
            es_relacionado=es_rel,
            es_favorito=True,
        )
        if creado:
            creados += 1
        elif pjn_id not in ids_relacionados:
            actualizados += 1

    return {
        "relacionados": len(relacionados),
        "favoritos": len(favoritos),
        "creados": creados,
        "actualizados": actualizados,
    }


def sincronizar_actuaciones_expediente(
    cuit: str,
    expediente: ExpedientePJN,
    *,
    novedad: NovedadPJN | None = None,
) -> tuple[int, int]:
    """Sincroniza todas las actuaciones de un expediente puntual."""
    cuit_norm = normalizar_cuit(cuit)
    sesion = obtener_sesion_activa(cuit_norm)
    cliente = crear_cliente_desde_sesion(sesion)
    try:
        items = cliente.listar_actuaciones(expediente.pjn_id)
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        raise
    return guardar_actuaciones_lote(expediente, items, novedad=novedad)


def sincronizar_todas_las_actuaciones(cuit: str) -> dict[str, int]:
    """Sincroniza las actuaciones de todos los expedientes guardados del CUIT."""
    cuit_norm = normalizar_cuit(cuit)
    expedientes = ExpedientePJN.objects.filter(cuit_usuario=cuit_norm).order_by("pk")
    total_exp = 0
    total_creadas = 0
    total_actualizadas = 0
    for expediente in expedientes.iterator():
        creadas, actualizadas = sincronizar_actuaciones_expediente(
            cuit_norm,
            expediente,
        )
        total_exp += 1
        total_creadas += creadas
        total_actualizadas += actualizadas
    return {
        "expedientes": total_exp,
        "actuaciones_creadas": total_creadas,
        "actuaciones_actualizadas": total_actualizadas,
    }


def obtener_o_descargar_pdf_actuacion(
    actuacion: ActuacionPJN,
    *,
    cuit: str | None = None,
) -> tuple[ActuacionPJN, int | None]:
    """Devuelve la actuación con su PDF cacheado en disco, descargándolo si falta."""
    if actuacion.pdf_cacheado:
        return actuacion, None

    cuit_norm = normalizar_cuit(cuit or actuacion.expediente.cuit_usuario)
    sesion = obtener_sesion_activa(cuit_norm)
    cliente = crear_cliente_desde_sesion(sesion)
    try:
        contenido, nombre, remaining = cliente.descargar_pdf_actuacion(
            actuacion.expediente.pjn_id,
            actuacion.pjn_id,
            es_actual=actuacion.es_actual,
        )
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        raise

    actuacion.nombre_pdf = nombre[:255]
    actuacion.archivo_pdf.save(
        nombre[:255],
        ContentFile(contenido),
        save=False,
    )
    actuacion.save(update_fields=["archivo_pdf", "nombre_pdf"])
    return actuacion, remaining


def descargar_pdfs_de_expediente(
    cuit: str,
    expediente: ExpedientePJN,
    *,
    pausa_segundos: float = PAUSA_DESCARGA_PDF_SEGUNDOS,
) -> dict[str, Any]:
    """Descarga los PDFs pendientes de un expediente respetando el rate-limit."""
    pendientes = list(
        expediente.actuaciones.filter(tiene_documento=True).ordenadas_por_fecha(),
    )
    descargados = 0
    omitidos = 0
    limitado = False

    for actuacion in pendientes:
        if actuacion.pdf_cacheado:
            omitidos += 1
            continue
        if descargados > 0 and pausa_segundos > 0:
            time.sleep(pausa_segundos)
        try:
            _, remaining = obtener_o_descargar_pdf_actuacion(actuacion, cuit=cuit)
        except RateLimitPJN:
            limitado = True
            break
        descargados += 1
        if remaining is not None and remaining <= 0:
            limitado = True
            break

    return {
        "descargados": descargados,
        "omitidos": omitidos,
        "limitado": limitado,
    }
