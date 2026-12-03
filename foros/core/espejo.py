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

from .constants import TipoCausa
from .models import Causa
from .models import CausaUsuario
from .models import SistemaExterno

if TYPE_CHECKING:
    from foros.siped.models import Expediente

CODIGO_SIPED = "siped"


def sistema_siped() -> SistemaExterno:
    sistema, _ = SistemaExterno.objects.get_or_create(
        codigo=CODIGO_SIPED,
        defaults={"nombre": "SIPED"},
    )
    return sistema


def _juzgado(nombre: str | None) -> Contacto | None:
    if not nombre or not nombre.strip():
        return None
    contacto, _ = Contacto.objects.get_or_create(
        tipo=TipoContacto.JUZGADO,
        nombre=nombre.strip(),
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


def espejar_expediente(expediente: Expediente) -> Causa:
    sistema = sistema_siped()
    juzgado = _juzgado(expediente.dependencia)
    secretaria = _secretaria(juzgado, expediente.secretaria)

    causa, _ = Causa.objects.update_or_create(
        sistema=sistema,
        referencia_externa=str(expediente.pk),
        defaults={
            "tipo": TipoCausa.JUDICIAL,
            "numero": expediente.numero_expediente,
            "caratula": expediente.caratula,
            "estado": expediente.estado or "",
            "juzgado": juzgado,
            "secretaria": secretaria,
        },
    )

    usuarios = get_user_model().objects.filter(
        cuentas_externas__sistema=sistema,
        cuentas_externas__identificador=expediente.usuario_asignado,
        cuentas_externas__activo=True,
    )
    for usuario in usuarios:
        CausaUsuario.objects.get_or_create(causa=causa, usuario=usuario)

    return causa
