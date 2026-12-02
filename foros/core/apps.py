from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "foros.core"
    verbose_name = "Núcleo"

    def ready(self) -> None:
        from . import signals  # noqa: F401, PLC0415
