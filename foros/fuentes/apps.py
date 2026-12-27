from django.apps import AppConfig


class FuentesConfig(AppConfig):
    name = "foros.fuentes"
    default_auto_field = "django.db.models.BigAutoField"
    verbose_name = "Fuentes jurídicas"

    def ready(self) -> None:
        from .signals import conectar_senales  # noqa: PLC0415

        conectar_senales()
