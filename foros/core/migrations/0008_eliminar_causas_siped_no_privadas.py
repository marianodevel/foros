"""Elimina causas espejadas por error desde expedientes SIPED no privados."""

from __future__ import annotations

from django.db import migrations

TAMANO_LOTE = 1000


def eliminar_causas_siped_no_privadas(apps, schema_editor) -> None:
    Causa = apps.get_model("core", "Causa")
    Expediente = apps.get_model("siped", "Expediente")
    SistemaExterno = apps.get_model("core", "SistemaExterno")

    sistema = SistemaExterno.objects.filter(codigo="siped").first()
    if sistema is None:
        return

    referencias = [
        str(pk)
        for pk in Expediente.objects.exclude(origen="PRIVADO").values_list(
            "pk",
            flat=True,
        )
    ]
    for inicio in range(0, len(referencias), TAMANO_LOTE):
        lote = referencias[inicio : inicio + TAMANO_LOTE]
        ids_borrar = list(
            Causa.objects.filter(
                sistema=sistema,
                referencia_externa__in=lote,
                notas="",
                celdas_tablero__isnull=True,
                eventos__isnull=True,
                contactos__isnull=True,
            )
            .values_list("pk", flat=True)
            .distinct(),
        )
        if ids_borrar:
            Causa.objects.filter(pk__in=ids_borrar).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_roles_contacto_base"),
    ]

    operations = [
        migrations.RunPython(
            eliminar_causas_siped_no_privadas,
            migrations.RunPython.noop,
        ),
    ]
