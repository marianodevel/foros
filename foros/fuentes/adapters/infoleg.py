"""Importa la base de normativa nacional (CSV o ZIP) de datos.jus.gob.ar."""

from __future__ import annotations

import csv
import io
import zipfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from foros.fuentes.models import Documento

COLUMNAS = {
    "id_norma",
    "tipo_norma",
    "numero_norma",
    "titulo_resumido",
    "texto_resumido",
}
CAMPOS = ["tipo", "titulo", "resumen", "organismo", "fecha", "url", "actualizado"]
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


def _documento(fila: dict[str, str | None], id_norma: str) -> Documento:
    tipo_norma = (fila.get("tipo_norma") or "").strip()
    numero_norma = (fila.get("numero_norma") or "").strip()
    encabezado = f"{tipo_norma} {numero_norma}".strip()
    partes = (
        encabezado,
        (fila.get("titulo_resumido") or "").strip(),
        (fila.get("titulo_sumario") or "").strip(),
    )
    titulo = " - ".join(p for p in partes if p)
    return Documento(
        fuente="infoleg",
        id_externo=id_norma[:200],
        tipo=tipo_norma[:100],
        titulo=titulo,
        resumen=fila.get("texto_resumido") or "",
        organismo=fila.get("organismo_origen") or "",
        fecha=_fecha(fila.get("fecha_sancion")) or _fecha(fila.get("fecha_boletin")),
        url=(fila.get("texto_actualizado") or fila.get("texto_original") or "")[:1000],
    )


def _guardar(lote: dict[str, Documento]) -> None:
    Documento.objects.bulk_create(
        list(lote.values()),
        update_conflicts=True,
        unique_fields=["fuente", "id_externo"],
        update_fields=CAMPOS,
    )


def importar(ruta: str | Path) -> int:
    """Idempotente: reimportar actualiza los registros existentes sin duplicarlos."""
    csv.field_size_limit(10_000_000)
    total = 0
    lote: dict[str, Documento] = {}
    with _abrir(ruta) as f:
        lector = csv.DictReader(f)
        faltan = COLUMNAS - set(lector.fieldnames or [])
        if faltan:
            msg = f"El CSV no tiene las columnas: {sorted(faltan)}"
            raise ValueError(msg)
        for fila in lector:
            id_norma = (fila.get("id_norma") or "").strip()
            if not id_norma:
                continue
            # El dict evita repetidos dentro del mismo lote.
            lote[id_norma] = _documento(fila, id_norma)
            if len(lote) >= LOTE:
                _guardar(lote)
                total += len(lote)
                lote = {}
    if lote:
        _guardar(lote)
        total += len(lote)
    return total
