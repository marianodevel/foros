from __future__ import annotations

from django.db.models.signals import post_save
from django.dispatch import receiver

from .espejo import ORIGEN_SIPED_PRIVADO
from .espejo import espejar_expediente
from .espejo import espejar_expedientes_de_cuenta
from .models import CuentaExterna


@receiver(
    post_save,
    sender="siped.Expediente",
    dispatch_uid="core.espejar_expediente",
)
def espejar_expediente_al_guardar(
    sender,
    instance,
    *,
    raw: bool = False,
    **kwargs,
) -> None:
    if raw or instance.origen != ORIGEN_SIPED_PRIVADO:
        return
    espejar_expediente(instance)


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
