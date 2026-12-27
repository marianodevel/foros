# Relevamiento: Boletín Oficial de Santa Cruz (`bo_sc`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://boletinoficial.santacruz.gob.ar/
- **Modo actual:** `en_vivo` (habilitado para uso local / no productivo)
- **Adaptador:** `foros/fuentes/adapters/bo_sc.py` (`BoletinOficialSantaCruzAdapter`)

## Flujo HTML verificado (Joomla / K2)

### 1. Búsqueda (`GET /resultados-de-busqueda/search`)

- **URL:** `https://boletinoficial.santacruz.gob.ar/resultados-de-busqueda/search`
- **Parámetros:** `searchword={consulta}&categories=155,159,162,171,156,157,158,160,161,163,164,165,166,167,168,169,170,172,173,174,175,176,178,179&Itemid=808` (paginación con `start=10`, `start=20`, hasta 3 páginas).
- Alcance: ediciones digitalizadas publicadas desde 2022.
- Selectores por resultado (`.catItemView`):
  - Enlace relativo (`href`), usado como `id_externo`.
  - `.catItemHeader span`: `{Sección} / publicado el {DD Mes AAAA}`.
  - `h3.catItemTitle`: título de la norma.
  - `.catItemIntroText`: resumen o extracto.

### 2. Detalle completo (`GET /{ruta}`, RF7)

- Valida estrictamente que `id_externo` sea una ruta relativa segura (`[A-Za-z0-9/_-]+`, sin `..` ni `//`).
- Selectores: `h2.itemTitle`, `.itemHeader` (sección, fecha y `BO {número}`), `.itemIntroText` y `.itemFullText` (fallback `.itemBody`).
- Si hay enlace `.pdf` dentro de `#t3-content`, lo expone en `datos["pdf_url"]`.
- La normativa histórica de Santa Cruz sigue disponible también vía `datos_jus` (CC BY 4.0).
