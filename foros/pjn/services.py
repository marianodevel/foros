"""Servicios de persistencia, sincronización y caché de PDFs para PJN."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING
from typing import Any

from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from foros.core.pdf import comprimir_pdf
from foros.core.pdf import consolidar_pdfs
from foros.core.pdf import nombre_pdf_consolidado

from .auth import normalizar_cuit
from .client import ClientePJN
from .constants import PAUSA_DESCARGA_PDF_SEGUNDOS
from .constants import PERFIL_DEFECTO
from .cripto import ErrorCifradoPJN
from .cripto import cifrar_sesion
from .cripto import descifrar_sesion
from .exceptions import ErrorPJN
from .exceptions import RateLimitPJN
from .exceptions import SesionPJNExpirada
from .models import ActuacionPJN
from .models import DocumentoConsolidadoPJN
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


def _parsear_fecha(valor: Any):
    if not valor:
        return None
    if not isinstance(valor, str):
        return valor
    return parse_datetime(valor)


def guardar_sesion_pjn(
    cuit: str,
    datos_sesion: dict[str, Any],
    *,
    perfil_activo: str | None = None,
    incluir_fuera_de_tramite: bool | None = None,
) -> SesionPJN:
    """Persiste o actualiza una ``SesionPJN`` con sus tokens cifrados."""
    cuit_norm = normalizar_cuit(str(datos_sesion.get("cuit") or cuit))
    defaults: dict[str, Any] = {
        "nombre_usuario": str(datos_sesion.get("nombre_usuario") or ""),
        "tokens_cifrados": cifrar_sesion(datos_sesion),
        "estado": SesionPJN.Estado.ACTIVA,
        "ultimo_error": "",
        "fallos_consecutivos": 0,
        "proximo_intento": None,
    }
    if perfil_activo:
        defaults["perfil_activo"] = perfil_activo
    if incluir_fuera_de_tramite is not None:
        defaults["incluir_fuera_de_tramite"] = incluir_fuera_de_tramite
    sesion, _ = SesionPJN.objects.update_or_create(
        cuit=cuit_norm,
        defaults=defaults,
    )
    return sesion


def marcar_sesion_expirada(cuit: str, ultimo_error: str = "") -> None:
    """Marca la sesión como expirada y borra el material cifrado."""
    cuit_norm = normalizar_cuit(cuit)
    SesionPJN.objects.filter(cuit=cuit_norm).update(
        estado=SesionPJN.Estado.EXPIRADA,
        tokens_cifrados="",
        ultimo_error=ultimo_error,
    )


def obtener_sesion_activa(cuit: str) -> SesionPJN:
    """Devuelve la sesión activa para ``cuit`` o lanza ``SesionPJNExpirada``."""
    cuit_norm = normalizar_cuit(cuit)
    sesion = SesionPJN.objects.filter(cuit=cuit_norm).first()
    if (
        sesion is None
        or sesion.estado != SesionPJN.Estado.ACTIVA
        or not sesion.tokens_cifrados
    ):
        raise SesionPJNExpirada
    return sesion


def crear_cliente_desde_sesion(sesion: SesionPJN) -> ClientePJN:
    """Construye un ``ClientePJN`` que persiste automáticamente los tokens nuevos."""
    try:
        datos = descifrar_sesion(sesion.tokens_cifrados)
    except ErrorCifradoPJN as exc:
        marcar_sesion_expirada(sesion.cuit, str(exc))
        raise SesionPJNExpirada(str(exc)) from exc

    def _persistir(nuevos_datos: dict[str, Any]) -> None:
        SesionPJN.objects.filter(pk=sesion.pk).update(
            tokens_cifrados=cifrar_sesion(nuevos_datos),
            estado=SesionPJN.Estado.ACTIVA,
            ultimo_error="",
        )

    return ClientePJN(datos, al_actualizar_sesion=_persistir)


def _resolver_perfil(cliente: ClientePJN, sesion: SesionPJN) -> str:
    try:
        info = cliente.obtener_info_usuario()
    except SesionPJNExpirada:
        raise
    except ErrorPJN:
        logger.warning(
            "No se pudo obtener /api/usuario/info para %s; se usa %s.",
            sesion.cuit,
            sesion.perfil_activo or PERFIL_DEFECTO,
        )
        return sesion.perfil_activo or PERFIL_DEFECTO

    perfil_inicial = info.get("perfilInicial") or {}
    perfil = str(perfil_inicial.get("id") or "").strip()
    if perfil and perfil != sesion.perfil_activo:
        sesion.perfil_activo = perfil
        sesion.save(update_fields=["perfil_activo"])
    return perfil or sesion.perfil_activo or PERFIL_DEFECTO


def guardar_expediente_pjn(
    cuit: str,
    item: dict[str, Any],
    *,
    es_relacionado: bool | None = None,
    es_favorito: bool | None = None,
    fuera_de_tramite: bool | None = None,
) -> tuple[ExpedientePJN, bool]:
    """Crea o actualiza un ``ExpedientePJN`` a partir de un JSON de SCW."""
    cuit_norm = normalizar_cuit(cuit)
    pjn_id = int(item["id"])
    camara = item.get("camara") or {}
    oficina = item.get("oficinaActual") or {}

    defaults: dict[str, Any] = {
        "clave": str(item.get("clave") or "").strip(),
        "numero": item.get("numero"),
        "anio": item.get("anio"),
        "numero_subexpediente": int(item.get("numeroSubexpediente") or 0),
        "caratula": str(item.get("caratula") or "").strip()[:500],
        "situacion": str(item.get("situacion") or "").strip(),
        "fecha_ult_actuacion": _parsear_fecha(item.get("fechaUltimaActuacion")),
        "camara_codigo": str(camara.get("codigo") or "").strip(),
        "camara_abreviatura": str(camara.get("abreviatura") or "").strip(),
        "camara_descripcion": str(camara.get("descripcion") or "").strip(),
        "oficina_codigo": str(oficina.get("codigo") or "").strip(),
        "oficina_descripcion": str(oficina.get("descripcion") or "").strip(),
    }
    if es_relacionado is not None:
        defaults["es_relacionado"] = es_relacionado
    if es_favorito is not None:
        defaults["es_favorito"] = es_favorito
    elif "esFavorito" in item:
        defaults["es_favorito"] = bool(item.get("esFavorito"))
    if fuera_de_tramite is not None:
        defaults["fuera_de_tramite"] = fuera_de_tramite

    return ExpedientePJN.objects.update_or_create(
        cuit_usuario=cuit_norm,
        pjn_id=pjn_id,
        defaults=defaults,
    )


def guardar_actuaciones_lote(
    expediente: ExpedientePJN,
    items: list[dict[str, Any]],
    *,
    novedad: NovedadPJN | None = None,
) -> tuple[int, int]:
    """Persiste un lote de actuaciones evitando duplicados por ``pjn_id``."""
    creadas = 0
    actualizadas = 0
    for item in items:
        pjn_id = int(item["id"])
        tipo_obj = item.get("tipoActuacion") or {}
        defaults: dict[str, Any] = {
            "fecha_actuacion": _parsear_fecha(item.get("fechaActuacion")),
            "tipo": str(tipo_obj.get("descripcion") or "").strip()[:150],
            "detalle": str(item.get("detalle") or "").strip(),
            "oficina": str(item.get("oficina") or "").strip()[:255],
            "codigo_oficina": str(item.get("codigoOficina") or "").strip()[:50],
            "foja_inicial": item.get("fojaInicial"),
            "cantidad_fojas": item.get("cantidadFojas"),
            "tiene_documento": bool(item.get("tieneDocumento")),
            "es_actual": bool(item.get("isActual", True)),
            "usuario_pjn": str(item.get("usuario") or "").strip()[:50],
        }
        actuacion, creada = ActuacionPJN.objects.get_or_create(
            expediente=expediente,
            pjn_id=pjn_id,
            defaults={**defaults, "novedad": novedad},
        )
        if creada:
            creadas += 1
        else:
            for campo, valor in defaults.items():
                setattr(actuacion, campo, valor)
            actuacion.save(update_fields=list(defaults.keys()))
            actualizadas += 1
    return creadas, actualizadas


def sincronizar_expedientes_pjn(
    cuit: str,
    *,
    incluir_fuera_de_tramite: bool = False,
    incluir_favoritos: bool = True,
) -> dict[str, int]:
    """Sincroniza mis relacionados (y opcionalmente favoritos) desde SCW."""
    cuit_norm = normalizar_cuit(cuit)
    sesion = obtener_sesion_activa(cuit_norm)
    cliente = crear_cliente_desde_sesion(sesion)

    try:
        perfil = _resolver_perfil(cliente, sesion)
        if incluir_fuera_de_tramite:
            en_tramite = cliente.listar_relacionados(
                perfil=perfil,
                incluir_fuera_de_tramite=False,
            )
            ids_en_tramite = {int(item["id"]) for item in en_tramite}
            relacionados = cliente.listar_relacionados(
                perfil=perfil,
                incluir_fuera_de_tramite=True,
            )
        else:
            relacionados = cliente.listar_relacionados(
                perfil=perfil,
                incluir_fuera_de_tramite=False,
            )
            ids_en_tramite = {int(item["id"]) for item in relacionados}

        favoritos = cliente.listar_favoritos() if incluir_favoritos else []
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        raise

    if sesion.incluir_fuera_de_tramite != incluir_fuera_de_tramite:
        sesion.incluir_fuera_de_tramite = incluir_fuera_de_tramite
        sesion.save(update_fields=["incluir_fuera_de_tramite"])

    creados = 0
    actualizados = 0
    ids_relacionados = set()

    for item in relacionados:
        pjn_id = int(item["id"])
        ids_relacionados.add(pjn_id)
        _, creado = guardar_expediente_pjn(
            cuit_norm,
            item,
            es_relacionado=True,
            fuera_de_tramite=pjn_id not in ids_en_tramite,
        )
        if creado:
            creados += 1
        else:
            actualizados += 1

    for item in favoritos:
        pjn_id = int(item["id"])
        es_rel = True if pjn_id in ids_relacionados else None
        _, creado = guardar_expediente_pjn(
            cuit_norm,
            item,
            es_relacionado=es_rel,
            es_favorito=True,
        )
        if creado:
            creados += 1
        elif pjn_id not in ids_relacionados:
            actualizados += 1

    return {
        "relacionados": len(relacionados),
        "favoritos": len(favoritos),
        "creados": creados,
        "actualizados": actualizados,
    }


def sincronizar_actuaciones_expediente(
    cuit: str,
    expediente: ExpedientePJN,
    *,
    novedad: NovedadPJN | None = None,
    cliente: ClientePJN | None = None,
) -> tuple[int, int]:
    """Sincroniza todas las actuaciones de un expediente puntual."""
    cuit_norm = normalizar_cuit(cuit)
    if cliente is None:
        sesion = obtener_sesion_activa(cuit_norm)
        cliente = crear_cliente_desde_sesion(sesion)
    try:
        items = cliente.listar_actuaciones(expediente.pjn_id)
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        raise
    return guardar_actuaciones_lote(expediente, items, novedad=novedad)


def sincronizar_todas_las_actuaciones(cuit: str) -> dict[str, int]:
    """Sincroniza las actuaciones de todos los expedientes guardados del CUIT."""
    cuit_norm = normalizar_cuit(cuit)
    expedientes = list(
        ExpedientePJN.objects.filter(cuit_usuario=cuit_norm).order_by("pk"),
    )
    total_exp = 0
    total_creadas = 0
    total_actualizadas = 0
    total_errores = 0
    if not expedientes:
        return {
            "expedientes": 0,
            "actuaciones_creadas": 0,
            "actuaciones_actualizadas": 0,
            "errores": 0,
        }

    sesion = obtener_sesion_activa(cuit_norm)
    cliente = crear_cliente_desde_sesion(sesion)
    for expediente in expedientes:
        try:
            creadas, actualizadas = sincronizar_actuaciones_expediente(
                cuit_norm,
                expediente,
                cliente=cliente,
            )
        except SesionPJNExpirada:
            raise
        except RateLimitPJN:
            logger.warning(
                "Rate limit alcanzado al sincronizar actuaciones (%s).",
                expediente.clave,
            )
            break
        except ErrorPJN:
            total_errores += 1
            logger.warning(
                "Error sincronizando actuaciones de %s (pjn_id=%s).",
                expediente.clave,
                expediente.pjn_id,
                exc_info=True,
            )
            continue
        total_exp += 1
        total_creadas += creadas
        total_actualizadas += actualizadas
    return {
        "expedientes": total_exp,
        "actuaciones_creadas": total_creadas,
        "actuaciones_actualizadas": total_actualizadas,
        "errores": total_errores,
    }


def obtener_o_descargar_pdf_actuacion(
    actuacion: ActuacionPJN,
    *,
    cuit: str | None = None,
    cliente: ClientePJN | None = None,
) -> tuple[ActuacionPJN, int | None]:
    """Devuelve la actuación con su PDF cacheado en disco, descargándolo si falta."""
    if actuacion.pdf_cacheado:
        return actuacion, None

    cuit_norm = normalizar_cuit(cuit or actuacion.expediente.cuit_usuario)
    if cliente is None:
        sesion = obtener_sesion_activa(cuit_norm)
        cliente = crear_cliente_desde_sesion(sesion)
    try:
        contenido, nombre, remaining = cliente.descargar_pdf_actuacion(
            actuacion.expediente.pjn_id,
            actuacion.pjn_id,
            es_actual=actuacion.es_actual,
        )
    except SesionPJNExpirada as exc:
        marcar_sesion_expirada(cuit_norm, SesionPJNExpirada.limpiar_mensaje(exc))
        raise

    contenido_final = comprimir_pdf(contenido)
    actuacion.nombre_pdf = nombre[:255]
    actuacion.pdf_descargado_en = timezone.now()
    actuacion.archivo_pdf.save(
        nombre[:255],
        ContentFile(contenido_final),
        save=False,
    )
    actuacion.save(update_fields=["archivo_pdf", "nombre_pdf", "pdf_descargado_en"])
    return actuacion, remaining


def _necesita_regenerar_consolidado(
    doc: DocumentoConsolidadoPJN | None,
    cacheadas: list[ActuacionPJN],
    total_actuaciones: int,
) -> bool:
    if not cacheadas:
        return False
    if doc is None or not doc.archivo_disponible:
        return True
    if len(cacheadas) != doc.cantidad_documentos:
        return True
    if total_actuaciones != doc.total_documentos_expediente:
        return True
    return any(
        act.pdf_descargado_en is None or act.pdf_descargado_en > doc.fecha_creacion
        for act in cacheadas
    )


def consolidacion_necesaria(expediente: ExpedientePJN) -> bool:
    """Indica si el expediente tiene PDFs cacheados más nuevos que su consolidado."""
    actuaciones = list(
        expediente.actuaciones.filter(tiene_documento=True).ordenadas_cronologicamente(),
    )
    cacheadas = [act for act in actuaciones if act.pdf_cacheado]
    if not cacheadas:
        return False
    doc = DocumentoConsolidadoPJN.objects.filter(expediente=expediente).first()
    return _necesita_regenerar_consolidado(doc, cacheadas, len(actuaciones))


def consolidar_expediente_pjn(
    expediente: ExpedientePJN,
    *,
    forzar: bool = False,
) -> DocumentoConsolidadoPJN | None:
    """Genera o actualiza el PDF consolidado a partir de los PDFs cacheados."""
    actuaciones = list(
        expediente.actuaciones.filter(tiene_documento=True).ordenadas_cronologicamente(),
    )
    cacheadas = [act for act in actuaciones if act.pdf_cacheado]
    if not cacheadas:
        return None

    doc = DocumentoConsolidadoPJN.objects.filter(expediente=expediente).first()
    if not forzar and not _necesita_regenerar_consolidado(
        doc,
        cacheadas,
        len(actuaciones),
    ):
        return doc

    bloques: list[bytes] = []
    for act in cacheadas:
        try:
            with act.archivo_pdf.open("rb") as fh:
                bloques.append(fh.read())
        except OSError:
            logger.warning(
                "No se pudo leer el PDF cacheado de la actuación %s (%s).",
                act.pjn_id,
                expediente.clave,
                exc_info=True,
            )

    contenido_consolidado = consolidar_pdfs(bloques, comprimir=True)
    if contenido_consolidado is None:
        return None

    nombre = nombre_pdf_consolidado(expediente.clave, expediente.caratula)
    archivo_anterior = doc.archivo.name if doc and doc.archivo else ""
    if doc is None:
        doc = DocumentoConsolidadoPJN(expediente=expediente)

    doc.nombre_original = nombre
    doc.cantidad_documentos = len(cacheadas)
    doc.total_documentos_expediente = len(actuaciones)
    doc.es_parcial = len(cacheadas) < len(actuaciones)
    doc.fecha_creacion = timezone.now()
    doc.archivo.save(nombre, ContentFile(contenido_consolidado), save=False)
    doc.save()

    if (
        archivo_anterior
        and archivo_anterior != doc.archivo.name
        and doc.archivo.storage.exists(archivo_anterior)
    ):
        doc.archivo.storage.delete(archivo_anterior)

    return doc


def _emitir_progreso(
    al_progresar: Callable[[str], None] | None,
    mensaje: str,
) -> None:
    if al_progresar is not None:
        al_progresar(mensaje)


def _consolidar_con_progreso(
    expediente: ExpedientePJN,
    al_progresar: Callable[[str], None] | None,
) -> DocumentoConsolidadoPJN | None:
    if consolidacion_necesaria(expediente):
        _emitir_progreso(
            al_progresar,
            f"{expediente.clave}: consolidando y comprimiendo PDF...",
        )
    return consolidar_expediente_pjn(expediente)


def descargar_pdfs_de_expediente(  # noqa: PLR0913
    cuit: str,
    expediente: ExpedientePJN,
    *,
    pausa_segundos: float = PAUSA_DESCARGA_PDF_SEGUNDOS,
    consolidar: bool = True,
    cliente: ClientePJN | None = None,
    al_progresar: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Descarga los PDFs pendientes de un expediente respetando el rate-limit."""
    cuit_norm = normalizar_cuit(cuit)
    pendientes = list(
        expediente.actuaciones.filter(tiene_documento=True).ordenadas_por_fecha(),
    )
    por_descargar = [act for act in pendientes if not act.pdf_cacheado]
    total_por_descargar = len(por_descargar)
    descargados = 0
    omitidos = len(pendientes) - total_por_descargar
    errores = 0
    limitado = False

    for indice, actuacion in enumerate(por_descargar, start=1):
        if cliente is None:
            cliente = crear_cliente_desde_sesion(obtener_sesion_activa(cuit_norm))
        _emitir_progreso(
            al_progresar,
            f"{expediente.clave}: descargando PDF "
            f"{indice}/{total_por_descargar}...",
        )
        if descargados > 0 and pausa_segundos > 0:
            time.sleep(pausa_segundos)
        try:
            _, remaining = obtener_o_descargar_pdf_actuacion(
                actuacion,
                cuit=cuit_norm,
                cliente=cliente,
            )
        except SesionPJNExpirada:
            raise
        except RateLimitPJN:
            limitado = True
            break
        except ErrorPJN:
            errores += 1
            logger.warning(
                "Error descargando PDF de actuación %s (%s).",
                actuacion.pjn_id,
                expediente.clave,
                exc_info=True,
            )
            continue
        descargados += 1
        if remaining is not None and remaining <= 0:
            limitado = True
            break

    doc_consolidado = (
        _consolidar_con_progreso(expediente, al_progresar) if consolidar else None
    )
    return {
        "descargados": descargados,
        "omitidos": omitidos,
        "errores": errores,
        "limitado": limitado,
        "consolidado": doc_consolidado is not None,
        "es_parcial": bool(doc_consolidado and doc_consolidado.es_parcial),
        "consolidado_pk": doc_consolidado.pk if doc_consolidado else None,
    }


