# Relevamiento: CSJN — Datos Abiertos (`datos_csjn`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://datos.csjn.gov.ar/
- **Modo actual:** `enlace`

## Hallazgos

- `robots.txt` (HTTP 200): `Disallow: /dataset/rate/`, `/revision/`, `/dataset/*/history`, `/api/`; `Crawl-Delay: 10`.
- API CKAN v3 verificada (`GET /api/3/action/package_list`): HTTP 200, **`311` datasets** publicados.
- **Resultado del filtrado temático:** **`0` datasets** de jurisprudencia, fallos, sentencias, sumarios o acordadas.
- Los datasets disponibles corresponden a gestión administrativa e institucional (prefijos: `ejecucion`, `ep`, `estado`, `personal`, `recursos`, `violencia`, `femicidios`, `bgd`, `ovd`, `informe`, `bases`, `datos`).

## Decisión

Se mantiene en modo **`enlace`** porque no publica corpus jurídico citable (normativa ni jurisprudencia).
