"""Gestión y persistencia en caché del estado de tareas asíncronas de PJN."""

from __future__ import annotations

import logging
from typing import Any

from celery.result import AsyncResult
from django.core.cache import cache

from .exceptions import SesionPJNExpirada

logger = logging.getLogger(__name__)

_CACHE_TTL_SEGUNDOS = 86400


def _obtener_clave_cache(cuit: str, nombre_fase: str) -> str:
    return f"pjn_tarea_{cuit}_{nombre_fase}"


def _formatear_resultado(resultado: Any) -> str:
    if isinstance(resultado, dict):
        if "relacionados" in resultado:
            return (
                f"Expedientes relacionados: {resultado.get('relacionados', 0)}, "
                f"favoritos: {resultado.get('favoritos', 0)}, "
                f"nuevos: {resultado.get('creados', 0)}, "
                f"actualizados: {resultado.get('actualizados', 0)}."
            )
        if "actuaciones_creadas" in resultado:
            mensaje = (
                f"Expedientes revisados: {resultado.get('expedientes', 0)}. "
                f"Actuaciones nuevas: {resultado.get('actuaciones_creadas', 0)}, "
                f"actualizadas: {resultado.get('actuaciones_actualizadas', 0)}."
            )
            if resultado.get("errores"):
                mensaje += f" Errores: {resultado['errores']}."
            return mensaje
        if "descargados" in resultado:
            partes = [f"PDFs descargados: {resultado.get('descargados', 0)}."]
            if resultado.get("errores"):
                partes.append(f"Errores: {resultado['errores']}.")
            if resultado.get("consolidado"):
                tipo = "parcial" if resultado.get("es_parcial") else "completo"
                partes.append(f"Consolidado {tipo} generado.")
            if resultado.get("limitado"):
                partes.append("Límite temporal del PJN alcanzado.")
            return " ".join(partes)
    return str(resultado)


def obtener_estado_tarea(
    id_tarea: str | None,
    cuit: str,
    nombre_fase: str,
) -> dict[str, Any]:
    """Consulta el estado actual de una tarea Celery para un CUIT y fase."""
    if not id_tarea:
        return {"estado": "IDLE", "resultado": "En espera"}

    tarea = AsyncResult(id_tarea)
    estado_tarea = tarea.state
    resultado_tarea = tarea.result
    datos_estado: dict[str, Any] = {
        "estado": estado_tarea,
        "resultado": _formatear_resultado(resultado_tarea),
    }

    if estado_tarea in ("SUCCESS", "FAILURE", "REVOKED"):
        try:
            tarea.forget()
        except Exception:  # noqa: BLE001 - el backend puede no soportar forget
            logger.debug("No se pudo olvidar la tarea PJN %s", id_tarea)

        resetear_id_tarea(cuit, nombre_fase)
        datos_estado["recargar"] = True

        if SesionPJNExpirada.es_resultado(resultado_tarea):
            datos_estado["sesion_expirada"] = True
            datos_estado["resultado"] = SesionPJNExpirada.limpiar_mensaje(
                resultado_tarea,
            )

        if estado_tarea == "SUCCESS" and (
            not datos_estado["resultado"] or datos_estado["resultado"] == "None"
        ):
            datos_estado["resultado"] = "Completado"
        return datos_estado

    if estado_tarea == "PENDING" and (
        not datos_estado["resultado"] or datos_estado["resultado"] == "None"
    ):
        datos_estado["resultado"] = "En cola..."

    if estado_tarea == "PROGRESS":
        mensaje = (
            resultado_tarea.get("mensaje")
            if isinstance(resultado_tarea, dict)
            else None
        )
        datos_estado["resultado"] = mensaje or "Procesando..."
        return datos_estado

    if estado_tarea == "STARTED" and (
        not datos_estado["resultado"] or datos_estado["resultado"] == "None"
    ):
        datos_estado["resultado"] = "Procesando..."

    return datos_estado


def registrar_tarea_iniciada(cuit: str, nombre_fase: str, id_tarea: str) -> None:
    """Almacena en caché el ID de la tarea activa para el CUIT y fase."""
    cache.set(
        _obtener_clave_cache(cuit, nombre_fase),
        id_tarea,
        timeout=_CACHE_TTL_SEGUNDOS,
    )


def obtener_id_tarea(cuit: str, nombre_fase: str) -> str | None:
    """Devuelve el ID de la tarea activa para el CUIT y fase."""
    return cache.get(_obtener_clave_cache(cuit, nombre_fase))


def resetear_id_tarea(cuit: str, nombre_fase: str) -> None:
    """Elimina de la caché el registro de la tarea activa."""
    cache.delete(_obtener_clave_cache(cuit, nombre_fase))


def cancelar_tarea(cuit: str, nombre_fase: str) -> bool:
    """Revoca la tarea en Celery si existe y limpia su registro en caché."""
    id_tarea = obtener_id_tarea(cuit, nombre_fase)
    if id_tarea:
        try:
            AsyncResult(id_tarea).revoke(terminate=False)
        except Exception:  # noqa: BLE001 - limpiar la caché aunque falle el broker
            logger.warning("No se pudo revocar la tarea PJN %s", id_tarea)
    resetear_id_tarea(cuit, nombre_fase)
    return bool(id_tarea)
