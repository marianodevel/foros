"""Importa columnas y celdas iniciales desde un archivo Excel (.xlsx) al tablero."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.db import transaction

from foros.core.constants import ColorTablero
from foros.core.models import Causa
from foros.core.models import CeldaTablero

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _norm(s: str) -> list[str]:
    ascii_s = (
        unicodedata.normalize("NFKD", s or "")
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    return re.findall(r"[a-z0-9]+", ascii_s)


def _leer_columnas_xlsx(ruta: Path) -> dict[str, list[tuple[int, str]]]:
    with zipfile.ZipFile(ruta) as z:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            strings = ["".join(si.itertext()) for si in root]

        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        cols: dict[str, list[tuple[int, str]]] = {}
        for row in sheet.findall(".//s:row", NS):
            r_idx = int(row.get("r", "0"))
            for c in row.findall("s:c", NS):
                ref = c.get("r", "")
                m = re.match(r"([A-Z]+)", ref)
                if not m:
                    continue
                col_let = m.group(1)
                t = c.get("t")
                v = c.find("s:v", NS)
                if v is None or v.text is None:
                    continue
                val = strings[int(v.text)] if t == "s" else v.text
                val = val.strip()
                if val:
                    cols.setdefault(col_let, []).append((r_idx, val))
    return cols


def _buscar_causa_existente(header: str, causas_cache: list[tuple[Causa, set[str]]]) -> Causa | None:
    # 1. Buscar por número de expediente explícito (ej. 31508/2025)
    numeros = re.findall(r"\b\d+/\d{4}\b", header)
    for num in numeros:
        matches_num = [c for c, _ in causas_cache if c.numero == num]
        if len(matches_num) == 1:
            return matches_num[0]

    # 2. Buscar por coincidencia única de tokens (> 2 caracteres)
    tokens = [t for t in _norm(header) if len(t) > 2]
    if not tokens:
        return None
    matches_tok = [c for c, c_toks in causas_cache if all(t in c_toks for t in tokens)]
    if len(matches_tok) == 1:
        return matches_tok[0]
    return None


class Command(BaseCommand):
    help = "Importa celdas iniciales al tablero mapeando a causas existentes."

    def add_arguments(self, parser) -> None:
        parser.add_argument("archivo", type=str, help="Ruta al archivo .xlsx")

    def handle(self, *args, **options) -> None:
        ruta = Path(options["archivo"])
        if not ruta.exists():
            raise CommandError(f"No se encontró el archivo: {ruta}")

        cols = _leer_columnas_xlsx(ruta)
        causas_cache = [
            (c, set(_norm(f"{c.caratula} {c.numero}")))
            for c in Causa.objects.all()
        ]
        columnas_mapeadas = 0
        columnas_sin_match = 0
        celdas_creadas = 0

        with transaction.atomic():
            for col_let, items in cols.items():
                items.sort(key=lambda x: x[0])
                header = next((val for r, val in items if r == 1), f"Causa {col_let}")
                causa = _buscar_causa_existente(header, causas_cache)
                if causa is None:
                    columnas_sin_match += 1
                    continue

                columnas_mapeadas += 1
                for orden, (r_idx, texto) in enumerate(items, start=1):
                    if r_idx == 1:
                        continue
                    titulo = texto[:255]
                    if not CeldaTablero.objects.filter(
                        causa=causa,
                        titulo=titulo,
                    ).exists():
                        CeldaTablero.objects.create(
                            causa=causa,
                            titulo=titulo,
                            descripcion=texto,
                            color=ColorTablero.ROJO,
                            orden=orden,
                        )
                        celdas_creadas += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Importación completa: {columnas_mapeadas} columnas mapeadas, "
                f"{celdas_creadas} celdas nuevas, "
                f"{columnas_sin_match} columnas pendientes de mapeo.",
            ),
        )
