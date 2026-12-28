"""Espejo de expedientes externos en la entidad neutral ``Causa``.

Cada sistema externo sigue siendo dueño del dato original: este módulo sólo
escribe causas y nunca modifica los modelos del sistema de origen. Los campos
administrados por el sistema externo se refrescan en cada sincronización; las
notas y los vínculos manuales se conservan.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import Secretaria
from foros.users.models import Estudio

from .funciones import funcion_activa
from .funciones_catalogo import FUNCIONES_POR_SISTEMA_EXTERNO
from .models import Causa
from .models import CausaUsuario
from .models import CuentaExterna
from .models import SistemaExterno
from .sistemas import DatosCausaExterna
from .sistemas import _sistema_habilitado
from .sistemas import obtener_proveedor

if TYPE_CHECKING:
    from foros.siped.models import Expediente

CODIGO_SIPED = "siped"
ORIGEN_SIPED_PRIVADO = "PRIVADO"


def obtener_sistema(codigo: str, *, nombre: str) -> SistemaExterno:
    codigo_funcion = FUNCIONES_POR_SISTEMA_EXTERNO.get(codigo)
    activo_inicial = (
        funcion_activa(codigo_funcion, usar_cache=False) if codigo_funcion else True
    )
    sistema, _ = SistemaExterno.objects.get_or_create(
        codigo=codigo,
        defaults={"nombre": nombre, "activo": activo_inicial},
    )
    return sistema


def sistema_siped() -> SistemaExterno:
    return obtener_sistema(CODIGO_SIPED, nombre="SIPED")


def _juzgado(nombre: str | None, *, estudio: Estudio) -> Contacto | None:
    """Devuelve el juzgado tal como lo nombra el sistema externo, sin normalizar.

    El origen puede tener errores de nomenclatura y el mismo juzgado puede
    llegar con denominaciones distintas. Se conservan como contactos separados
    a propósito: el sistema externo es dueño del dato y unificarlos por
    heurística podría mezclar juzgados de distintas localidades.
    """
    if not nombre or not nombre.strip():
        return None
    limpio = nombre.strip()
    if limpio.lower().startswith(("secretaria", "secretaría")):
        return None
    contacto, _ = Contacto.objects.get_or_create(
        estudio=estudio,
        tipo=TipoContacto.JUZGADO,
        nombre=limpio,
    )
    return contacto


def _secretaria(juzgado: Contacto | None, nombre: str | None) -> Secretaria | None:
    if juzgado is None or not nombre or not nombre.strip():
        return None
    secretaria, _ = Secretaria.objects.get_or_create(
        juzgado=juzgado,
        nombre=nombre.strip(),
    )
    return secretaria


def _organismo(nombre: str | None, *, estudio: Estudio) -> Contacto | None:
    if not nombre or not nombre.strip():
        return None
    contacto, _ = Contacto.objects.get_or_create(
        estudio=estudio,
        tipo=TipoContacto.ORGANISMO,
        nombre=nombre.strip(),
    )
    return contacto


def espejar_causa_externa(
    sistema: SistemaExterno,
    datos: DatosCausaExterna,
    *,
    usuarios_ids: list[int] | None = None,
    estudio: Estudio | None = None,
) -> Causa:
    """Crea o actualiza una ``Causa`` a partir de datos neutrales externos."""
    cuentas: list[CuentaExterna] = []
    if datos.identificadores_cuenta:
        cuentas = list(
            CuentaExterna.objects.filter(
                sistema=sistema,
                identificador__in=datos.identificadores_cuenta,
                activo=True,
            )
            .select_related("usuario__estudio")
            .order_by("pk"),
        )

    if estudio is None:
        estudio = (
            cuentas[0].usuario.estudio if cuentas else Estudio.obtener_por_defecto()
        )

    juzgado = _juzgado(datos.juzgado_nombre, estudio=estudio)
    secretaria = _secretaria(juzgado, datos.secretaria_nombre)
    organismo = _organismo(datos.organismo_nombre, estudio=estudio)

    causa, _ = Causa.objects.update_or_create(
        estudio=estudio,
        sistema=sistema,
        referencia_externa=datos.referencia_externa,
        defaults={
            "tipo": datos.tipo,
            "numero": datos.numero,
            "caratula": datos.caratula,
            "estado": datos.estado or "",
            "fecha_ult_mov": datos.fecha_ult_mov,
            "juzgado": juzgado,
            "secretaria": secretaria,
            "organismo": organismo,
        },
    )

    if usuarios_ids is None:
        usuarios_ids = [
            cuenta.usuario_id
            for cuenta in cuentas
            if cuenta.usuario.estudio_id == estudio.pk
        ]

    if usuarios_ids:
        CausaUsuario.objects.bulk_create(
            [CausaUsuario(causa=causa, usuario_id=uid) for uid in usuarios_ids],
            ignore_conflicts=True,
        )

    return causa


def espejar_expediente(
    expediente: Expediente,
    *,
    sistema: SistemaExterno | None = None,
    usuarios_ids: list[int] | None = None,
    estudio: Estudio | None = None,
) -> Causa | None:
    """Wrapper retrocompatible para espejar un expediente privado de SIPED."""
    if expediente.origen != ORIGEN_SIPED_PRIVADO:
        return None
    sistema = sistema or sistema_siped()
    identificadores = (
        (expediente.usuario_asignado,) if expediente.usuario_asignado else ()
    )
    datos = DatosCausaExterna(
        referencia_externa=str(expediente.pk),
        numero=expediente.numero_expediente,
        caratula=expediente.caratula,
        estado=expediente.estado or "",
        fecha_ult_mov=expediente.fecha_ult_mov,
        juzgado_nombre=expediente.dependencia,
        secretaria_nombre=expediente.secretaria,
        identificadores_cuenta=identificadores,
    )
    return espejar_causa_externa(
        sistema,
        datos,
        usuarios_ids=usuarios_ids,
        estudio=estudio,
    )


def espejar_expedientes_de_cuenta(cuenta: CuentaExterna) -> int:
    """Delega en el proveedor registrado del sistema el re-espejo por cuenta."""
    if not cuenta.activo or not cuenta.sistema.activo:
        return 0
    if not _sistema_habilitado(
        cuenta.sistema.codigo,
        estudio=cuenta.usuario.estudio_id,
    ):
        return 0
    proveedor = obtener_proveedor(cuenta.sistema.codigo)
    if proveedor is None:
        return 0
    return proveedor.re_espejar_cuenta(cuenta)
