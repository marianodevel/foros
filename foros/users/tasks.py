"""Tareas Celery para el ciclo de vida de usuarios."""

from celery import shared_task

from .services import purgar_clientes_expirados


@shared_task(name="users.purgar_clientes_expirados")
def purgar_clientes_expirados_task() -> int:
    """Elimina cuentas de tipo cliente cuyo tiempo de vida venció."""
    return purgar_clientes_expirados()
