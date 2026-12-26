"""Tareas Celery para la integración con PJN (SCW)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from typing import Any

from celery import shared_task

from .models import ExpedientePJN
from .polling import ejecutar_polling_usuario_pjn
from .polling import encolar_polling_pjn
from .services import descargar_pdfs_de_expediente
from .services import ejecutar_sincronizacion_documentos_pjn
from .services import ejecutar_sincronizacion_individual_pjn
from .services import sincronizar_actuaciones_expediente
from .services import sincronizar_expedientes_pjn
from .services import sincronizar_todas_las_actuaciones

if TYPE_CHECKING:
    from collections.abc import Callable


def _notificador_progreso(tarea) -> Callable[[str], None]:
    def _notificar(mensaje: str) -> None:
        if getattr(tarea.request, "id", None):
            tarea.update_state(state="PROGRESS", meta={"mensaje": mensaje})

    return _notificar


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
    notificar = _notificador_progreso(self)
    if not expediente.actuaciones.exists():
        notificar(f"{expediente.clave}: actualizando actuaciones...")
        sincronizar_actuaciones_expediente(cuit, expediente)
    return descargar_pdfs_de_expediente(
        cuit,
        expediente,
        consolidar=True,
        al_progresar=notificar,
    )


@shared_task(
    bind=True,
    name="pjn.descargar_documentos_todos",
    soft_time_limit=3600,
    time_limit=3660,
)
def descargar_documentos_todos_pjn_task(self, cuit: str) -> str:
    return ejecutar_sincronizacion_documentos_pjn(
        cuit,
        sincronizar_actuaciones=True,
        al_progresar=_notificador_progreso(self),
    )


@shared_task(
    bind=True,
    name="pjn.sincronizacion_individual",
    soft_time_limit=1800,
    time_limit=1860,
)
def sincronizacion_individual_pjn_task(
    self,
    cuit: str,
    expediente_pk: int,
) -> str:
    return ejecutar_sincronizacion_individual_pjn(
        cuit,
        expediente_pk,
        al_progresar=_notificador_progreso(self),
    )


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
