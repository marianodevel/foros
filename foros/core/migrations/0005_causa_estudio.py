import django.db.models.deletion
from django.db import migrations
from django.db import models


def poblar_estudio_causas(apps, schema_editor):
    Estudio = apps.get_model("users", "Estudio")
    Causa = apps.get_model("core", "Causa")

    estudio_defecto, _ = Estudio.objects.get_or_create(
        slug="principal",
        defaults={"nombre": "Estudio Principal", "activo": True},
    )
    for causa in Causa.objects.select_related("creado_por").filter(
        estudio__isnull=True,
    ):
        causa.estudio_id = (
            causa.creado_por.estudio_id
            if causa.creado_por_id
            else estudio_defecto.pk
        )
        causa.save(update_fields=["estudio"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_causa_inactiva_tablero"),
        ("users", "0002_estudio_rolestudio_y_campos_usuario"),
    ]

    operations = [
        migrations.AddField(
            model_name="causa",
            name="estudio",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="causas",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.RunPython(poblar_estudio_causas, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="causa",
            name="estudio",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="causas",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="causa",
            name="causa_unica_por_sistema",
        ),
        migrations.AddConstraint(
            model_name="causa",
            constraint=models.UniqueConstraint(
                condition=models.Q(("sistema__isnull", False)),
                fields=("estudio", "sistema", "referencia_externa"),
                name="causa_unica_por_sistema",
            ),
        ),
    ]
