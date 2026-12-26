"""Espejo de expedientes externos en la entidad neutral ``Causa``.

Cada sistema externo sigue siendo dueño del dato original: este módulo sólo
escribe causas y nunca modifica los modelos del sistema de origen. Los campos
administrados por el sistema externo se refrescan en cada sincronización; las
notas y los vínculos manuales se conservan.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import Secretaria
from foros.users.models import Estudio

from .models import Causa
from .models import CausaContacto
from .models import CausaUsuario
from .models import CuentaExterna
from .models import SistemaExterno
from .sistemas import DatosCausaExterna
from .sistemas import obtener_proveedor

if TYPE_CHECKING:
    from collections.abc import Iterable

    from foros.siped.models import Expediente

CODIGO_SIPED = "siped"
ORIGEN_SIPED_PRIVADO = "PRIVADO"


def obtener_sistema(codigo: str, *, nombre: str) -> SistemaExterno:
    sistema, _ = SistemaExterno.objects.get_or_create(
        codigo=codigo,
        defaults={"nombre": nombre},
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


def _remapar_contacto(
    contacto: Contacto | None,
    *,
    estudio_destino: Estudio,
) -> Contacto | None:
    if contacto is None:
        return None
    if contacto.estudio_id == estudio_destino.pk:
        return contacto
    remapeado, _ = Contacto.objects.get_or_create(
        estudio=estudio_destino,
        tipo=contacto.tipo,
        nombre=contacto.nombre,
    )
    return remapeado


def reasignar_causas_a_estudio(
    causas: Iterable[Causa],
    estudio_destino: Estudio,
) -> dict[str, int]:
    """Reasigna causas al estudio destino preservando el aislamiento entre estudios."""
    pks = list({causa.pk for causa in causas})
    resultado = {
        "reasignadas": 0,
        "omitidas_mismo_estudio": 0,
        "omitidas_duplicadas": 0,
    }
    if not pks:
        return resultado

    with transaction.atomic():
        registros = list(
            Causa.objects.select_related(
                "juzgado",
                "secretaria",
                "organismo",
                "sistema",
            )
            .filter(pk__in=pks)
            .order_by("pk"),
        )
        for causa in registros:
            if causa.estudio_id == estudio_destino.pk:
                resultado["omitidas_mismo_estudio"] += 1
                continue
            if (
                causa.sistema_id is not None
                and Causa.objects.filter(
                    estudio=estudio_destino,
                    sistema_id=causa.sistema_id,
                    referencia_externa=causa.referencia_externa,
                )
                .exclude(pk=causa.pk)
                .exists()
            ):
                resultado["omitidas_duplicadas"] += 1
                continue

            juzgado = _remapar_contacto(causa.juzgado, estudio_destino=estudio_destino)
            if causa.secretaria_id and juzgado is not None:
                if causa.secretaria.juzgado_id == juzgado.pk:
                    secretaria = causa.secretaria
                else:
                    secretaria = _secretaria(juzgado, causa.secretaria.nombre)
            else:
                secretaria = None
            organismo = _remapar_contacto(
                causa.organismo,
                estudio_destino=estudio_destino,
            )

            CausaUsuario.objects.filter(causa=causa).exclude(
                usuario__estudio_id=estudio_destino.pk,
            ).delete()
            CausaContacto.objects.filter(causa=causa).exclude(
                contacto__estudio_id=estudio_destino.pk,
            ).delete()

            causa.estudio = estudio_destino
            causa.juzgado = juzgado
            causa.secretaria = secretaria
            causa.organismo = organismo
            causa.save(
                update_fields=[
                    "estudio",
                    "juzgado",
                    "secretaria",
                    "organismo",
                    "actualizado",
                ],
            )
            resultado["reasignadas"] += 1

    return resultado


def _migrar_huerfana_desde_defecto(
    sistema: SistemaExterno,
    referencia_externa: str,
    estudio_destino: Estudio,
) -> None:
    estudio_defecto = Estudio.obtener_por_defecto()
    if estudio_destino.pk == estudio_defecto.pk:
        return
    if Causa.objects.filter(
        estudio=estudio_destino,
        sistema=sistema,
        referencia_externa=referencia_externa,
    ).exists():
        return

    huerfana = (
        Causa.objects.filter(
            estudio=estudio_defecto,
            sistema=sistema,
            referencia_externa=referencia_externa,
            notas="",
            usuarios__isnull=True,
            contactos__isnull=True,
            eventos__isnull=True,
            celdas_tablero__isnull=True,
        )
        .order_by("pk")
        .first()
    )
    if huerfana is not None:
        reasignar_causas_a_estudio([huerfana], estudio_destino)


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
        if cuentas:
            estudio = cuentas[0].usuario.estudio
        else:
            existentes = list(
                Causa.objects.filter(
                    sistema=sistema,
                    referencia_externa=datos.referencia_externa,
                )
                .select_related("estudio")
                .order_by("pk")[:2],
            )
            estudio = (
                existentes[0].estudio
                if len(existentes) == 1
                else Estudio.obtener_por_defecto()
            )

    _migrar_huerfana_desde_defecto(sistema, datos.referencia_externa, estudio)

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
    if not cuenta.activo:
        return 0
    proveedor = obtener_proveedor(cuenta.sistema.codigo)
    if proveedor is None:
        return 0
    return proveedor.re_espejar_cuenta(cuenta)
