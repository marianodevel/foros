"""Comprime los PDF de SIPED que ya están almacenados."""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand

from foros.siped.models import DocumentoAdjunto
from foros.siped.pdf import comprimir_pdf


class Command(BaseCommand):
    help = "Comprime con Ghostscript los PDF de SIPED ya almacenados."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Calcula el ahorro sin modificar los archivos.",
        )

    def handle(self, *args, **options) -> None:
        dry_run = options["dry_run"]
        documentos = DocumentoAdjunto.objects.exclude(archivo="")
        self.stdout.write(f"Documentos a procesar: {documentos.count()}")

        procesados = 0
        omitidos = 0
        bytes_antes = 0
        bytes_despues = 0

        for documento in documentos.iterator():
            archivo = documento.archivo
            try:
                with archivo.open("rb") as origen:
                    original = origen.read()
                comprimido = comprimir_pdf(original)
            except Exception as error:  # noqa: BLE001 - se omite el archivo y sigue
                omitidos += 1
                self.stderr.write(f"{archivo.name}: {error}")
                continue

            if len(comprimido) >= len(original):
                omitidos += 1
                continue

            bytes_antes += len(original)
            bytes_despues += len(comprimido)
            procesados += 1

            if not dry_run:
                # Se escribe a un temporal y se reemplaza de forma atómica:
                # si el comando se corta, el PDF original sigue intacto.
                destino = Path(archivo.path)
                temporal = destino.with_name(f"{destino.name}.tmp")
                temporal.write_bytes(comprimido)
                temporal.replace(destino)

            if procesados % 100 == 0:
                self.stdout.write(f"Procesados: {procesados}")

        if dry_run:
            self.stdout.write(
                self.style.WARNING("Dry run: no se modificó ningún archivo."),
            )

        ahorro = bytes_antes - bytes_despues
        self.stdout.write(
            self.style.SUCCESS(
                f"Comprimidos: {procesados}. Omitidos: {omitidos}. "
                f"Ahorro: {ahorro / 1_048_576:.1f} MB.",
            ),
        )
