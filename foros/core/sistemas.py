"""Contrato y registro de proveedores de sistemas externos."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from typing import Protocol

from .constants import TipoCausa
from .funciones import estudio_desde_request
from .funciones import funcion_activa
from .funciones_catalogo import FUNCIONES_POR_SISTEMA_EXTERNO

if TYPE_CHECKING:
    from datetime import date
    from datetime import datetime

    from django.http import HttpRequest

    from .models import Causa
    from .models import CuentaExterna


@dataclass(frozen=True)
class DatosCausaExterna:
    """Datos neutrales para crear o actualizar una ``Causa`` desde un sistema."""

    referencia_externa: str
    numero: str
    caratula: str = ""
    estado: str = ""
    fecha_ult_mov: date | None = None
    juzgado_nombre: str | None = None
    secretaria_nombre: str | None = None
    organismo_nombre: str | None = None
    tipo: str = TipoCausa.JUDICIAL
    identificadores_cuenta: tuple[str, ...] = ()


@dataclass(frozen=True)
class AdjuntoExterno:
    """Archivo descargable asociado a un movimiento externo."""

    nombre: str
    url_descarga: str


@dataclass(frozen=True)
class MovimientoExterno:
    """Representación neutral de un movimiento proveniente de un sistema externo."""

    id: int | str
    descripcion: str = ""
    tipo: str = ""
    estado: str = ""
    generado_por: str = ""
    codigo_escrito: str = ""
    tasa: str = ""
    fecha_presentacion: datetime | None = None
    fecha_firma: datetime | None = None
    fecha_publicacion: datetime | None = None
    link_escrito: str = ""
    adjuntos: tuple[AdjuntoExterno, ...] = ()

    @property
    def fecha_principal(self) -> datetime | None:
        return self.fecha_publicacion or self.fecha_firma or self.fecha_presentacion


@dataclass(frozen=True)
class DetalleExterno:
    """Metadatos del expediente externo asociado a una causa."""

    sistema_codigo: str
    sistema_nombre: str
    numero: str
    link_detalle: str = ""


@dataclass(frozen=True)
class EstadoSistemaDashboard:
    """Resumen de estado de conexión y novedades para el dashboard general."""

    codigo: str
    nombre: str
    conectado: bool
    sesion_activa: bool
    url_indice: str
    url_login: str
    url_renovar: str = ""
    novedades_sin_ver: int = 0

    @property
    def etiqueta_activo(self) -> str:
        return f"{self.nombre} activo"

    @property
    def etiqueta_conectar(self) -> str:
        return f"Conectar {self.nombre}"

    @property
    def etiqueta_vencida(self) -> str:
        return f"Sesión {self.nombre} vencida — Renovar"


@dataclass(frozen=True)
class ItemMenuSistema:
    """Entrada en la navegación principal para un sistema externo."""

    codigo: str
    nombre: str
    namespace: str
    url_name: str


class ProveedorSistemaExterno(Protocol):
    """Interfaz que implementa cada app de integración con un portal externo."""

    codigo: str
    nombre: str

    def re_espejar_cuenta(self, cuenta: CuentaExterna) -> int: ...

    def obtener_detalle_y_movimientos(
        self,
        causa: Causa,
    ) -> tuple[DetalleExterno | None, list[MovimientoExterno]]: ...

    def estado_dashboard(
        self,
        request: HttpRequest,
    ) -> EstadoSistemaDashboard | None: ...

    def item_menu(self) -> ItemMenuSistema | None: ...


_PROVEEDORES: dict[str, ProveedorSistemaExterno] = {}


def registrar_proveedor(proveedor: ProveedorSistemaExterno) -> None:
    """Registra (o reemplaza por código) un proveedor de sistema externo."""
    _PROVEEDORES[proveedor.codigo] = proveedor


def desregistrar_proveedor(codigo: str) -> None:
    """Elimina un proveedor registrado si existe."""
    _PROVEEDORES.pop(codigo, None)


def obtener_proveedor(codigo: str) -> ProveedorSistemaExterno | None:
    """Devuelve el proveedor registrado para ``codigo`` o ``None``."""
    return _PROVEEDORES.get(codigo)


def proveedores_registrados() -> list[ProveedorSistemaExterno]:
    """Lista los proveedores registrados en orden de registro."""
    return list(_PROVEEDORES.values())


def _sistema_habilitado(codigo: str, estudio=None) -> bool:
    codigo_funcion = FUNCIONES_POR_SISTEMA_EXTERNO.get(codigo)
    if codigo_funcion:
        return funcion_activa(codigo_funcion, estudio=estudio)
    from .models import SistemaExterno  # noqa: PLC0415

    sistema = SistemaExterno.objects.filter(codigo=codigo).first()
    if sistema is None:
        return True
    return sistema.activo


def obtener_detalle_y_movimientos(
    causa: Causa,
) -> tuple[DetalleExterno | None, list[MovimientoExterno]]:
    """Delega en el proveedor correspondiente al sistema de la causa."""
    if not causa.sistema_id:
        return None, []
    if not causa.sistema.activo or not _sistema_habilitado(
        causa.sistema.codigo,
        estudio=causa.estudio_id,
    ):
        return None, []
    proveedor = obtener_proveedor(causa.sistema.codigo)
    if proveedor is None:
        return None, []
    return proveedor.obtener_detalle_y_movimientos(causa)


def estados_dashboard(request: HttpRequest) -> list[EstadoSistemaDashboard]:
    """Recolecta el estado para el dashboard de todos los proveedores activos."""
    estudio = estudio_desde_request(request)
    estados: list[EstadoSistemaDashboard] = []
    for proveedor in proveedores_registrados():
        if not _sistema_habilitado(proveedor.codigo, estudio=estudio):
            continue
        estado = proveedor.estado_dashboard(request)
        if estado is not None:
            estados.append(estado)
    return estados


def items_menu_sistemas(estudio=None) -> list[ItemMenuSistema]:
    """Devuelve las entradas de navegación declaradas por los proveedores activos."""
    items: list[ItemMenuSistema] = []
    for proveedor in proveedores_registrados():
        if not _sistema_habilitado(proveedor.codigo, estudio=estudio):
            continue
        item = proveedor.item_menu()
        if item is not None:
            items.append(item)
    return items
