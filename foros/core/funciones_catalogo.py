"""Catálogo declarativo de módulos activables/desactivables del sistema.

No importa apps de integración (``foros.siped``, ``foros.pjn``) en tiempo de
ejecución para mantener desacoplado ``foros.core``.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class AlcanceFuncion(models.TextChoices):
    """Nivel en el que puede administrarse un módulo."""

    GLOBAL = "global", _("Global")
    ESTUDIO = "estudio", _("Global y por estudio")


class CategoriaFuncion(models.TextChoices):
    """Agrupación visual para los paneles de administración."""

    INTEGRACIONES = "integraciones", _("Sistemas externos")
    NUCLEO = "nucleo", _("Núcleo del estudio")
    PLATAFORMA = "plataforma", _("Plataforma y acceso")


class Funcion(models.TextChoices):
    """Módulos funcionales del sistema."""

    CAUSAS = "causas", _("Causas")
    TABLERO = "tablero", _("Tablero operativo")
    AGENDA = "agenda", _("Agenda y calendario")
    CONTACTOS = "contactos", _("Contactos")
    SIPED = "siped", _("Integración SIPED")
    PJN = "pjn", _("Integración PJN")
    PORTAL_CLIENTES = "portal_clientes", _("Portal de clientes")
    API_REST = "api_rest", _("API REST")
    REGISTRO_PUBLICO = "registro_publico", _("Registro público")
    MFA = "mfa", _("Autenticación multifactor (MFA)")


@dataclass(frozen=True)
class DefinicionFuncion:
    """Metadatos estáticos de un módulo del catálogo."""

    codigo: str
    nombre: str
    descripcion: str
    categoria: str
    alcance: str
    dependencias: tuple[str, ...] = ()
    sistema_externo: str | None = None
    por_defecto: bool = True

    @property
    def es_por_estudio(self) -> bool:
        return self.alcance == AlcanceFuncion.ESTUDIO


CATALOGO_FUNCIONES: tuple[DefinicionFuncion, ...] = (
    DefinicionFuncion(
        codigo=Funcion.CAUSAS.value,
        nombre="Causas",
        descripcion="Gestión de causas judiciales y administrativas.",
        categoria=CategoriaFuncion.NUCLEO.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
    ),
    DefinicionFuncion(
        codigo=Funcion.TABLERO.value,
        nombre="Tablero operativo",
        descripcion="Tablero master-detail de pendientes y seguimiento por causa.",
        categoria=CategoriaFuncion.NUCLEO.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
        dependencias=(Funcion.CAUSAS.value,),
    ),
    DefinicionFuncion(
        codigo=Funcion.AGENDA.value,
        nombre="Agenda y calendario",
        descripcion="Eventos procesales, citas, vista diaria y calendario mensual.",
        categoria=CategoriaFuncion.NUCLEO.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
    ),
    DefinicionFuncion(
        codigo=Funcion.CONTACTOS.value,
        nombre="Contactos",
        descripcion="Directorio de clientes, juzgados, organismos y roles de contacto.",
        categoria=CategoriaFuncion.NUCLEO.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
    ),
    DefinicionFuncion(
        codigo=Funcion.SIPED.value,
        nombre="Integración SIPED",
        descripcion="Sincronización, documentos, polling y vista móvil de SIPED.",
        categoria=CategoriaFuncion.INTEGRACIONES.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
        sistema_externo="siped",
    ),
    DefinicionFuncion(
        codigo=Funcion.PJN.value,
        nombre="Integración PJN",
        descripcion="Sincronización, actuaciones, PDFs y polling del SCW del PJN.",
        categoria=CategoriaFuncion.INTEGRACIONES.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
        sistema_externo="pjn",
    ),
    DefinicionFuncion(
        codigo=Funcion.PORTAL_CLIENTES.value,
        nombre="Portal de clientes",
        descripcion="Acceso temporal para usuarios cliente autorizados a causas.",
        categoria=CategoriaFuncion.PLATAFORMA.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
        dependencias=(Funcion.CAUSAS.value, Funcion.CONTACTOS.value),
    ),
    DefinicionFuncion(
        codigo=Funcion.API_REST.value,
        nombre="API REST",
        descripcion="Endpoints DRF, autenticación por token y documentación OpenAPI.",
        categoria=CategoriaFuncion.PLATAFORMA.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
    ),
    DefinicionFuncion(
        codigo=Funcion.REGISTRO_PUBLICO.value,
        nombre="Registro público",
        descripcion="Alta abierta de cuentas desde la pantalla de registro.",
        categoria=CategoriaFuncion.PLATAFORMA.value,
        alcance=AlcanceFuncion.GLOBAL.value,
        por_defecto=False,
    ),
    DefinicionFuncion(
        codigo=Funcion.MFA.value,
        nombre="Autenticación multifactor (MFA)",
        descripcion="Configuración y uso de segundo factor de autenticación.",
        categoria=CategoriaFuncion.PLATAFORMA.value,
        alcance=AlcanceFuncion.ESTUDIO.value,
    ),
)

FUNCIONES_POR_CODIGO: dict[str, DefinicionFuncion] = {
    definicion.codigo: definicion for definicion in CATALOGO_FUNCIONES
}

FUNCIONES_VALIDAS: frozenset[str] = frozenset(FUNCIONES_POR_CODIGO.keys())

FUNCIONES_POR_SISTEMA_EXTERNO: dict[str, str] = {
    definicion.sistema_externo: definicion.codigo
    for definicion in CATALOGO_FUNCIONES
    if definicion.sistema_externo
}

FUNCIONES_ESTUDIO: tuple[DefinicionFuncion, ...] = tuple(
    definicion for definicion in CATALOGO_FUNCIONES if definicion.es_por_estudio
)


def obtener_definicion(codigo: str) -> DefinicionFuncion:
    """Devuelve la definición del catálogo para ``codigo`` o lanza ``KeyError``."""
    return FUNCIONES_POR_CODIGO[codigo]


def dependientes_de(codigo: str) -> tuple[DefinicionFuncion, ...]:
    """Devuelve los módulos que dependen directamente de ``codigo``."""
    return tuple(
        definicion
        for definicion in CATALOGO_FUNCIONES
        if codigo in definicion.dependencias
    )


def default_global_funcion(codigo: str) -> bool:
    """Estado global por defecto cuando no hay fila persistida en la base."""
    if codigo == Funcion.REGISTRO_PUBLICO.value:
        return bool(getattr(settings, "ACCOUNT_ALLOW_REGISTRATION", False))
    return obtener_definicion(codigo).por_defecto
