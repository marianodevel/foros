# Relevamiento: SAIJ (`saij`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://www.saij.gob.ar/
- **Modo actual:** `en_vivo` (habilitado para uso local / no productivo)
- **Adaptador:** `foros/fuentes/adapters/saij.py` (`SaijAdapter`)

## Endpoints verificados

### 1. Búsqueda (`GET /busqueda`)

- **URL:** `https://www.saij.gob.ar/busqueda`
- **Parámetros:** `q={consulta}&o=0&p={limite}&f=Total&v=colapsada`
- **Respuesta:** JSON con `searchResults.documentResultList[]`. Cada elemento trae `uuid` y `documentAbstract` (string JSON con `document.metadata` y `document.content`).
- **Tipos de contenido soportados:** `legislacion`, `sumario`, `jurisprudencia`, `doctrina`, `dictamen`, `novedad`.
- **URL canónica del documento:** `https://www.saij.gob.ar/{friendly-url.description}/{uuid}` (fallback a `/{id-infojus}` o `/`).

### 2. Detalle completo (`GET /view-document`, RF7)

- **URL:** `https://www.saij.gob.ar/view-document`
- **Parámetros:** `guid={uuid}`
- **Respuesta:** JSON con `guid` y `data` (string JSON con `document.metadata` y `document.content`).
- **Extracción de texto:**
  - En legislación combina `visto`, `considerando` (`texto` + `resuelve`), y el recorrido recursivo de `segmento` / `articulo` (`titulo-particion` y `articulo.texto`).
  - En sumarios, doctrina y otros tipos usa `texto-completo`, `texto`, `sumario` o `sintesis`.
  - Limpia markup interno (`[[/p]]` -> `\n\n`, etiquetas `[[...]]` eliminadas).
- En `buscar()` se deja `texto=""` para que abrir el detalle dispare `completar_documento()` -> `obtener()`.

## Notas de uso

- `https://www.saij.gob.ar/robots.txt`: HTTP 404.
- El Reglamento de Uso (Res. MJyDH N.º 1427/2011) restringe la obtención automatizada en entornos públicos/productivos; esta integración se habilita únicamente para uso local / no productivo.
- Alternativas oficiales abiertas (CC BY 4.0) en `datos.jus.gob.ar`: Base InfoLEG (`infoleg`) y Base SAIJ de Normativa Provincial (`datos_jus`).
