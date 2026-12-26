"""Limpia contactos y secretarías mal scrapeados en la base de datos."""

from __future__ import annotations

from django.db import migrations


def limpiar_contactos_escrapeados(apps, schema_editor) -> None:
    Contacto = apps.get_model("contactos", "Contacto")
    Secretaria = apps.get_model("contactos", "Secretaria")
    CausaContacto = apps.get_model("core", "CausaContacto")
    User = apps.get_model("users", "User")

    ids_con_usuario = set(
        User.objects.filter(contacto__isnull=False).values_list(
            "contacto_id",
            flat=True,
        ),
    )

    # A) Secretarías huérfanas de juzgados sin causas ni autoría manual.
    ids_secretarias = list(
        Secretaria.objects.filter(
            causas__isnull=True,
            juzgado__causas_juzgado__isnull=True,
            juzgado__creado_por__isnull=True,
        )
        .values_list("pk", flat=True)
        .distinct(),
    )
    if ids_secretarias:
        Secretaria.objects.filter(pk__in=ids_secretarias).delete()

    # B) Juzgados/secretarías sin causas, vínculos ni citas.
    ids_juzgados = list(
        Contacto.objects.filter(
            tipo="juzgado",
            creado_por__isnull=True,
            causas_juzgado__isnull=True,
            vinculos_causa__isnull=True,
            citas__isnull=True,
        )
        .exclude(pk__in=ids_con_usuario)
        .values_list("pk", flat=True)
        .distinct(),
    )
    if ids_juzgados:
        Contacto.objects.filter(pk__in=ids_juzgados).delete()

    # C) Contactos importados por el antiguo scraper de partes sin datos manuales.
    ids_partes = list(
        Contacto.objects.filter(
            creado_por__isnull=True,
            notas="",
            causas_juzgado__isnull=True,
            causas_organismo__isnull=True,
            citas__isnull=True,
        )
        .exclude(tipo="juzgado")
        .exclude(pk__in=ids_con_usuario)
        .exclude(vinculos_causa__autorizado_portal=True)
        .values_list("pk", flat=True)
        .distinct(),
    )
    if ids_partes:
        CausaContacto.objects.filter(contacto_id__in=ids_partes).delete()
        Contacto.objects.filter(pk__in=ids_partes).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("contactos", "0004_contacto_estudio"),
        ("core", "0008_eliminar_causas_siped_no_privadas"),
        ("agenda", "0002_cita_estudio"),
        ("users", "0004_user_expira_en"),
    ]

    operations = [
        migrations.RunPython(
            limpiar_contactos_escrapeados,
            migrations.RunPython.noop,
        ),
    ]
