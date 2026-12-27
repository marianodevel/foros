from __future__ import annotations

import tempfile

import requests
from celery import shared_task
from django.conf import settings

from .adapters import datos_jus
from .adapters import infoleg


@shared_task(
    name="fuentes.actualizar_infoleg",
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    max_retries=3,
)
def actualizar_infoleg() -> int:
    """Descarga el ZIP de settings.INFOLEG_ZIP_URL y lo importa."""
    url = getattr(settings, "INFOLEG_ZIP_URL", "").strip()
    if not url:
        msg = "Falta configurar INFOLEG_ZIP_URL."
        raise ValueError(msg)
    with tempfile.NamedTemporaryFile(suffix=".zip") as tmp:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            for bloque in r.iter_content(1024 * 1024):
                tmp.write(bloque)
        tmp.flush()
        return infoleg.importar(tmp.name)


@shared_task(
    name="fuentes.actualizar_datos_jus",
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    max_retries=3,
)
def actualizar_datos_jus() -> int:
    """Descarga el CSV de settings.DATOS_JUS_CSV_URL y lo importa."""
    url = getattr(settings, "DATOS_JUS_CSV_URL", "").strip()
    if not url:
        msg = "Falta configurar DATOS_JUS_CSV_URL."
        raise ValueError(msg)
    with tempfile.NamedTemporaryFile(suffix=".csv") as tmp:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            for bloque in r.iter_content(1024 * 1024):
                tmp.write(bloque)
        tmp.flush()
        return datos_jus.importar(tmp.name)
