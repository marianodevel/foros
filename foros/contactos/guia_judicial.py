"""Scraper, agrupador e importador de la Guía Judicial de Santa Cruz."""

from __future__ import annotations

import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import as_completed
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING

import requests
from bs4 import BeautifulSoup
from django.db import transaction

from .constants import TipoContacto
from .constants import TipoDomicilio
from .constants import TipoMedio
from .models import Contacto
from .models import DatosJuzgado
from .models import Domicilio
from .models import MedioContacto
from .models import Secretaria

if TYPE_CHECKING:
    from foros.users.models import Estudio

logger = logging.getLogger(__name__)

URL_LISTADO = "https://agj.jussantacruz.gob.ar/listar_resultado_guia.php"
URL_DETALLE = "https://agj.jussantacruz.gob.ar/mostrar.php"
HTTP_TIMEOUT = 30
MAX_WORKERS = 4
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_RE_ONCLICK_ID = re.compile(r"mostrar\.php\?id=(\d+)")
_RE_SPLIT_SEC = re.compile(r"\s*-\s*(?=Sec(?:retar[ií]a|\.?)\b)", re.IGNORECASE)
_RE_NRO = re.compile(r"\b(?:nro\.?|n[º°])\s*(\d+)\b", re.IGNORECASE)
_RE_ESPACIOS = re.compile(r"\s+")
_RE_ESPACIO_COMA = re.compile(r"\s+,")
_RE_COMA_SIN_ESPACIO = re.compile(r",(?!\s)")
_RE_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_MIN_DIGITOS_TEL = 5
_MIN_CELDAS_FILA = 5
_MAX_LEN_TEL_SEC = 50
_MAX_LEN_EMAIL_SEC = 254

_MAPA_LOCALIDADES: dict[str, str] = {
    "rio gallegos": "Río Gallegos",
    "rio turbio": "Río Turbio",
    "el chalten": "El Chaltén",
    "canadon seco": "Cañadón Seco",
    "puerto san julian": "Puerto San Julián",
    "ciudad autonoma de bs.as.": "Ciudad Autónoma de Bs.As.",
    "ciudad autonoma de bs. as.": "Ciudad Autónoma de Bs.As.",
    "cmte. luis piedrabuena": "Cmte. Luis Piedrabuena",
}

_PREFIJOS_ADMINISTRATIVOS = (
    "a/c direccion general de administracion",
    "administracion general",
    "archivo tsj",
    "arquitectura",
    "automotores",
    "biblioteca",
    "ceremonial",
    "delegacion administrativa",
    "delegacion casa santa cruz",
    "deposito",
    "direccion de informatica",
    "direccion general de administracion",
    "direccion general de gestion administrativa",
    "escuela de capacitacion",
    "imprenta",
    "intendencia",
    "mantenimiento",
    "patrimonio",
    "planificacion y mantenimiento",
    "relatoria",
    "rendiciones",
    "seguridad e higiene",
    "unidad de expedicion y recepcion",
    "vocalia",
    "area de planificacion estrategica",
)

_NOMBRES_GRUPALES = frozenset(
    {
        "grupal empleados",
        "grupo empleados",
        "grupal",
        "mesa de entrada",
        "mesa de entradas",
    },
)

_CAMPOS_DETALLE: dict[str, str] = {
    "apel. nomb.": "nombre",
    "telefono": "telefono",
    "direccion": "direccion",
    "e-mail": "email",
    "localidad": "localidad",
    "dependencia": "dependencia",
    "cargo": "cargo",
    "circunscripcion": "circunscripcion",
}


@dataclass(frozen=True)
class FilaGuia:
    agente_id: int
    nombre: str
    telefono: str
    dependencia: str
    localidad: str


@dataclass(frozen=True)
class DetalleAgenteGuia:
    agente_id: int
    nombre: str = ""
    telefono: str = ""
    direccion: str = ""
    email: str = ""
    localidad: str = ""
    dependencia: str = ""
    cargo: str = ""
    circunscripcion: str = ""


@dataclass
class SecretariaGuia:
    nombre: str
    telefonos: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    referentes: list[str] = field(default_factory=list)


@dataclass
class DependenciaAgrupada:
    nombre: str
    localidad: str
    tipo: str
    circunscripcion: str = ""
    direccion: str = ""
    telefonos: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    referentes: list[str] = field(default_factory=list)
    secretarias: list[SecretariaGuia] = field(default_factory=list)


