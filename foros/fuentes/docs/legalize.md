# Relevamiento: Legalize (`legalize`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://legalize.dev/ar
- **Documentación API:** https://legalize.dev/api/docs
- **Especificación OpenAPI 3.1.0:** https://legalize.dev/openapi.json (v0.18.0)
- **Modo actual:** `en_vivo`

## Condiciones y `robots.txt`

- `https://legalize.dev/robots.txt`: permite crawlers generales; bloquea páginas masivas `/history` y `/date/<d>` por costo de origen.
- Autenticación por `Authorization: Bearer <LEGALIZE_API_KEY>` (plan gratuito sin tarjeta: **2.000 llamadas/mes**).
- Corpus argentino derivado de InfoLEG (`legalize-dev/legalize-ar`).

## Endpoints integrados

### `GET /api/v1/ar/laws` (`buscar`)
- Parámetros usados: `q`, `per_page` (máx. 25), `page=1`.
- Respuesta `PaginatedLaws`: `results[]` con esquema `LawSearchResult` (`id`, `title`, `short_title`, `law_type`, `publication_date`, `status`, `jurisdiction`, `article_count`, `text_state`, `reform_count`, `title_snippet`).

### `GET /api/v1/ar/laws/{law_id}` (`obtener` — RF7)
- Respuesta `LawDetail`: incluye `content_md`, `content_url`, `department`, `source`, `last_updated`, `kind`, `warning`, `text_state`, `status`.
- Si responde HTTP 404, el adaptador devuelve `None` (y el servicio cachea `None` 24 h para no repetir llamadas).

## Variables de entorno

- `LEGALIZE_API_KEY`: clave Bearer (sin clave el adaptador lanza `FuenteError` → HTTP `502`).
- `LEGALIZE_API_BASE_URL`: default `https://legalize.dev/api/v1/ar`.

## Pendiente

- Probar con una `LEGALIZE_API_KEY` real en un entorno de staging/desarrollo.
