import django.db.models.deletion
from django.db import migrations
from django.db import models

from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.permisos_catalogo import ROL_CLIENTE
from foros.users.permisos_catalogo import ROLES_PREDEFINIDOS
from foros.users.permisos_catalogo import PermisoEstudio
from foros.users.permisos_catalogo import normalizar_permisos


def actualizar_roles_cliente(apps, schema_editor):
    Estudio = apps.get_model("users", "Estudio")
    RolEstudio = apps.get_model("users", "RolEstudio")

    definicion_cliente = ROLES_PREDEFINIDOS[ROL_CLIENTE]
    permiso_autorizar = PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value

    for estudio in Estudio.objects.all():
        RolEstudio.objects.get_or_create(
            estudio=estudio,
            nombre=ROL_CLIENTE,
            defaults={
                "descripcion": str(definicion_cliente["descripcion"]),
                "es_administrador": False,
                "es_predefinido": True,
                "permisos": list(definicion_cliente["permisos"]),
            },
        )
        for nombre_rol in (ROL_ADMINISTRADOR, ROL_ABOGADO):
            rol = RolEstudio.objects.filter(
                estudio=estudio,
                nombre=nombre_rol,
                es_predefinido=True,
            ).first()
            if rol is None:
                continue
            permisos = set(rol.permisos or [])
            if permiso_autorizar not in permisos:
                permisos.add(permiso_autorizar)
                rol.permisos = normalizar_permisos(permisos)
                rol.save(update_fields=["permisos"])


class Migration(migrations.Migration):
    dependencies = [
        ("contactos", "0004_contacto_estudio"),
        ("users", "0002_estudio_rolestudio_y_campos_usuario"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("miembro", "Miembro del estudio"),
                    ("cliente", "Cliente"),
                ],
                db_index=True,
                default="miembro",
                max_length=20,
                verbose_name="tipo de usuario",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="contacto",
            field=models.OneToOneField(
                blank=True,
                limit_choices_to={"tipo": "cliente"},
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="usuario_portal",
                to="contactos.contacto",
                verbose_name="contacto cliente",
            ),
        ),
        migrations.RunPython(actualizar_roles_cliente, migrations.RunPython.noop),
    ]