def _limpiar_espacios(texto: str) -> str:
    limpio = _RE_ESPACIOS.sub(" ", (texto or "").replace("\xa0", " ")).strip()
    limpio = _RE_ESPACIO_COMA.sub(",", limpio)
    return _RE_COMA_SIN_ESPACIO.sub(", ", limpio)


def _sin_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _clave_simple(texto: str) -> str:
    return _limpiar_espacios(_sin_acentos(texto)).lower()


def normalizar_localidad(texto: str) -> str:
    """Normaliza espacios y tildes en nombres de localidades de Santa Cruz."""
    limpio = _limpiar_espacios(texto)
    clave = _clave_simple(limpio)
    return _MAPA_LOCALIDADES.get(clave, limpio)


def _normalizar_secretaria(texto: str) -> str:
    sec = _limpiar_espacios(texto)
    sec = re.sub(r"^sec\.?\s*", "Secretaría ", sec, flags=re.IGNORECASE)
    sec = re.sub(r"^secretaria\b", "Secretaría", sec, flags=re.IGNORECASE)
    sec = _RE_NRO.sub(r"Nº \1", sec)
    return _limpiar_espacios(sec)


def separar_dependencia_y_secretaria(dependencia: str) -> tuple[str, str | None]:
    """Separa ``Dependencia - Sec. Nº1`` en ``(dependencia_base, secretaria)``."""
    limpio = _limpiar_espacios(dependencia)
    partes = _RE_SPLIT_SEC.split(limpio, maxsplit=1)
    if len(partes) == 1:
        return limpio, None
    base = partes[0].rstrip(" -").strip()
    sec = _normalizar_secretaria(partes[1])
    if not base:
        return sec, None
    return base, sec or None


def normalizar_clave_dependencia(texto: str) -> str:
    """Genera una clave canónica para agrupar variantes tipográficas."""
    # Normalizar N°/Nº/Nro. ANTES de NFKD, porque NFKD convierte 'º' en 'o'.
    limpio = _RE_NRO.sub(r"nro \1", _limpiar_espacios(texto))
    clave = _clave_simple(limpio)
    clave = re.sub(r"[,.;:]+", " ", clave)
    clave = re.sub(r"\s*-\s*", " ", clave)
    return _RE_ESPACIOS.sub(" ", clave).strip()


def es_dependencia_administrativa(dep_base: str) -> bool:
    """Indica si la dependencia es un área administrativa interna del TSJ."""
    clave = _clave_simple(dep_base)
    return any(clave.startswith(prefijo) for prefijo in _PREFIJOS_ADMINISTRATIVOS)


def clasificar_dependencia(
    dep_base: str,
    *,
    incluir_administrativas: bool = False,
) -> str | None:
    """Determina si una dependencia se importa como juzgado, organismo o se omite."""
    if not dep_base.strip():
        return None
    if es_dependencia_administrativa(dep_base) and not incluir_administrativas:
        return None
    clave = _clave_simple(dep_base)
    if clave.startswith(("juzgado", "camara", "secretaria")):
        return TipoContacto.JUZGADO
    return TipoContacto.ORGANISMO


def inferir_instancia_y_fuero(dep_base: str) -> tuple[str, str]:
    """Infiere instancia y fuero textuales a partir del nombre del juzgado."""
    clave = _clave_simple(dep_base)
    if "tribunal superior" in clave or "tsj" in clave:
        instancia = "Tribunal Superior"
    elif "camara" in clave:
        instancia = "Segunda instancia"
    elif "juzgado de paz" in clave:
        instancia = "Juzgado de Paz"
    elif "primera instancia" in clave or "instruccion" in clave or "penal" in clave:
        instancia = "Primera instancia"
    else:
        instancia = ""

    fueros: list[str] = []
    mapa_fueros = (
        ("civil", "Civil"),
        ("comercial", "Comercial"),
        ("laboral", "Laboral"),
        ("mineria", "Minería"),
        ("familia", "Familia"),
        ("penal juvenil", "Penal Juvenil"),
        ("instruccion", "Instrucción"),
        ("criminal", "Criminal"),
        ("contencioso administrativo", "Contencioso Administrativo"),
        ("electoral", "Electoral"),
        ("violencia domestica", "Violencia Doméstica"),
        ("paz", "Paz"),
    )
    for token, etiqueta in mapa_fueros:
        if token in clave:
            fueros.append(etiqueta)
    return instancia, ", ".join(fueros)


