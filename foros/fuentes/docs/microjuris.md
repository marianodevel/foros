# Relevamiento: Microjuris — Al Día (`microjuris`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://aldiaargentina.microjuris.com/
- **Modo actual:** `en_vivo` (vía feed RSS 2.0 abierto)

## Revisión inicial

- `https://aldiaargentina.microjuris.com/robots.txt`: HTTP 200. Solo restringe `/wp-admin/` (permite `admin-ajax.php` y el resto del portal).
- Feed RSS principal: `https://aldiaargentina.microjuris.com/feed/` (HTTP 200, 25 ítems).
- Búsqueda vía RSS 2.0 estándar de WordPress:
  `GET https://aldiaargentina.microjuris.com/?s=<q>&feed=rss2`
  - Verificado en vivo el 2026-12-27 con `s=amparo`: HTTP 200, `application/rss+xml; charset=UTF-8`, 25 ítems.

## Estructura observada de cada `<item>`

- `title`, `link`, `pubDate` (RFC 2822), `guid`, `category[]`, `dc:creator`
- `description` (HTML corto), `content:encoded` (HTML abierto expuesto por el RSS), `post-id` (`com-wordpress:feed-additions:1`).

## Límites respetados

- El adaptador **solo** lee el contenido público incluido en el feed RSS 2.0.
- No realiza scraping de notas ni intenta eludir accesos exclusivos para suscriptores de Microjuris (`obtener(id_externo)` devuelve `None`).

## Variable de entorno

- `MICROJURIS_RSS_URL`: default `https://aldiaargentina.microjuris.com/`.
