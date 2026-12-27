from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand
from django.core.management.base import CommandError

from foros.fuentes.adapters import infoleg


class Command(BaseCommand):
    help = "Importa la base InfoLEG desde un archivo CSV o ZIP de forma idempotente."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "ruta",
            type=str,
            help="Ruta al archivo CSV o ZIP de InfoLEG.",
        )

    def handle(self, *args, **options) -> None:
        ruta = Path(options["ruta"])
        if not ruta.is_file():
            msg = f"No existe el archivo: {ruta}"
            raise CommandError(msg)
        try:
            total = infoleg.importar(ruta)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Normas procesadas: {total}"))
