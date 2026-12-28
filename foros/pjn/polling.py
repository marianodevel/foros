"""Polling automático de expedientes y actuaciones del PJN."""

from __future__ import annotations

import logging
import random
from datetime import timedelta

from celery import current_app
from django.db.models import Q
from django.utils import timezone

from foros.core.funciones import funcion_activa
from foros.core.funciones import funcion_activa_para_identificador_externo
from foros.core.funciones_catalogo import Funcion

from .auth import normalizar_cuit
from .constants import POLLING_BACKOFF_MINUTOS
from .constants import POLLING_BLOQUEO_MINUTOS
from .constants import POLLING_INTERVALO_MINUTOS
from .constants import POLLING_JITTER_MAXIMO
from .exceptions import ErrorPJN
from .exceptions import SesionPJNExpirada
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN
from .services import _parsear_fecha
from .services import _resolver_perfil
from .services import crear_cliente_desde_sesion
from .services import guardar_expediente_pjn
from .services import marcar_sesion_expirada
from .services import sincronizar_actuaciones_expediente

logger = logging.getLogger(__name__)

NOMBRE_TAREA_POLLING = "pjn.polling_cambios_usuario"


def encolar_polling_pjn() -> int:
    """Encola un polling por cada sesión activa del PJN."""
    if not funcion_activa(Funcion.PJN.value, usar_cache=False):
        logger.info("Módulo PJN desactivado globalmente; se omite el polling.")
        return 0

    ahora = timezone.now()
    cuits = (
        SesionPJN.objects.filter(
            estado=SesionPJN.Estado.ACTIVA,
            tokens_cifrados__gt="",
        )
        .filter(
            Q(proximo_intento__isnull=True) | Q(proximo_intento__lte=ahora),
            Q(bloqueado_hasta__isnull=True) | Q(bloqueado_hasta__lt=ahora),
        )
        .values_list("cuit", flat=True)
    )

    enviadas = 0
    for cuit in cuits:
        if not funcion_activa_para_identificador_externo(Funcion.PJN.value, cuit):
            logger.info("PJN desactivado para el CUIT %s; se omite polling.", cuit)
            continue
        countdown = random.randint(0, POLLING_JITTER_MAXIMO)  # noqa: S311
        current_app.send_task(
            NOMBRE_TAREA_POLLING,
            args=[cuit],
            countdown=countdown,
            expires=POLLING_INTERVALO_MINUTOS * 60,
        )
        enviadas += 1
    return enviadas


def _bloquear_sesion(sesion: SesionPJN) -> bool:
    ahora = timezone.now()
    actualizadas = (
        SesionPJN.objects.filter(pk=sesion.pk)
        .filter(Q(bloqueado_hasta__isnull=True) | Q(bloqueado_hasta__lt=ahora))
        .update(bloqueado_hasta=ahora + timedelta(minutes=POLLING_BLOQUEO_MINUTOS))
    )
    return actualizadas == 1


def _liberar_sesion(sesion: SesionPJN) -> None:
    SesionPJN.objects.filter(pk=sesion.pk).update(bloqueado_hasta=None)


def _registrar_fallo(sesion: SesionPJN, error: Exception) -> None:
    fallos = sesion.fallos_consecutivos + 1
    indice = min(fallos - 1, len(POLLING_BACKOFF_MINUTOS) - 1)
    proximo = timezone.now() + timedelta(minutes=POLLING_BACKOFF_MINUTOS[indice])
    SesionPJN.objects.filter(pk=sesion.pk).update(
        fallos_consecutivos=fallos,
        ultimo_error=str(error),
        proximo_intento=proximo,
        bloqueado_hasta=None,
    )


def _combinar_items_remotos(
    relacionados: list[dict],
    favoritos: list[dict],
) -> dict[int, tuple[dict, bool, bool]]:
    """Devuelve ``{pjn_id: (item, es_relacionado, es_favorito)}``."""
    combinado: dict[int, tuple[dict, bool, bool]] = {}
    for item in relacionados:
        pjn_id = int(item["id"])
        combinado[pjn_id] = (item, True, bool(item.get("esFavorito")))
    for item in favoritos:
        pjn_id = int(item["id"])
        if pjn_id in combinado:
            prev, es_rel, _ = combinado[pjn_id]
            combinado[pjn_id] = (prev, es_rel, True)
        else:
            combinado[pjn_id] = (item, False, True)
    return combinado


