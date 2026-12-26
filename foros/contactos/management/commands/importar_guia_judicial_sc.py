"""Importa dependencias judiciales desde la Guía Judicial de Santa Cruz."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.core.management.base import CommandError

from foros.contactos.guia_judicial import agrupar_dependencias
from foros.contactos.guia_judicial import importar_dependencias_guia
from foros.contactos.guia_judicial import obtener_agentes_guia
from foros.users.models import Estudio


class Command(BaseCommand):
    help = "Scrapea e importa dependencias de la Guía Judicial de Santa Cruz."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--localidad",
            default="",
            help="Filtra la importación por localidad (ej. 'Río Gallegos').",
        )
        parser.add_argument(
            "--estudio",
            default="",
            help="Slug del estudio destino (por defecto, todos los estudios activos).",
        )
        parser.add_argument(
            "--incluir-administrativas",
            action="store_true",
            help="Incluye áreas administrativas internas del TSJ.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Muestra el resumen agrupado sin escribir en la base de datos.",
        )

    def handle(self, *args, **options) -> None:
        slug = options["estudio"].strip()
        if slug:
            estudio = Estudio.objects.filter(slug=slug).first()
            if estudio is None:
                msg = f"No existe un estudio con slug '{slug}'."
                raise CommandError(msg)
            estudios = [estudio]
        else:
            estudios = list(Estudio.objects.filter(activo=True).order_by("pk"))
            if not estudios:
                estudios = [Estudio.obtener_por_defecto()]

        agentes = obtener_agentes_guia(localidad=options["localidad"].strip())
        dependencias = agrupar_dependencias(
            agentes,
            incluir_administrativas=options["incluir_administrativas"],
        )

        self.stdout.write(
            f"Agentes descargados: {len(agentes)} | "
            f"Dependencias agrupadas: {len(dependencias)}",
        )
        if options["dry_run"]:
            for dep in dependencias:
                self.stdout.write(
                    f"  [{dep.tipo}] {dep.nombre} ({dep.localidad}) "
                    f"| secs={len(dep.secretarias)} "
                    f"| tels={len(dep.telefonos)} | emails={len(dep.emails)}",
                )
            self.stdout.write(self.style.WARNING("Modo dry-run: no se guardó nada."))
            return

        for estudio in estudios:
            resumen = importar_dependencias_guia(dependencias, estudio=estudio)
            self.stdout.write(
                self.style.SUCCESS(
                    f"[{estudio.slug}] creados: {resumen['creados']}, "
                    f"actualizados: {resumen['actualizados']}, "
                    f"secretarías nuevas: {resumen['secretarias']}, "
                    f"domicilios nuevos: {resumen['domicilios']}, "
                    f"medios nuevos: {resumen['medios']}.",
                ),
            )
