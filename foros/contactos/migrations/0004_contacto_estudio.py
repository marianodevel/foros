import django.db.models.deletion
from django.db import migrations
from django.db import models


def poblar_estudio_contactos(apps, schema_editor):
    Estudio = apps.get_model("users", "Estudio")
    Contacto = apps.get_model("contactos", "Contacto")

    estudio_defecto, _ = Estudio.objects.get_or_create(
        slug="principal",
        defaults={"nombre": "Estudio Principal", "activo": True},
    )
    for contacto in Contacto.objects.select_related("creado_por").filter(
        estudio__isnull=True,
    ):
        contacto.estudio_id = (
            contacto.creado_por.estudio_id
            if contacto.creado_por_id
            else estudio_defecto.pk
        )
        contacto.save(update_fields=["estudio"])


class Migration(migrations.Migration):
    dependencies = [
        ("contactos", "0003_domicilio_electronico"),
        ("users", "0002_estudio_rolestudio_y_campos_usuario"),
    ]

    operations = [
        migrations.AddField(
            model_name="contacto",
            name="estudio",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="contactos",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.RunPython(poblar_estudio_contactos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="contacto",
            name="estudio",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="contactos",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="contacto",
            name="contacto_institucional_nombre_unico",
        ),
        migrations.AddConstraint(
            model_name="contacto",
            constraint=models.UniqueConstraint(
                condition=models.Q(("tipo__in", ("juzgado", "organismo", "tercero"))),
                fields=("estudio", "tipo", "nombre"),
                name="contacto_institucional_nombre_unico",
            ),
        ),
    ]
