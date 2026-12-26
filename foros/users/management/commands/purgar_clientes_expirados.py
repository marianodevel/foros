"""Comando de management para eliminar cuentas cliente expiradas."""

from django.core.management.base import BaseCommand

from foros.users.services import purgar_clientes_expirados


class Command(BaseCommand):
    help = "Elimina las cuentas de tipo cliente cuyo tiempo máximo de vida venció."

    def handle(self, *args, **options) -> None:
        eliminados = purgar_clientes_expirados()
        self.stdout.write(
            self.style.SUCCESS(
                f"Cuentas cliente expiradas eliminadas: {eliminados}",
            ),
        )
