from __future__ import annotations

from abc import ABC
from abc import abstractmethod
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import date


class FuenteError(Exception):
    """La fuente externa no respondió como se esperaba."""


@dataclass
class Resultado:
    id_externo: str
    tipo: str = ""
    titulo: str = ""
    resumen: str = ""
    organismo: str = ""
    fecha: date | None = None
    url: str = ""
    texto: str = ""
    datos: dict = field(default_factory=dict)


class Adaptador(ABC):
    clave: str

    @abstractmethod
    def buscar(self, q: str, limite: int = 20) -> list[Resultado]: ...

    def obtener(self, id_externo: str) -> Resultado | None:
        """Trae el documento completo cuando la fuente ofrece endpoint de detalle."""
        return None
