"""Importa la Base SAIJ de Normativa Provincial (CSV o ZIP) de datos.jus.gob.ar.

Dataset público bajo licencia CC BY 4.0 (ver ``foros/fuentes/docs/datos_jus.md``).
"""

from __future__ import annotations

import csv
import io
import zipfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from foros.fuentes.models import Documento

COLUMNAS = {
    "provincia_nombre",
    "tipo_norma",
    "numero_norma",
    "texto_actualizado",
}
CAMPOS = [
    "tipo",
    "titulo",
    "resumen",
    "organismo",
    "fecha",
    "url",
    "datos",
    "actualizado",
]
LOTE = 2000


@contextmanager
def _abrir(ruta: str | Path):
    path = Path(ruta)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            nombre = next(
                (n for n in z.namelist() if n.lower().endswith(".csv")),
                None,
            )
            if nombre is None:
                msg = "El ZIP no contiene ningún archivo CSV."
                raise ValueError(msg)
            with z.open(nombre) as f:
                yield io.TextIOWrapper(f, encoding="utf-8-sig", newline="")
    else:
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield f


def _fecha(valor: str | None) -> date | None:
    try:
        return date.fromisoformat((valor or "").strip())
    except ValueError:
        return None


def _extraer_id(texto_actualizado: str) -> str:
    limpio = texto_actualizado.strip().rstrip("/")
    if not limpio:
        return ""
    return limpio.rsplit("/", 1)[-1].strip()


def _normalizar_url(texto_actualizado: str) -> str:
    limpio = texto_actualizado.strip()
    if not limpio:
        return ""
    if limpio.startswith(("http://", "https://")):
        return limpio[:1000]
    return f"https://{limpio}"[:1000]


def _titulo(fila: dict[str, str | None]) -> str:
    tipo = (fila.get("tipo_norma") or "").strip()
    numero = (fila.get("numero_norma") or "").strip()
    nombre = (fila.get("nombre_norma") or "").strip()
    resumido = (fila.get("titulo_resumido") or "").strip()
    provincia = (fila.get("provincia_nombre") or "").strip()

    encabezado = tipo if numero in ("", "0") else f"{tipo} {numero}".strip()
    secundario = nombre or resumido
    partes: list[str] = []
    vistos: set[str] = set()
    for parte in (encabezado, secundario, provincia):
        clave = parte.lower()
        if parte and clave not in vistos:
            partes.append(parte)
            vistos.add(clave)
    return " - ".join(partes)


def _resumen(fila: dict[str, str | None]) -> str:
    nombre = (fila.get("nombre_norma") or "").strip().lower()
    sumario = (fila.get("titulo_sumario") or "").strip()
    resumido = (fila.get("titulo_resumido") or "").strip()
    partes: list[str] = []
    if resumido and resumido.lower() != nombre:
        partes.append(resumido)
    if sumario and sumario.lower() not in {p.lower() for p in partes}:
        partes.append(sumario)
    return " - ".join(partes)


def _documento(fila: dict[str, str | None], id_externo: str) -> Documento:
    tipo = (fila.get("tipo_norma") or "").strip()
    provincia = (fila.get("provincia_nombre") or "").strip()
    texto_actualizado = fila.get("texto_actualizado") or ""
    return Documento(
        fuente="datos_jus",
        id_externo=id_externo[:200],
        tipo=tipo[:100],
        titulo=_titulo(fila),
        resumen=_resumen(fila),
        organismo=provincia,
        fecha=_fecha(fila.get("fecha")) or _fecha(fila.get("fecha_publicacion")),
        url=_normalizar_url(texto_actualizado),
        datos={
            "provincia_id": (fila.get("provincia_id") or "").strip(),
            "provincia_nombre": provincia,
            "numero_norma": (fila.get("numero_norma") or "").strip(),
            "estado_vigencia": (fila.get("estado_vigencia") or "").strip(),
            "informacion_digesto": (fila.get("informacion_digesto") or "").strip(),
        },
    )


def _guardar(lote: dict[str, Documento]) -> None:
    Documento.objects.bulk_create(
        list(lote.values()),
        update_conflicts=True,
        unique_fields=["fuente", "id_externo"],
        update_fields=CAMPOS,
    )


def importar(ruta: str | Path, *, provincia: str | None = None) -> int:
    """Idempotente: reimportar actualiza los registros existentes sin duplicarlos."""
    csv.field_size_limit(10_000_000)
    filtro_provincia = (provincia or "").strip().lower()
    total = 0
    lote: dict[str, Documento] = {}
    with _abrir(ruta) as f:
        lector = csv.DictReader(f)
        faltan = COLUMNAS - set(lector.fieldnames or [])
        if faltan:
            msg = f"El CSV no tiene las columnas: {sorted(faltan)}"
            raise ValueError(msg)
        for fila in lector:
            if (
                filtro_provincia
                and (fila.get("provincia_nombre") or "").strip().lower()
                != filtro_provincia
            ):
                continue
            id_externo = _extraer_id(fila.get("texto_actualizado") or "")
            if not id_externo:
                continue
            lote[id_externo] = _documento(fila, id_externo)
            if len(lote) >= LOTE:
                _guardar(lote)
                total += len(lote)
                lote = {}
    if lote:
        _guardar(lote)
        total += len(lote)
    return total
