"""Catálogo de permisos y roles predefinidos por estudio."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import models
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from collections.abc import Iterable


class PermisoEstudio(models.TextChoices):
    """Permisos granulares que un estudio puede otorgar a sus roles o usuarios."""

    CAUSAS_VER = "causas.ver", _("Ver causas")
    CAUSAS_CREAR = "causas.crear", _("Crear causas")
    CAUSAS_EDITAR = "causas.editar", _("Editar causas")
    CAUSAS_ELIMINAR = "causas.eliminar", _("Eliminar causas")
    CAUSAS_AUTORIZAR_CLIENTES = (
        "causas.autorizar_clientes",
        _("Autorizar acceso de clientes a causas"),
    )

    TABLERO_VER = "tablero.ver", _("Ver tablero")
    TABLERO_EDITAR = "tablero.editar", _("Editar tablero")

    AGENDA_VER = "agenda.ver", _("Ver agenda")
    AGENDA_CREAR = "agenda.crear", _("Crear eventos y citas")
    AGENDA_EDITAR = "agenda.editar", _("Editar eventos y citas")
    AGENDA_ELIMINAR = "agenda.eliminar", _("Eliminar eventos y citas")

    CONTACTOS_VER = "contactos.ver", _("Ver contactos")
    CONTACTOS_CREAR = "contactos.crear", _("Crear contactos")
    CONTACTOS_EDITAR = "contactos.editar", _("Editar contactos")
    CONTACTOS_ELIMINAR = "contactos.eliminar", _("Eliminar contactos")

    ADMINISTRAR_USUARIOS = "estudio.administrar_usuarios", _("Administrar usuarios")
    ADMINISTRAR_ROLES = "estudio.administrar_roles", _("Administrar roles y permisos")


ORDEN_PERMISOS: tuple[str, ...] = tuple(PermisoEstudio.values)
PERMISOS_VALIDOS: frozenset[str] = frozenset(ORDEN_PERMISOS)
PERMISOS_ADMINISTRACION: frozenset[str] = frozenset(
    {
        PermisoEstudio.ADMINISTRAR_USUARIOS.value,
        PermisoEstudio.ADMINISTRAR_ROLES.value,
    },
)

PERMISOS_POR_MODULO: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "Causas",
        (
            (PermisoEstudio.CAUSAS_VER.value, "Ver causas"),
            (PermisoEstudio.CAUSAS_CREAR.value, "Crear causas"),
            (PermisoEstudio.CAUSAS_EDITAR.value, "Editar causas"),
            (PermisoEstudio.CAUSAS_ELIMINAR.value, "Eliminar causas"),
            (
                PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value,
                "Autorizar acceso de clientes a causas",
            ),
        ),
    ),
    (
        "Tablero",
        (
            (PermisoEstudio.TABLERO_VER.value, "Ver tablero"),
            (PermisoEstudio.TABLERO_EDITAR.value, "Editar tablero"),
        ),
    ),
    (
        "Agenda",
        (
            (PermisoEstudio.AGENDA_VER.value, "Ver agenda"),
            (PermisoEstudio.AGENDA_CREAR.value, "Crear eventos y citas"),
            (PermisoEstudio.AGENDA_EDITAR.value, "Editar eventos y citas"),
            (PermisoEstudio.AGENDA_ELIMINAR.value, "Eliminar eventos y citas"),
        ),
    ),
    (
        "Contactos",
        (
            (PermisoEstudio.CONTACTOS_VER.value, "Ver contactos"),
            (PermisoEstudio.CONTACTOS_CREAR.value, "Crear contactos"),
            (PermisoEstudio.CONTACTOS_EDITAR.value, "Editar contactos"),
            (PermisoEstudio.CONTACTOS_ELIMINAR.value, "Eliminar contactos"),
        ),
    ),
    (
        "Estudio",
        (
            (
                PermisoEstudio.ADMINISTRAR_USUARIOS.value,
                "Administrar usuarios",
            ),
            (
                PermisoEstudio.ADMINISTRAR_ROLES.value,
                "Administrar roles y permisos",
            ),
        ),
    ),
)

ETIQUETAS_PERMISOS: dict[str, str] = {
    codigo: etiqueta
    for _, items in PERMISOS_POR_MODULO
    for codigo, etiqueta in items
}

ROL_ADMINISTRADOR = "Administrador"
ROL_ABOGADO = "Abogado"
ROL_ASISTENTE = "Asistente"
ROL_LECTURA = "Lectura"
ROL_CLIENTE = "Cliente"

ROLES_PREDEFINIDOS: dict[str, dict[str, object]] = {
    ROL_ADMINISTRADOR: {
        "descripcion": (
            "Acceso total al estudio, gestión de usuarios, roles y permisos."
        ),
        "es_administrador": True,
        "permisos": list(ORDEN_PERMISOS),
    },
    ROL_ABOGADO: {
        "descripcion": "Gestión completa de causas, tablero, agenda y contactos.",
        "es_administrador": False,
        "permisos": [
            PermisoEstudio.CAUSAS_VER.value,
            PermisoEstudio.CAUSAS_CREAR.value,
            PermisoEstudio.CAUSAS_EDITAR.value,
            PermisoEstudio.CAUSAS_ELIMINAR.value,
            PermisoEstudio.CAUSAS_AUTORIZAR_CLIENTES.value,
            PermisoEstudio.TABLERO_VER.value,
            PermisoEstudio.TABLERO_EDITAR.value,
            PermisoEstudio.AGENDA_VER.value,
            PermisoEstudio.AGENDA_CREAR.value,
            PermisoEstudio.AGENDA_EDITAR.value,
            PermisoEstudio.AGENDA_ELIMINAR.value,
            PermisoEstudio.CONTACTOS_VER.value,
            PermisoEstudio.CONTACTOS_CREAR.value,
            PermisoEstudio.CONTACTOS_EDITAR.value,
            PermisoEstudio.CONTACTOS_ELIMINAR.value,
        ],
    },
    ROL_ASISTENTE: {
        "descripcion": (
            "Consulta, carga y edición operativa sin permisos de eliminación."
        ),
        "es_administrador": False,
        "permisos": [
            PermisoEstudio.CAUSAS_VER.value,
            PermisoEstudio.CAUSAS_CREAR.value,
            PermisoEstudio.CAUSAS_EDITAR.value,
            PermisoEstudio.TABLERO_VER.value,
            PermisoEstudio.TABLERO_EDITAR.value,
            PermisoEstudio.AGENDA_VER.value,
            PermisoEstudio.AGENDA_CREAR.value,
            PermisoEstudio.AGENDA_EDITAR.value,
            PermisoEstudio.CONTACTOS_VER.value,
            PermisoEstudio.CONTACTOS_CREAR.value,
            PermisoEstudio.CONTACTOS_EDITAR.value,
        ],
    },
    ROL_LECTURA: {
        "descripcion": "Solo consulta en causas, tablero, agenda y contactos.",
        "es_administrador": False,
        "permisos": [
            PermisoEstudio.CAUSAS_VER.value,
            PermisoEstudio.TABLERO_VER.value,
            PermisoEstudio.AGENDA_VER.value,
            PermisoEstudio.CONTACTOS_VER.value,
        ],
    },
    ROL_CLIENTE: {
        "descripcion": (
            "Acceso restringido a causas vinculadas y expresamente autorizadas."
        ),
        "es_administrador": False,
        "permisos": [
            PermisoEstudio.CAUSAS_VER.value,
        ],
    },
}


def normalizar_permisos(codigos: Iterable[str] | None) -> list[str]:
    """Filtra códigos inválidos, deduplica y ordena según el catálogo."""
    if not codigos:
        return []
    presentes = {str(codigo) for codigo in codigos if codigo in PERMISOS_VALIDOS}
    return [codigo for codigo in ORDEN_PERMISOS if codigo in presentes]
