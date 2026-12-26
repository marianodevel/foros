"""Tareas Celery para la integración con PJN (SCW)."""

from __future__ import annotations

from typing import Any

from celery import shared_task

from .models import ExpedientePJN
from .polling import ejecutar_polling_usuario_pjn
from .polling import encolar_polling_pjn
from .services import descargar_pdfs_de_expediente
from .services import sincronizar_actuaciones_expediente
from .services import sincronizar_expedientes_pjn
from .services import sincronizar_todas_las_actuaciones


@shared_task(
    bind=True,
    name="pjn.sincronizar_expedientes",
    soft_time_limit=1800,
    time_limit=1860,
)
def sincronizar_expedientes_pjn_task(
    self,
    cuit: str,
    *,
    incluir_fuera_de_tramite: bool = False,
    incluir_favoritos: bool = True,
) -> dict[str, int]:
    return sincronizar_expedientes_pjn(
        cuit,
        incluir_fuera_de_tramite=incluir_fuera_de_tramite,
        incluir_favoritos=incluir_favoritos,
    )


@shared_task(
    bind=True,
    name="pjn.sincronizar_actuaciones",
    soft_time_limit=1800,
    time_limit=1860,
)
def sincronizar_actuaciones_pjn_task(
    self,
    cuit: str,
    expediente_pk: int | None = None,
) -> dict[str, int]:
    if expediente_pk is not None:
        expediente = ExpedientePJN.objects.get(pk=expediente_pk, cuit_usuario=cuit)
        creadas, actualizadas = sincronizar_actuaciones_expediente(cuit, expediente)
        return {
            "expedientes": 1,
            "actuaciones_creadas": creadas,
            "actuaciones_actualizadas": actualizadas,
        }
    return sincronizar_todas_las_actuaciones(cuit)


@shared_task(
    bind=True,
    name="pjn.descargar_pdfs_expediente",
    soft_time_limit=1800,
    time_limit=1860,
)
def descargar_pdfs_expediente_pjn_task(
    self,
    cuit: str,
    expediente_pk: int,
) -> dict[str, Any]:
    expediente = ExpedientePJN.objects.get(pk=expediente_pk, cuit_usuario=cuit)
    return descargar_pdfs_de_expediente(cuit, expediente)


@shared_task(name="pjn.encolar_polling_cambios")
def encolar_polling_pjn_task() -> int:
    """Encola un polling por cada sesión activa del PJN (Beat)."""
    return encolar_polling_pjn()


@shared_task(
    bind=True,
    name="pjn.polling_cambios_usuario",
    soft_time_limit=600,
    time_limit=660,
)
def polling_cambios_usuario_pjn_task(self, cuit: str) -> dict[str, int]:
    return ejecutar_polling_usuario_pjn(cuit)
