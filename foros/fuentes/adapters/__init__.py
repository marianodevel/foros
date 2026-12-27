from __future__ import annotations

from typing import TYPE_CHECKING

from .bo_sc import BoletinOficialSantaCruzAdapter
from .juba import JubaAdapter
from .juridica import JuridicaAdapter
from .legalize import LegalizeAdapter
from .microjuris import MicrojurisAdapter
from .saij import SaijAdapter
from .tsj_sc import TsjSantaCruzAdapter

if TYPE_CHECKING:
    from .base import Adaptador

# Fuentes con consulta en vivo. Un adaptador nuevo se registra acá.
EN_VIVO: dict[str, type[Adaptador]] = {
    a.clave: a
    for a in (
        JuridicaAdapter,
        SaijAdapter,
        TsjSantaCruzAdapter,
        LegalizeAdapter,
        MicrojurisAdapter,
        JubaAdapter,
        BoletinOficialSantaCruzAdapter,
    )
}
