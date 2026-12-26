from django.db import migrations

ROLES_BASE = (
    ("Cliente", "cliente"),
    ("Contraparte", "contraparte"),
    ("Abogado", "abogado"),
    ("Juzgado", "juzgado"),
    ("Organismo", "organismo"),
    ("Perito", "perito"),
    ("Tercero / externo", "tercero"),
)

ROLES_ESCRAPEADOS = (
    "ACTOR/A",
    "DEMANDADA/O",
    "Fiscalia",
    "Otros",
    "Defensoría ante Camara",
    "Apoderado - Demandada",
)


def limpiar_y_poblar_roles_contacto(apps, schema_editor):
    RolContacto = apps.get_model("core", "RolContacto")
    CausaContacto = apps.get_model("core", "CausaContacto")

    roles_por_tipo = {}
    for nombre, tipo in ROLES_BASE:
        rol, creado = RolContacto.objects.get_or_create(
            nombre=nombre,
            defaults={"tipo_contacto": tipo},
        )
        if not creado and rol.tipo_contacto != tipo:
            rol.tipo_contacto = tipo
            rol.save(update_fields=["tipo_contacto"])
        roles_por_tipo[tipo] = rol

    rol_fallback = roles_por_tipo["tercero"]
    vinculos = list(
        CausaContacto.objects.select_related("contacto", "rol").filter(
            rol__nombre__in=ROLES_ESCRAPEADOS,
        ),
    )
    for vinculo in vinculos:
        rol_destino = roles_por_tipo.get(vinculo.contacto.tipo, rol_fallback)
        ya_existe = (
            CausaContacto.objects.filter(
                causa_id=vinculo.causa_id,
                contacto_id=vinculo.contacto_id,
                rol_id=rol_destino.pk,
            )
            .exclude(pk=vinculo.pk)
            .exists()
        )
        if ya_existe:
            vinculo.delete()
        else:
            vinculo.rol_id = rol_destino.pk
            vinculo.save(update_fields=["rol"])

    RolContacto.objects.filter(
        nombre__in=ROLES_ESCRAPEADOS,
        vinculos__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_causacontacto_autorizado_portal"),
        ("contactos", "0004_contacto_estudio"),
    ]

    operations = [
        migrations.RunPython(
            limpiar_y_poblar_roles_contacto,
            migrations.RunPython.noop,
        ),
    ]