def _puntaje_nombre(nombre: str) -> tuple[int, int, int]:
    acentos = sum(1 for ch in nombre if ord(ch) > 127)  # noqa: PLR2004
    sin_error_esp = int(" ," not in nombre and "Sec." not in nombre)
    return (sin_error_esp, acentos, len(nombre))


def _agregar_unico(lista: list[str], valor: str) -> None:
    if not valor:
        return
    clave = _clave_simple(valor)
    if all(_clave_simple(existente) != clave for existente in lista):
        lista.append(valor)


def _extraer_telefonos(texto: str) -> list[str]:
    limpio = _limpiar_espacios(texto)
    if not limpio or limpio in {"-", "—", "s/d", "S/D"}:
        return []
    resultado: list[str] = []
    for parte in re.split(r"[/;|]+", limpio):
        cand = parte.strip()
        if sum(ch.isdigit() for ch in cand) >= _MIN_DIGITOS_TEL:
            _agregar_unico(resultado, cand)
    return resultado


def _extraer_emails(texto: str) -> list[str]:
    limpio = _limpiar_espacios(texto).lower()
    if not limpio:
        return []
    resultado: list[str] = []
    for parte in re.split(r"[\s/;,]+", limpio):
        cand = parte.strip()
        if _RE_EMAIL.match(cand):
            _agregar_unico(resultado, cand)
    return resultado


def _es_referente_real(nombre: str) -> bool:
    clave = _clave_simple(nombre)
    return bool(clave) and clave not in _NOMBRES_GRUPALES


def _formatear_referente(nombre: str, cargo: str) -> str:
    limpio = _limpiar_espacios(nombre)
    cargo_limpio = _limpiar_espacios(cargo)
    if cargo_limpio and _clave_simple(cargo_limpio) not in _NOMBRES_GRUPALES:
        return f"{limpio} ({cargo_limpio})"
    return limpio


