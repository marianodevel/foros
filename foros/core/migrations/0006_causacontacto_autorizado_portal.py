import django.db.models.deletion
from django.conf import settings
from django.db import migrations
from django.db import models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0005_causa_estudio"),
        ("users", "0003_usuario_cliente"),
    ]

    operations = [
        migrations.AddField(
            model_name="causacontacto",
            name="autorizado_portal",
            field=models.BooleanField(
                db_index=True,
                default=False,
                verbose_name="autorizado para ver la causa",
            ),
        ),
        migrations.AddField(
            model_name="causacontacto",
            name="autorizado_por",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
                verbose_name="autorizado por",
            ),
        ),
        migrations.AddField(
            model_name="causacontacto",
            name="autorizado_en",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="autorizado el",
            ),
        ),
    ]