def _evaluar_novedad_expediente(
    cuit_norm: str,
    item: dict,
    previo: tuple | None,
    *,
    es_relacionado: bool,
    es_favorito: bool,
) -> tuple[NovedadPJN | None, ExpedientePJN]:
    expediente, creado = guardar_expediente_pjn(
        cuit_norm,
        item,
        es_relacionado=es_relacionado if es_relacionado else None,
        es_favorito=es_favorito if es_favorito else None,
    )
    if creado:
        novedad = NovedadPJN.objects.create(
            cuit_usuario=cuit_norm,
            expediente=expediente,
            tipo=NovedadPJN.Tipo.EXPEDIENTE_NUEVO,
            detalle="Expediente nuevo detectado.",
        )
        return novedad, expediente

    fecha_remota = _parsear_fecha(item.get("fechaUltimaActuacion"))
    situacion_remota = str(item.get("situacion") or "").strip()
    fecha_previa, situacion_previa = previo or (None, "")
    if fecha_remota != fecha_previa or situacion_remota != situacion_previa:
        novedad = NovedadPJN.objects.create(
            cuit_usuario=cuit_norm,
            expediente=expediente,
            tipo=NovedadPJN.Tipo.ACTUACIONES_NUEVAS,
            detalle="Actualización detectada en el expediente.",
        )
        return novedad, expediente

    return None, expediente


def ejecutar_polling_usuario_pjn(cuit: str) -> dict[str, int]:
    """Ejecuta un ciclo de polling para un CUIT del PJN."""
    cuit_norm = normalizar_cuit(cuit)
    if not funcion_activa_para_identificador_externo(Funcion.PJN.value, cuit_norm):
        return {"omitido": 1, "novedades": 0, "actuaciones_nuevas": 0}
    sesion = SesionPJN.objects.filter(cuit=cuit_norm).first()
    if (
        sesion is None
        or sesion.estado != SesionPJN.Estado.ACTIVA
        or not sesion.tokens_cifrados
    ):
        return {"omitido": 1, "novedades": 0, "actuaciones_nuevas": 0}

    if not _bloquear_sesion(sesion):
        return {"omitido": 1, "novedades": 0, "actuaciones_nuevas": 0}

    novedades = 0
    actuaciones_nuevas = 0
    try:
        cliente = crear_cliente_desde_sesion(sesion)
        perfil = _resolver_perfil(cliente, sesion)
        snapshot = {
            exp.pjn_id: (exp.fecha_ult_actuacion, exp.situacion)
            for exp in ExpedientePJN.objects.filter(cuit_usuario=cuit_norm)
        }
        relacionados = cliente.listar_relacionados(
            perfil=perfil,
            incluir_fuera_de_tramite=sesion.incluir_fuera_de_tramite,
        )
        favoritos = cliente.listar_favoritos()
        combinado = _combinar_items_remotos(relacionados, favoritos)

        for pjn_id, (item, es_rel, es_fav) in combinado.items():
            novedad, expediente = _evaluar_novedad_expediente(
                cuit_norm,
                item,
                snapshot.get(pjn_id),
                es_relacionado=es_rel,
                es_favorito=es_fav,
            )
            if novedad is None:
                continue
            creadas, _ = sincronizar_actuaciones_expediente(
                cuit_norm,
                expediente,
                novedad=novedad,
            )
            novedad.cantidad_actuaciones = creadas
            novedad.procesada = True
            if creadas > 0:
                novedad.detalle = f"{creadas} actuaciones nuevas."
            novedad.save(update_fields=["cantidad_actuaciones", "procesada", "detalle"])
            novedades += 1
            actuaciones_nuevas += creadas

        SesionPJN.objects.filter(pk=sesion.pk).update(
            ultimo_polling=timezone.now(),
            fallos_consecutivos=0,
            ultimo_error="",
            proximo_intento=None,
            bloqueado_hasta=None,
        )
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        _liberar_sesion(sesion)
        raise
    except ErrorPJN as exc:
        _registrar_fallo(sesion, exc)
        raise
    except Exception as exc:
        _registrar_fallo(sesion, exc)
        raise

    return {
        "omitido": 0,
        "novedades": novedades,
        "actuaciones_nuevas": actuaciones_nuevas,
    }