def parsear_listado_guia(html: str) -> list[FilaGuia]:
    """Parsea la tabla de ``listar_resultado_guia.php``."""
    soup = BeautifulSoup(html, "html.parser")
    filas: list[FilaGuia] = []
    for tr in soup.select("tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < _MIN_CELDAS_FILA:
            continue
        btn = tds[0].find("button")
        onclick = str(btn.get("onclick") or "") if btn else ""
        match = _RE_ONCLICK_ID.search(onclick)
        if not match:
            continue
        filas.append(
            FilaGuia(
                agente_id=int(match.group(1)),
                nombre=_limpiar_espacios(tds[1].get_text(" ", strip=True)),
                telefono=_limpiar_espacios(tds[2].get_text(" ", strip=True)),
                dependencia=_limpiar_espacios(tds[3].get_text(" ", strip=True)),
                localidad=normalizar_localidad(tds[4].get_text(" ", strip=True)),
            ),
        )
    return filas


def parsear_detalle_agente(html: str, agente_id: int) -> DetalleAgenteGuia:
    """Parsea ``mostrar.php?id=...`` leyendo etiquetas de la fila ``<tr>``."""
    soup = BeautifulSoup(html, "html.parser")
    valores: dict[str, str] = {}
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:  # noqa: PLR2004
            continue
        etiqueta = _clave_simple(tds[0].get_text(" ", strip=True)).rstrip(":")
        campo = _CAMPOS_DETALLE.get(etiqueta)
        if campo is None:
            continue
        inp = tds[1].find("input")
        valor = str(inp.get("value") or "") if inp else tds[1].get_text(" ", strip=True)
        valores[campo] = _limpiar_espacios(valor)
    return DetalleAgenteGuia(
        agente_id=agente_id,
        nombre=valores.get("nombre", ""),
        telefono=valores.get("telefono", ""),
        direccion=valores.get("direccion", ""),
        email=valores.get("email", ""),
        localidad=normalizar_localidad(valores.get("localidad", "")),
        dependencia=valores.get("dependencia", ""),
        cargo=valores.get("cargo", ""),
        circunscripcion=valores.get("circunscripcion", ""),
    )


def _actualizar_secretaria_grupo(
    grupo: DependenciaAgrupada,
    sec_nombre: str,
    tels: list[str],
    emails: list[str],
    referente: str,
) -> None:
    clave_sec = normalizar_clave_dependencia(sec_nombre)
    sec = next(
        (
            s
            for s in grupo.secretarias
            if normalizar_clave_dependencia(s.nombre) == clave_sec
        ),
        None,
    )
    if sec is None:
        sec = SecretariaGuia(nombre=sec_nombre)
        grupo.secretarias.append(sec)
    elif _puntaje_nombre(sec_nombre) > _puntaje_nombre(sec.nombre):
        sec.nombre = sec_nombre
    for tel in tels:
        _agregar_unico(sec.telefonos, tel)
    for email in emails:
        _agregar_unico(sec.emails, email)
    if referente:
        _agregar_unico(sec.referentes, referente)


def _registrar_en_grupo(
    grupo: DependenciaAgrupada,
    agente: DetalleAgenteGuia,
    sec_nombre: str | None,
) -> None:
    if not grupo.direccion and agente.direccion:
        grupo.direccion = agente.direccion
    if not grupo.circunscripcion and agente.circunscripcion:
        grupo.circunscripcion = agente.circunscripcion

    tels = _extraer_telefonos(agente.telefono)
    emails = _extraer_emails(agente.email)
    referente = (
        _formatear_referente(agente.nombre, agente.cargo)
        if _es_referente_real(agente.nombre)
        else ""
    )

    for tel in tels:
        _agregar_unico(grupo.telefonos, tel)
    for email in emails:
        _agregar_unico(grupo.emails, email)

    if sec_nombre:
        _actualizar_secretaria_grupo(grupo, sec_nombre, tels, emails, referente)
    elif referente:
        _agregar_unico(grupo.referentes, referente)


def agrupar_dependencias(
    agentes: list[DetalleAgenteGuia],
    *,
    incluir_administrativas: bool = False,
) -> list[DependenciaAgrupada]:
    """Agrupa registros individuales por ``(localidad, dependencia_base)``."""
    grupos: dict[tuple[str, str], DependenciaAgrupada] = {}
    for agente in agentes:
        loc = normalizar_localidad(agente.localidad)
        dep_base, sec_nombre = separar_dependencia_y_secretaria(agente.dependencia)
        tipo = clasificar_dependencia(
            dep_base,
            incluir_administrativas=incluir_administrativas,
        )
        if tipo is None:
            continue

        clave = (_clave_simple(loc), normalizar_clave_dependencia(dep_base))
        grupo = grupos.get(clave)
        if grupo is None:
            grupo = DependenciaAgrupada(
                nombre=dep_base,
                localidad=loc,
                tipo=tipo,
            )
            grupos[clave] = grupo
        elif _puntaje_nombre(dep_base) > _puntaje_nombre(grupo.nombre):
            grupo.nombre = dep_base

        _registrar_en_grupo(grupo, agente, sec_nombre)

    return sorted(
        grupos.values(),
        key=lambda g: (_clave_simple(g.localidad), _clave_simple(g.nombre)),
    )


def _crear_sesion() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def _descargar_detalle(agente_id: int) -> DetalleAgenteGuia:
    session = _crear_sesion()
    resp = session.get(URL_DETALLE, params={"id": agente_id}, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    return parsear_detalle_agente(resp.text, agente_id)


def obtener_agentes_guia(
    *,
    localidad: str = "",
    max_workers: int = MAX_WORKERS,
) -> list[DetalleAgenteGuia]:
    """Descarga el listado y la ficha de detalle de la Guía Judicial."""
    session = _crear_sesion()
    resp = session.get(URL_LISTADO, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    filas = parsear_listado_guia(resp.text)

    if localidad:
        filtro = _clave_simple(normalizar_localidad(localidad))
        filas = [f for f in filas if filtro in _clave_simple(f.localidad)]

    detalles: list[DetalleAgenteGuia] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futuros = {
            pool.submit(_descargar_detalle, fila.agente_id): fila for fila in filas
        }
        for futuro in as_completed(futuros):
            fila = futuros[futuro]
            try:
                detalles.append(futuro.result())
            except requests.RequestException:
                logger.warning(
                    "Fallo al descargar ficha %s; se usa fila del listado.",
                    fila.agente_id,
                )
                detalles.append(
                    DetalleAgenteGuia(
                        agente_id=fila.agente_id,
                        nombre=fila.nombre,
                        telefono=fila.telefono,
                        localidad=fila.localidad,
                        dependencia=fila.dependencia,
                    ),
                )
    return sorted(detalles, key=lambda d: d.agente_id)


def _construir_nombre_contacto(dep: DependenciaAgrupada) -> str:
    if not dep.localidad:
        return dep.nombre[:255]
    if _clave_simple(dep.localidad) in _clave_simple(dep.nombre):
        return dep.nombre[:255]
    return f"{dep.nombre} ({dep.localidad})"[:255]


def _construir_notas(dep: DependenciaAgrupada) -> str:
    lineas = ["Fuente: Guía Judicial de Santa Cruz (agj.jussantacruz.gob.ar)"]
    if dep.circunscripcion:
        lineas.append(f"Circunscripción: {dep.circunscripcion}")
    if dep.referentes:
        lineas.append("Autoridades / referentes:")
        lineas.extend(f"- {ref}" for ref in dep.referentes)
    if dep.tipo != TipoContacto.JUZGADO and dep.secretarias:
        lineas.append("Subáreas / secretarías:")
        for sec in dep.secretarias:
            partes_extra = (" / ".join(sec.telefonos), ", ".join(sec.emails))
            extras = [x for x in partes_extra if x]
            sufijo = f" — {'; '.join(extras)}" if extras else ""
            lineas.append(f"- {sec.nombre}{sufijo}")
    return "\n".join(lineas)


def _sincronizar_detalles_contacto(
    contacto: Contacto,
    dep: DependenciaAgrupada,
    contadores: dict[str, int],
) -> None:
    if dep.tipo == TipoContacto.JUZGADO:
        instancia, fuero = inferir_instancia_y_fuero(dep.nombre)
        DatosJuzgado.objects.update_or_create(
            contacto=contacto,
            defaults={"instancia": instancia, "fuero": fuero},
        )

    if dep.direccion or dep.localidad:
        _, dom_creado = Domicilio.objects.get_or_create(
            contacto=contacto,
            tipo=TipoDomicilio.REAL,
            calle=(dep.direccion or dep.localidad)[:255],
            defaults={
                "localidad": dep.localidad[:150],
                "provincia": "Santa Cruz",
            },
        )
        if dom_creado:
            contadores["domicilios"] += 1

    for tipo_medio, valores in (
        (TipoMedio.TELEFONO, dep.telefonos),
        (TipoMedio.EMAIL, dep.emails),
    ):
        for valor in valores:
            _, medio_creado = MedioContacto.objects.get_or_create(
                contacto=contacto,
                tipo=tipo_medio,
                valor=valor[:255],
            )
            if medio_creado:
                contadores["medios"] += 1

    if dep.tipo == TipoContacto.JUZGADO:
        for sec in dep.secretarias:
            telefono_sec = " / ".join(sec.telefonos)[:_MAX_LEN_TEL_SEC]
            email_sec = sec.emails[0][:_MAX_LEN_EMAIL_SEC] if sec.emails else ""
            _, sec_creada = Secretaria.objects.update_or_create(
                juzgado=contacto,
                nombre=sec.nombre[:150],
                defaults={"email": email_sec, "telefono": telefono_sec},
            )
            if sec_creada:
                contadores["secretarias"] += 1


@transaction.atomic
def importar_dependencias_guia(
    dependencias: list[DependenciaAgrupada],
    *,
    estudio: Estudio,
) -> dict[str, int]:
    """Importa de forma idempotente las dependencias agrupadas en ``Contactos``."""
    contadores = {
        "creados": 0,
        "actualizados": 0,
        "secretarias": 0,
        "domicilios": 0,
        "medios": 0,
    }
    for dep in dependencias:
        nombre = _construir_nombre_contacto(dep)
        notas = _construir_notas(dep)
        contacto, creado = Contacto.objects.update_or_create(
            estudio=estudio,
            tipo=dep.tipo,
            nombre=nombre,
            defaults={"notas": notas},
        )
        contadores["creados" if creado else "actualizados"] += 1
        _sincronizar_detalles_contacto(contacto, dep, contadores)

    return contadores
