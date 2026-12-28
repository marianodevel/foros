from __future__ import annotations

from django.db.models.signals import post_delete
from django.db.models.signals import post_save
from django.dispatch import receiver

from .espejo import espejar_expedientes_de_cuenta
from .funciones import invalidar_cache_funciones
from .models import CuentaExterna
from .models import EstadoFuncionEstudio
from .models import EstadoFuncionGlobal


@receiver(
    post_save,
    sender=CuentaExterna,
    dispatch_uid="core.espejar_expedientes_de_cuenta",
)
def espejar_expedientes_al_guardar_cuenta(
    sender,
    instance,
    *,
    raw: bool = False,
    **kwargs,
) -> None:
    if raw:
        return
    espejar_expedientes_de_cuenta(instance)


@receiver(
    [post_save, post_delete],
    sender=EstadoFuncionGlobal,
    dispatch_uid="core.invalidar_cache_funcion_global",
)
def invalidar_cache_al_cambiar_funcion_global(sender, instance, **kwargs) -> None:
    invalidar_cache_funciones()


@receiver(
    [post_save, post_delete],
    sender=EstadoFuncionEstudio,
    dispatch_uid="core.invalidar_cache_funcion_estudio",
)
def invalidar_cache_al_cambiar_funcion_estudio(sender, instance, **kwargs) -> None:
    invalidar_cache_funciones(instance.estudio_id)
