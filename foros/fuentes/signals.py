"""Señales desacopladas para limpiar citas cuando se elimina un objeto citable."""

from __future__ import annotations

from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_delete

from .models import Cita
from .permisos import modelos_citables


def _limpiar_citas_de_objeto_eliminado(sender, instance, **kwargs) -> None:
    etiqueta = f"{sender._meta.app_label}.{sender._meta.model_name}".lower()  # noqa: SLF001
    if etiqueta not in modelos_citables():
        return
    ct = ContentType.objects.get_for_model(sender)
    Cita.objects.filter(content_type=ct, object_id=str(instance.pk)).delete()


def conectar_senales() -> None:
    post_delete.connect(
        _limpiar_citas_de_objeto_eliminado,
        dispatch_uid="fuentes.limpiar_citas_objeto_eliminado",
    )
