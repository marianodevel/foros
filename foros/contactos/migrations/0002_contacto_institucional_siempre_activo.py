from django.db import migrations
from django.db import models


def activar_institucionales(apps, schema_editor) -> None:
    """Los contactos institucionales no admiten baja lógica."""
    Contacto = apps.get_model("contactos", "Contacto")
    Contacto.objects.filter(
        tipo__in=("juzgado", "organismo", "tercero"),
    ).update(activo=True)


class Migration(migrations.Migration):

    dependencies = [
        ("contactos", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            activar_institucionales,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name="contacto",
            constraint=models.CheckConstraint(
                condition=models.Q(activo=True)
                | ~models.Q(tipo__in=("juzgado", "organismo", "tercero")),
                name="contacto_institucional_siempre_activo",
            ),
        ),
    ]
