import django.db.models.deletion
from django.db import migrations
from django.db import models

from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR
from foros.users.permisos_catalogo import ROLES_PREDEFINIDOS


def poblar_estudio_y_roles(apps, schema_editor):
    Estudio = apps.get_model("users", "Estudio")
    RolEstudio = apps.get_model("users", "RolEstudio")
    User = apps.get_model("users", "User")

    estudio, _ = Estudio.objects.get_or_create(
        slug="principal",
        defaults={"nombre": "Estudio Principal", "activo": True},
    )

    roles = {}
    for nombre, definicion in ROLES_PREDEFINIDOS.items():
        rol, _ = RolEstudio.objects.get_or_create(
            estudio=estudio,
            nombre=nombre,
            defaults={
                "descripcion": str(definicion["descripcion"]),
                "es_administrador": bool(definicion["es_administrador"]),
                "es_predefinido": True,
                "permisos": list(definicion["permisos"]),
            },
        )
        roles[nombre] = rol

    usuarios = list(User.objects.all().order_by("pk"))
    hay_admin_activo = False
    for usuario in usuarios:
        if usuario.estudio_id is None:
            usuario.estudio = estudio
        if usuario.rol_id is None:
            usuario.rol = (
                roles[ROL_ADMINISTRADOR]
                if usuario.is_superuser
                else roles[ROL_ABOGADO]
            )
        if usuario.is_active and (
            usuario.is_superuser or usuario.rol_id == roles[ROL_ADMINISTRADOR].pk
        ):
            hay_admin_activo = True
        usuario.save(update_fields=["estudio", "rol"])

    if usuarios and not hay_admin_activo:
        primero = next((u for u in usuarios if u.is_active), usuarios[0])
        primero.rol = roles[ROL_ADMINISTRADOR]
        primero.save(update_fields=["rol"])


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Estudio",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("nombre", models.CharField(max_length=150, verbose_name="nombre")),
                (
                    "slug",
                    models.SlugField(max_length=100, unique=True, verbose_name="slug"),
                ),
                ("activo", models.BooleanField(default=True, verbose_name="activo")),
                (
                    "creado",
                    models.DateTimeField(auto_now_add=True, verbose_name="creado"),
                ),
                (
                    "actualizado",
                    models.DateTimeField(auto_now=True, verbose_name="actualizado"),
                ),
            ],
            options={
                "verbose_name": "estudio",
                "verbose_name_plural": "estudios",
                "ordering": ["nombre"],
            },
        ),
        migrations.CreateModel(
            name="RolEstudio",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("nombre", models.CharField(max_length=100, verbose_name="nombre")),
                (
                    "descripcion",
                    models.CharField(
                        blank=True,
                        max_length=255,
                        verbose_name="descripción",
                    ),
                ),
                (
                    "es_administrador",
                    models.BooleanField(
                        default=False,
                        verbose_name="es administrador",
                    ),
                ),
                (
                    "es_predefinido",
                    models.BooleanField(
                        default=False,
                        verbose_name="es predefinido",
                    ),
                ),
                (
                    "permisos",
                    models.JSONField(
                        blank=True,
                        default=list,
                        verbose_name="permisos",
                    ),
                ),
                (
                    "estudio",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="roles",
                        to="users.estudio",
                        verbose_name="estudio",
                    ),
                ),
            ],
            options={
                "verbose_name": "rol de estudio",
                "verbose_name_plural": "roles de estudio",
                "ordering": ["estudio", "-es_administrador", "nombre"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("estudio", "nombre"),
                        name="rol_estudio_nombre_unico",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="user",
            name="estudio",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="usuarios",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="rol",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="usuarios",
                to="users.rolestudio",
                verbose_name="rol",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="permisos_extra",
            field=models.JSONField(
                blank=True,
                default=list,
                verbose_name="permisos adicionales",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="permisos_denegados",
            field=models.JSONField(
                blank=True,
                default=list,
                verbose_name="permisos denegados",
            ),
        ),
        migrations.RunPython(poblar_estudio_y_roles, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="estudio",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="usuarios",
                to="users.estudio",
                verbose_name="estudio",
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="rol",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="usuarios",
                to="users.rolestudio",
                verbose_name="rol",
            ),
        ),
    ]
