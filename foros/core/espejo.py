"""Espejo de expedientes de SIPED en la entidad neutral ``Causa``.

SIPED sigue siendo dueño del dato original: este módulo sólo escribe causas y
nunca modifica expedientes. Los campos que administra el sistema externo se
refrescan en cada sincronización; las notas y los vínculos manuales se
conservan.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model

from foros.contactos.constants import TipoContacto
from foros.contactos.models import Contacto
from foros.contactos.models import Secretaria
from foros.users.models import Estudio

from .constants import TipoCausa
from .models import Causa
from .models import CausaUsuario
from .models import CuentaExterna
from .models import SistemaExterno

if TYPE_CHECKING:
    from foros.siped.models import Expediente

CODIGO_SIPED = "siped"
ORIGEN_SIPED_PRIVADO = "PRIVADO"


def sistema_siped() -> SistemaExterno:
    sistema, _ = SistemaExterno.objects.get_or_create(
        codigo=CODIGO_SIPED,
        defaults={"nombre": "SIPED"},
    )
    return sistema


def _juzgado(nombre: str | None, *, estudio: Estudio) -> Contacto | None:
    """Devuelve el juzgado tal como lo nombra SIPED, sin normalizar.

    El origen tiene errores de nomenclatura: el mismo juzgado puede volver con
    denominaciones distintas. Por ejemplo, el "civil uno" sin localidad llega
    como ``JUZGADO DE PRIMERA INSTANCIA NRO. UNO EN LO CIVIL, COMERCIAL,
    LABORAL Y DE MINERIA`` y también como ``JUZGADO PROVINCIAL DE PRIMERA
    INSTANCIA NRO. UNO EN LO CIVIL, COMERCIAL, LABORAL, DE MINERIA Y DE
    FAMILIA``. Se conservan como contactos separados a propósito: SIPED es el
    dueño del dato y unificarlos por heurística podría mezclar juzgados de
    distintas localidades. La duplicación se corrige aguas arriba, no acá.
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


def espejar_expediente(
    expediente: Expediente,
    *,
    sistema: SistemaExterno | None = None,
    usuarios_ids: list[int] | None = None,
    estudio: Estudio | None = None,
) -> Causa | None:
    if expediente.origen != ORIGEN_SIPED_PRIVADO:
        return None
    sistema = sistema or sistema_siped()
    cuentas = list(
        CuentaExterna.objects.filter(
            sistema=sistema,
            identificador=expediente.usuario_asignado,
            activo=True,
        )
        .select_related("usuario__estudio")
        .order_by("pk"),
    )
    if estudio is None:
        estudio = (
            cuentas[0].usuario.estudio if cuentas else Estudio.obtener_por_defecto()
        )

    juzgado = _juzgado(expediente.dependencia, estudio=estudio)
    secretaria = _secretaria(juzgado, expediente.secretaria)

    causa, _ = Causa.objects.update_or_create(
        estudio=estudio,
        sistema=sistema,
        referencia_externa=str(expediente.pk),
        defaults={
            "tipo": TipoCausa.JUDICIAL,
            "numero": expediente.numero_expediente,
            "caratula": expediente.caratula,
            "estado": expediente.estado or "",
            "fecha_ult_mov": expediente.fecha_ult_mov,
            "juzgado": juzgado,
            "secretaria": secretaria,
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


def espejar_expedientes_de_cuenta(cuenta: CuentaExterna) -> int:
    """Re-espeja los expedientes de SIPED asignados a una cuenta externa.

    Permite completar los responsables de causas ya espejadas cuando la cuenta
    se configura después de la primera importación. Es idempotente.
    """
    if not cuenta.activo or cuenta.sistema.codigo != CODIGO_SIPED:
        return 0

    from foros.siped.models import Expediente  # noqa: PLC0415

    sistema = cuenta.sistema
    estudio = cuenta.usuario.estudio
    usuarios_ids = list(
        get_user_model()
        .objects.filter(
            estudio=estudio,
            cuentas_externas__sistema=sistema,
            cuentas_externas__identificador=cuenta.identificador,
            cuentas_externas__activo=True,
        )
        .values_list("pk", flat=True),
    )

    expedientes = Expediente.objects.filter(
        usuario_asignado=cuenta.identificador,
        origen=ORIGEN_SIPED_PRIVADO,
    )
    total = 0
    for expediente in expedientes.iterator():
        espejar_expediente(
            expediente,
            sistema=sistema,
            usuarios_ids=usuarios_ids,
            estudio=estudio,
        )
        total += 1
    return total