def ejecutar_sincronizacion_individual_pjn(
    cuit: str,
    expediente_pk: int,
    *,
    pausa_segundos: float = PAUSA_DESCARGA_PDF_SEGUNDOS,
    al_progresar: Callable[[str], None] | None = None,
) -> str:
    """Actualiza actuaciones, descarga PDFs faltantes y consolida un expediente."""
    cuit_norm = normalizar_cuit(cuit)
    expediente = ExpedientePJN.objects.filter(
        pk=expediente_pk,
        cuit_usuario=cuit_norm,
    ).first()
    if expediente is None:
        return "Error: el expediente seleccionado no se encontró en la base de datos."

    sesion = obtener_sesion_activa(cuit_norm)
    cliente = crear_cliente_desde_sesion(sesion)
    if al_progresar is not None:
        al_progresar(f"{expediente.clave}: actualizando actuaciones...")
    creadas, _ = sincronizar_actuaciones_expediente(
        cuit_norm,
        expediente,
        cliente=cliente,
    )
    resultado = descargar_pdfs_de_expediente(
        cuit_norm,
        expediente,
        pausa_segundos=pausa_segundos,
        consolidar=True,
        cliente=cliente,
        al_progresar=al_progresar,
    )

    partes = [
        f"Proceso completado para {expediente.clave}.",
        f"Actuaciones nuevas: {creadas}.",
        f"PDFs descargados: {resultado['descargados']}.",
    ]
    if resultado["errores"]:
        partes.append(f"Errores: {resultado['errores']}.")
    if resultado["consolidado"]:
        estado_pdf = "consolidado parcial" if resultado["es_parcial"] else "consolidado"
        partes.append(f"PDF {estado_pdf} actualizado.")
    if resultado["limitado"]:
        partes.append(
            "El PJN aplicó límite temporal de descargas; los PDFs ya bajados "
            "quedaron guardados para retomar más tarde.",
        )
    return " ".join(partes)


