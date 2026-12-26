from datetime import timedelta

from django.db import migrations
from django.db import models
from django.utils import timezone


def poblar_expiracion_clientes(apps, schema_editor):
    User = apps.get_model("users", "User")
    limite = timezone.now() + timedelta(hours=24)
    User.objects.filter(tipo="cliente", expira_en__isnull=True).update(
        expira_en=limite,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0003_usuario_cliente"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="expira_en",
            field=models.DateTimeField(
                blank=True,
                db_index=True,
                null=True,
                verbose_name="expira el",
            ),
        ),
        migrations.RunPython(poblar_expiracion_clientes, migrations.RunPython.noop),
    ]
