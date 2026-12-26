from __future__ import annotations

from django.core.management.base import BaseCommand

from foros.core.espejo import ORIGEN_SIPED_PRIVADO
from foros.core.espejo import espejar_expediente
from foros.siped.models import Expediente


class Command(BaseCommand):
    help = "Crea o actualiza las causas espejadas de los expedientes de SIPED."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--usuario",
            help="Limita el espejo a un usuario de intranet de SIPED.",
        )

    def handle(self, *args, **options) -> None:
        expedientes = Expediente.objects.filter(origen=ORIGEN_SIPED_PRIVADO)
        usuario = options.get("usuario")
        if usuario:
            expedientes = expedientes.filter(usuario_asignado=usuario)

        total = 0
        for expediente in expedientes.iterator():
            espejar_expediente(expediente)
            total += 1

        self.stdout.write(
            self.style.SUCCESS(f"Se espejaron {total} expedientes como causas."),
        )