def _prefijar_progreso(
    al_progresar: Callable[[str], None] | None,
    prefijo: str,
) -> Callable[[str], None] | None:
    if al_progresar is None:
        return None
    return lambda mensaje: al_progresar(f"{prefijo} {mensaje}")


def _sincronizar_actuaciones_en_lote(
    cuit_norm: str,
    exp: ExpedientePJN,
    cliente: ClientePJN,
    notificar: Callable[[str], None] | None,
) -> tuple[int, int, bool]:
    """Sincroniza actuaciones de un expediente durante una corrida masiva."""
    if notificar is not None:
        notificar(f"{exp.clave}: actualizando actuaciones...")
    try:
        creadas, _ = sincronizar_actuaciones_expediente(
            cuit_norm,
            exp,
            cliente=cliente,
        )
    except SesionPJNExpirada:
        raise
    except RateLimitPJN:
        return 0, 0, True
    except ErrorPJN:
        logger.warning(
            "Error sincronizando actuaciones de %s (pjn_id=%s).",
            exp.clave,
            exp.pjn_id,
            exc_info=True,
        )
        return 0, 1, False
    return creadas, 0, False


def _formatear_resumen_documentos(
    *,
    actuaciones: int,
    descargados: int,
    consolidados: int,
    errores: int,
    limitado: bool,
) -> str:
    partes = ["Proceso finalizado."]
    if actuaciones:
        partes.append(f"Actuaciones nuevas: {actuaciones}.")
    partes.append(f"PDFs descargados: {descargados}.")
    partes.append(f"Expedientes consolidados: {consolidados}.")
    if errores:
        partes.append(f"Errores: {errores}.")
    if limitado:
        partes.append(
            "El PJN aplicó límite temporal de descargas; se conservaron todos "
            "los PDFs cacheados y se consolidó lo disponible.",
        )
    return " ".join(partes)


