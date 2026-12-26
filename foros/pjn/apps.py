from __future__ import annotations

from django.apps import AppConfig


class PjnConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "foros.pjn"
    verbose_name = "PJN"

    def ready(self) -> None:
        from foros.core.sistemas import registrar_proveedor  # noqa: PLC0415

        from .proveedor import ProveedorPJN  # noqa: PLC0415
        from .proveedor import conectar_senales_pjn  # noqa: PLC0415

        registrar_proveedor(ProveedorPJN())
        conectar_senales_pjn()
