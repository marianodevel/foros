from __future__ import annotations

from django.db.models.signals import post_save
from django.dispatch import receiver

from .espejo import espejar_expediente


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
    if raw:
        return
    espejar_expediente(instance)
