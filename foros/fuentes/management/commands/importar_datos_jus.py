from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand
from django.core.management.base import CommandError

from foros.fuentes.adapters import datos_jus


class Command(BaseCommand):
    help = (
        "Importa la Base SAIJ de Normativa Provincial (datos.jus.gob.ar) "
        "desde CSV o ZIP de forma idempotente."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "ruta",
            type=str,
            help="Ruta al archivo CSV o ZIP de normativa provincial.",
        )
        parser.add_argument(
            "--provincia",
            type=str,
            default="",
            help="Si se indica, importa solo las normas de esa provincia.",
        )

    def handle(self, *args, **options) -> None:
        ruta = Path(options["ruta"])
        if not ruta.is_file():
            msg = f"No existe el archivo: {ruta}"
            raise CommandError(msg)
        provincia = (options.get("provincia") or "").strip() or None
        try:
            total = datos_jus.importar(ruta, provincia=provincia)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(f"Normas provinciales procesadas: {total}"),
        )
