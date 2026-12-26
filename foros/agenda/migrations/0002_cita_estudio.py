import django.db.models.deletion
from django.db import migrations
from django.db import models


def poblar_estudio_citas(apps, schema_editor):
    Estudio = apps.get_model("users", "Estudio")
    Cita = apps.get_model("agenda", "Cita")

    estudio_defecto, _ = Estudio.objects.get_or_create(
        slug="principal",
        defaults={"nombre": "Estudio Principal", "activo": True},
    )
    for cita in Cita.objects.select_related("creado_por").filter(estudio__isnull=True):
        cita.estudio_id = (
            cita.creado_por.estudio_id if cita.creado_por_id else estudio_defecto.pk
        )
        cita.save(update_fields=["estudio"])


class Migration(migrations.Migration):
    dependencies = [
        ("agenda", "0001_initial"),
        ("users", "0002_estudio_rolestudio_y_campos_usuario"),
    ]

    operations = [
        migrations.AddField(
            model_name="cita",
            name="estudio",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="citas",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.RunPython(poblar_estudio_citas, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="cita",
            name="estudio",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="citas",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
    ]
