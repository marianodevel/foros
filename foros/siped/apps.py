from django.apps import AppConfig


class SipedConfig(AppConfig):
    name = "foros.siped"

    def ready(self) -> None:
        from foros.core.sistemas import registrar_proveedor  # noqa: PLC0415

        from .proveedor import ProveedorSIPED  # noqa: PLC0415
        from .proveedor import conectar_senales_siped  # noqa: PLC0415

        registrar_proveedor(ProveedorSIPED())
        conectar_senales_siped()