def _consolidar_solo_local(
    exp: ExpedientePJN,
    notificar: Callable[[str], None] | None,
) -> int:
    if not consolidacion_necesaria(exp):
        return 0
    _emitir_progreso(notificar, f"{exp.clave}: consolidando PDFs locales...")
    return 1 if consolidar_expediente_pjn(exp) else 0


def ejecutar_sincronizacion_documentos_pjn(
    cuit: str,
    *,
    pausa_segundos: float = PAUSA_DESCARGA_PDF_SEGUNDOS,
    sincronizar_actuaciones: bool = True,
    al_progresar: Callable[[str], None] | None = None,
) -> str:
    """Sincroniza actuaciones, baja PDFs faltantes y genera consolidados."""
    cuit_norm = normalizar_cuit(cuit)
    expedientes = list(
        ExpedientePJN.objects.filter(cuit_usuario=cuit_norm).order_by(
            "-fecha_ult_actuacion",
            "clave",
        ),
    )
    if not expedientes:
        return "No hay expedientes sincronizados para procesar."

    cliente = crear_cliente_desde_sesion(obtener_sesion_activa(cuit_norm))
    total_exps = len(expedientes)
    total_actuaciones = 0
    total_descargados = 0
    total_consolidados = 0
    total_errores = 0
    limitado_global = False

    for indice, exp in enumerate(expedientes, start=1):
        notificar = _prefijar_progreso(al_progresar, f"({indice}/{total_exps})")
        if limitado_global:
            total_consolidados += _consolidar_solo_local(exp, notificar)
            continue

        if sincronizar_actuaciones:
            creadas, err_act, limitado_global = _sincronizar_actuaciones_en_lote(
                cuit_norm,
                exp,
                cliente,
                notificar,
            )
            total_actuaciones += creadas
            total_errores += err_act
            if limitado_global:
                total_consolidados += _consolidar_solo_local(exp, notificar)
                continue

        resultado = descargar_pdfs_de_expediente(
            cuit_norm,
            exp,
            pausa_segundos=pausa_segundos,
            consolidar=True,
            cliente=cliente,
            al_progresar=notificar,
        )
        total_descargados += resultado["descargados"]
        total_errores += resultado["errores"]
        total_consolidados += int(bool(resultado["consolidado"]))
        limitado_global = bool(resultado["limitado"])

    return _formatear_resumen_documentos(
        actuaciones=total_actuaciones,
        descargados=total_descargados,
        consolidados=total_consolidados,
        errores=total_errores,
        limitado=limitado_global,
    )
