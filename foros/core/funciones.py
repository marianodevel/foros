"""Servicio de evaluación, caché y gestión de módulos funcionales.

Jerarquía estricta de precedencia:
1. Variable de entorno ``FOROS_FUNCIONES_DESHABILITADAS`` (siempre leída en vivo).
2. Estado global persistido en ``EstadoFuncionGlobal`` (o default del catálogo).
3. Plan comercial del estudio (``EstadoFuncionEstudio.habilitada_sistema``).
4. Preferencia del estudio (``EstadoFuncionEstudio.activa_estudio``).
5. Dependencias transitivas declaradas en ``funciones_catalogo``.

No importa apps de integración (``foros.siped``, ``foros.pjn``) en tiempo de
ejecución.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import wraps
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError

from .funciones_catalogo import CATALOGO_FUNCIONES
from .funciones_catalogo import FUNCIONES_ESTUDIO
from .funciones_catalogo import FUNCIONES_POR_SISTEMA_EXTERNO
from .funciones_catalogo import FUNCIONES_VALIDAS
from .funciones_catalogo import AlcanceFuncion
from .funciones_catalogo import DefinicionFuncion
from .funciones_catalogo import default_global_funcion
from .funciones_catalogo import obtener_definicion
from .models import CuentaExterna
from .models import EstadoFuncionEstudio
from .models import EstadoFuncionGlobal
from .models import SistemaExterno

if TYPE_CHECKING:
    from django.http import HttpRequest

    from foros.users.models import Estudio

CACHE_TTL_SEGUNDOS = 60
CACHE_KEY_GLOBAL = "foros:funciones:global"
CACHE_KEY_ESTUDIO_PREFIJO = "foros:funciones:estudio:"

MENSAJE_BLOQUEADA_ENTORNO = (
    "Esta función está deshabilitada por configuración del entorno (.env) "
    "y no puede activarse desde el panel."
)

_ETIQUETAS_BLOQUEO: dict[str, str] = {
    "entorno": "Desactivada por entorno (.env)",
    "plan": "No incluida en el plan del estudio",
    "estudio": "Desactivada por el estudio",
}


def _cache_key_estudio(estudio_id: int) -> str:
    return f"{CACHE_KEY_ESTUDIO_PREFIJO}{estudio_id}"


def _resolver_estudio_id(estudio: Estudio | int | None) -> int | None:
    if estudio is None:
        return None
    if isinstance(estudio, int):
        return estudio
    return getattr(estudio, "pk", None)


def invalidar_cache_funciones(estudio_id: int | None = None) -> None:
    """Invalida la caché global o la de un estudio específico."""
    if estudio_id is None:
        cache.delete(CACHE_KEY_GLOBAL)
        return
    cache.delete(_cache_key_estudio(estudio_id))


def funciones_deshabilitadas_entorno() -> frozenset[str]:
    """Lee en vivo las funciones deshabilitadas por configuración de entorno."""
    valores = getattr(settings, "FOROS_FUNCIONES_DESHABILITADAS", ()) or ()
    return frozenset(
        str(codigo).strip().lower()
        for codigo in valores
        if str(codigo).strip()
    )


def _mapa_global_db(*, usar_cache: bool = True) -> dict[str, tuple[bool, str]]:
    if usar_cache:
        cacheado = cache.get(CACHE_KEY_GLOBAL)
        if isinstance(cacheado, dict):
            return cacheado

    datos = {
        codigo: (activa, motivo)
        for codigo, activa, motivo in EstadoFuncionGlobal.objects.values_list(
            "codigo",
            "activa",
            "motivo",
        )
    }
    cache.set(CACHE_KEY_GLOBAL, datos, CACHE_TTL_SEGUNDOS)
    return datos


def _mapa_estudio_db(
    estudio_id: int,
    *,
    usar_cache: bool = True,
) -> dict[str, tuple[bool, bool]]:
    clave = _cache_key_estudio(estudio_id)
    if usar_cache:
        cacheado = cache.get(clave)
        if isinstance(cacheado, dict):
            return cacheado

    datos = {
        codigo: (habilitada_sistema, activa_estudio)
        for codigo, habilitada_sistema, activa_estudio in (
            EstadoFuncionEstudio.objects.filter(estudio_id=estudio_id).values_list(
                "codigo",
                "habilitada_sistema",
                "activa_estudio",
            )
        )
    }
    cache.set(clave, datos, CACHE_TTL_SEGUNDOS)
    return datos


@dataclass(frozen=True)
class _ContextoEvaluacion:
    estudio_id: int | None
    deshabilitadas_env: frozenset[str]
    mapa_global: dict[str, tuple[bool, str]]
    mapa_estudio: dict[str, tuple[bool, bool]]


@dataclass(frozen=True)
class EstadoEfectivoFuncion:
    """Resultado completo de evaluar un módulo en un ámbito dado."""

    definicion: DefinicionFuncion
    activa: bool
    deshabilitada_entorno: bool
    activa_global: bool
    motivo_global: str
    habilitada_sistema: bool
    activa_estudio: bool
    dependencias_inactivas: tuple[str, ...]
    motivo_bloqueo: str

    @property
    def puede_editar_estudio(self) -> bool:
        return (
            not self.deshabilitada_entorno
            and self.activa_global
            and self.habilitada_sistema
        )

    @property
    def etiqueta_motivo(self) -> str:
        if self.motivo_bloqueo in _ETIQUETAS_BLOQUEO:
            return _ETIQUETAS_BLOQUEO[self.motivo_bloqueo]
        if self.motivo_bloqueo == "global":
            if self.motivo_global:
                return f"Desactivada globalmente: {self.motivo_global}"
            return "Desactivada globalmente"
        if self.motivo_bloqueo == "dependencia":
            nombres = ", ".join(
                obtener_definicion(dep).nombre for dep in self.dependencias_inactivas
            )
            return f"Requiere activar: {nombres}"
        return ""


def _determinar_motivo_bloqueo(
    *,
    deshabilitada_env: bool,
    activa_global: bool,
    habilitada_sistema: bool,
    activa_estudio: bool,
    dependencias_inactivas: list[str],
) -> str:
    reglas = (
        (deshabilitada_env, "entorno"),
        (not activa_global, "global"),
        (not habilitada_sistema, "plan"),
        (not activa_estudio, "estudio"),
        (bool(dependencias_inactivas), "dependencia"),
    )
    for condicion, motivo in reglas:
        if condicion:
            return motivo
    return ""


def _evaluar_con_contexto(
    codigo: str,
    contexto: _ContextoEvaluacion,
    visitados: frozenset[str] = frozenset(),
) -> EstadoEfectivoFuncion:
    definicion = obtener_definicion(codigo)
    deshabilitada_env = codigo in contexto.deshabilitadas_env

    if codigo in contexto.mapa_global:
        activa_global, motivo_global = contexto.mapa_global[codigo]
    else:
        activa_global = default_global_funcion(codigo)
        motivo_global = ""

    if definicion.es_por_estudio and contexto.estudio_id is not None:
        habilitada_sistema, activa_estudio = contexto.mapa_estudio.get(
            codigo,
            (True, True),
        )
    else:
        habilitada_sistema, activa_estudio = True, True

    dependencias_inactivas: list[str] = []
    if definicion.dependencias and codigo not in visitados:
        siguientes = visitados | {codigo}
        dependencias_inactivas = [
            dep
            for dep in definicion.dependencias
            if not _evaluar_con_contexto(dep, contexto, siguientes).activa
        ]

    motivo_bloqueo = _determinar_motivo_bloqueo(
        deshabilitada_env=deshabilitada_env,
        activa_global=activa_global,
        habilitada_sistema=habilitada_sistema,
        activa_estudio=activa_estudio,
        dependencias_inactivas=dependencias_inactivas,
    )

    return EstadoEfectivoFuncion(
        definicion=definicion,
        activa=motivo_bloqueo == "",
        deshabilitada_entorno=deshabilitada_env,
        activa_global=activa_global,
        motivo_global=motivo_global,
        habilitada_sistema=habilitada_sistema,
        activa_estudio=activa_estudio,
        dependencias_inactivas=tuple(dependencias_inactivas),
        motivo_bloqueo=motivo_bloqueo,
    )


def _cargar_contexto_evaluacion(
    estudio: Estudio | int | None,
    *,
    usar_cache: bool,
) -> _ContextoEvaluacion:
    estudio_id = _resolver_estudio_id(estudio)
    return _ContextoEvaluacion(
        estudio_id=estudio_id,
        deshabilitadas_env=funciones_deshabilitadas_entorno(),
        mapa_global=_mapa_global_db(usar_cache=usar_cache),
        mapa_estudio=(
            _mapa_estudio_db(estudio_id, usar_cache=usar_cache)
            if estudio_id is not None
            else {}
        ),
    )


def evaluar_funcion(
    codigo: str,
    estudio: Estudio | int | None = None,
    *,
    usar_cache: bool = True,
) -> EstadoEfectivoFuncion:
    """Evalúa el estado efectivo detallado de un módulo."""
    contexto = _cargar_contexto_evaluacion(estudio, usar_cache=usar_cache)
    return _evaluar_con_contexto(codigo, contexto)


def funcion_activa(
    codigo: str,
    estudio: Estudio | int | None = None,
    *,
    usar_cache: bool = True,
) -> bool:
    """Indica si ``codigo`` está activo efectivamente en el ámbito indicado."""
    return evaluar_funcion(codigo, estudio, usar_cache=usar_cache).activa


def funciones_activas(
    estudio: Estudio | int | None = None,
    *,
    usar_cache: bool = True,
) -> frozenset[str]:
    """Devuelve el conjunto de códigos de módulos efectivos activos."""
    contexto = _cargar_contexto_evaluacion(estudio, usar_cache=usar_cache)
    return frozenset(
        definicion.codigo
        for definicion in CATALOGO_FUNCIONES
        if _evaluar_con_contexto(definicion.codigo, contexto).activa
    )


def estados_funciones_globales(
    *,
    usar_cache: bool = True,
) -> list[EstadoEfectivoFuncion]:
    """Lista el estado efectivo global de todos los módulos del catálogo."""
    contexto = _cargar_contexto_evaluacion(None, usar_cache=usar_cache)
    return [
        _evaluar_con_contexto(definicion.codigo, contexto)
        for definicion in CATALOGO_FUNCIONES
    ]


def estados_funciones_estudio(
    estudio: Estudio | int,
    *,
    usar_cache: bool = True,
) -> list[EstadoEfectivoFuncion]:
    """Lista el estado efectivo de los módulos configurables por estudio."""
    contexto = _cargar_contexto_evaluacion(estudio, usar_cache=usar_cache)
    return [
        _evaluar_con_contexto(definicion.codigo, contexto)
        for definicion in FUNCIONES_ESTUDIO
    ]


def estudio_desde_request(request: HttpRequest) -> Estudio | None:
    """Devuelve el estudio del usuario autenticado o ``None``."""
    usuario = getattr(request, "user", None)
    if usuario is not None and usuario.is_authenticated:
        return getattr(usuario, "estudio", None)
    return None


def mensaje_funcion_desactivada(codigo: str) -> str:
    """Mensaje estándar en español para respuestas HTTP 403."""
    definicion = obtener_definicion(codigo)
    return f"El módulo «{definicion.nombre}» se encuentra desactivado."


def exigir_funcion(request_o_estudio, codigo: str) -> None:
    """Lanza ``PermissionDenied`` (HTTP 403) si el módulo no está activo."""
    if hasattr(request_o_estudio, "META") and hasattr(request_o_estudio, "path"):
        estudio = estudio_desde_request(request_o_estudio)
    else:
        estudio = request_o_estudio
    if not funcion_activa(codigo, estudio=estudio):
        raise PermissionDenied(mensaje_funcion_desactivada(codigo))


def exigir_funcion_externa(
    request,
    codigo_sistema: str,
    identificador: str | None = None,
) -> None:
    """Exige un sistema externo activo tanto por sesión Django como por cuenta.

    Impide el bypass en integraciones con login independiente (SIPED/PJN/PWA)
    cuando la cuenta externa está vinculada a un estudio sin el módulo activo.
    """
    exigir_funcion(request, codigo_sistema)
    if identificador and not funcion_activa_para_identificador_externo(
        codigo_sistema,
        identificador,
    ):
        raise PermissionDenied(mensaje_funcion_desactivada(codigo_sistema))


def requiere_funcion(codigo: str):
    """Decorador que exige que el módulo esté activo; si no, responde HTTP 403."""

    def decorador(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            exigir_funcion(request, codigo)
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorador


def _validar_codigo(codigo: str) -> DefinicionFuncion:
    if codigo not in FUNCIONES_VALIDAS:
        msg = f"La función «{codigo}» no existe en el catálogo."
        raise ValidationError(msg)
    return obtener_definicion(codigo)


def _validar_alcance_estudio(definicion: DefinicionFuncion) -> None:
    if definicion.alcance != AlcanceFuncion.ESTUDIO.value:
        msg = f"El módulo «{definicion.nombre}» es exclusivamente global."
        raise ValidationError(msg)


def _validar_activacion_estudio(
    definicion: DefinicionFuncion,
    estudio: Estudio,
) -> None:
    actual = evaluar_funcion(definicion.codigo, estudio=estudio, usar_cache=False)
    if actual.deshabilitada_entorno:
        msg = (
            f"El módulo «{definicion.nombre}» está deshabilitado por configuración "
            "del entorno (.env)."
        )
        raise ValidationError(msg)
    if not actual.activa_global:
        msg = (
            f"El módulo «{definicion.nombre}» está deshabilitado globalmente "
            "por el sistema."
        )
        raise ValidationError(msg)
    if not actual.habilitada_sistema:
        msg = (
            f"El módulo «{definicion.nombre}» no está incluido en el plan "
            "de tu estudio."
        )
        raise ValidationError(msg)
    if actual.dependencias_inactivas:
        nombres = ", ".join(
            obtener_definicion(dep).nombre for dep in actual.dependencias_inactivas
        )
        msg = f"Para activar «{definicion.nombre}» primero activá: {nombres}."
        raise ValidationError(msg)


def establecer_funcion_global(
    codigo: str,
    *,
    activa: bool,
    actor=None,
    motivo: str | None = None,
) -> EstadoFuncionGlobal:
    """Actualiza el estado global de un módulo e invalida caché."""
    definicion = _validar_codigo(codigo)
    if activa and codigo in funciones_deshabilitadas_entorno():
        raise ValidationError(MENSAJE_BLOQUEADA_ENTORNO)

    defaults: dict[str, object] = {
        "activa": bool(activa),
        "actualizado_por": actor if getattr(actor, "pk", None) else None,
    }
    if motivo is not None:
        defaults["motivo"] = motivo.strip()[:255]

    estado, _ = EstadoFuncionGlobal.objects.update_or_create(
        codigo=codigo,
        defaults=defaults,
    )
    if definicion.sistema_externo:
        SistemaExterno.objects.update_or_create(
            codigo=definicion.sistema_externo,
            defaults={"activo": bool(activa)},
            create_defaults={
                "nombre": definicion.sistema_externo.upper(),
                "activo": bool(activa),
            },
        )
    invalidar_cache_funciones()
    return estado


def establecer_plan_estudio(
    estudio: Estudio,
    codigo: str,
    *,
    habilitada: bool,
    actor=None,
) -> EstadoFuncionEstudio:
    """Habilita o excluye un módulo en el plan comercial de un estudio."""
    definicion = _validar_codigo(codigo)
    _validar_alcance_estudio(definicion)

    estado, _ = EstadoFuncionEstudio.objects.update_or_create(
        estudio=estudio,
        codigo=codigo,
        defaults={
            "habilitada_sistema": bool(habilitada),
            "actualizado_por": actor if getattr(actor, "pk", None) else None,
        },
    )
    invalidar_cache_funciones(estudio.pk)
    return estado


def establecer_funcion_estudio(
    estudio: Estudio,
    codigo: str,
    *,
    activa: bool,
    actor=None,
) -> EstadoFuncionEstudio:
    """Activa o desactiva la preferencia de un módulo dentro de un estudio."""
    definicion = _validar_codigo(codigo)
    _validar_alcance_estudio(definicion)
    if activa:
        _validar_activacion_estudio(definicion, estudio)

    estado, _ = EstadoFuncionEstudio.objects.update_or_create(
        estudio=estudio,
        codigo=codigo,
        defaults={
            "activa_estudio": bool(activa),
            "actualizado_por": actor if getattr(actor, "pk", None) else None,
        },
    )
    invalidar_cache_funciones(estudio.pk)
    return estado


def sincronizar_desde_sistema_externo(
    sistema: SistemaExterno,
    *,
    actor=None,
) -> None:
    """Mantiene alineado el estado global de una integración con ``SistemaExterno``."""
    codigo = FUNCIONES_POR_SISTEMA_EXTERNO.get(sistema.codigo)
    if not codigo:
        return
    establecer_funcion_global(codigo, activa=sistema.activo, actor=actor)


def funcion_activa_para_identificador_externo(
    codigo_sistema: str,
    identificador: str,
) -> bool:
    """Verifica si una integración está activa para polling/push de una cuenta.

    Lee siempre directo de base de datos (``usar_cache=False``) porque suele
    invocarse desde workers de Celery que pueden no compartir caché local.
    """
    codigo_funcion = FUNCIONES_POR_SISTEMA_EXTERNO.get(codigo_sistema)
    if not codigo_funcion:
        return True
    if not funcion_activa(codigo_funcion, usar_cache=False):
        return False

    cuentas = list(
        CuentaExterna.objects.filter(
            sistema__codigo=codigo_sistema,
            identificador=identificador,
            activo=True,
        ).select_related("usuario__estudio"),
    )
    if not cuentas:
        return True
    return any(
        cuenta.usuario.is_active
        and cuenta.usuario.estudio.activo
        and funcion_activa(
            codigo_funcion,
            estudio=cuenta.usuario.estudio,
            usar_cache=False,
        )
        for cuenta in cuentas
    )
