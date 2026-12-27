# Relevamiento: TSJ Santa Cruz — Jurisprudencia (`tsj_sc`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://jurisprudencia.jussantacruz.gob.ar/
- **Organismo:** Secretaría de Superintendencia y Jurisprudencia del Excmo. Tribunal Superior de Justicia de Santa Cruz (operado junto con InteligenciaLegal)
- **API base observada:** `https://api.tsj-sc.inteligencialegal.com.ar` (FastAPI / uvicorn)
- **Modo actual:** `en_vivo` (habilitado para uso local / no productivo)
- **Estado:** Interfaz JSON **no documentada oficialmente**, habilitada para uso local / no productivo. Si en el futuro se publica en producción, conviene solicitar autorización formal al TSJ.

## Revisión inicial

| Aspecto | Resultado |
|---|---|
| `https://jurisprudencia.jussantacruz.gob.ar/robots.txt` | HTTP 404 (no publicado) |
| Términos de uso publicados en el portal | No se encontraron términos restrictivos en la portada |
| Captcha / login | No requiere captcha ni inicio de sesión |
| API oficial documentada | No publicada; interfaz deducida del tráfico Fetch/XHR del navegador |

## Endpoints observados

### 1. Búsqueda híbrida (`POST /hybridSearch`)

- **URL:** `https://api.tsj-sc.inteligencialegal.com.ar/hybridSearch`
- **Método:** `POST`
- **Content-Type:** `application/json`
- **Valores verificados de `search_in`:**
  - `"objetos"` — etiqueta en el portal: *Hechos del caso*
  - `"doctrinas"` — etiqueta en el portal: *Criterios*
- **Longitud mínima sugerida por el portal:** 3 caracteres.
- **Cuerpo JSON enviado por el portal:**

```json
{
  "query": "amparo",
  "search_in": "doctrinas",
  "tomo_reg_folio": null,
  "caratula": null,
  "expediente": null,
  "tribunales": [],
  "materias": [],
  "fecha_desde": null,
  "fecha_hasta": null,
  "genero": false,
  "limit": 25
}
```

- **Estructura de respuesta:**
  - `results[]`, `total`, `query`, `search_in`, `search_mode` (`"hybrid"`), `applied_filters`
  - Cada elemento de `results[]`:
    - `fallo_id` (ej. `"TSJI-20260417020035-287AF995"`)
    - `rank`
    - `search_in`, `match_source`
    - `matched_texto`
    - `objeto_texto`
    - `texto_completo` (llega completo en la misma respuesta de búsqueda)
    - `has_pdf` (booleano)
    - `doctrinas[]`, `sumarios[]`
    - `metadata`: `fallo_id`, `tribunal`, `materia`, `voces`, `caratula`, `fecha`, `expediente`, `protocolo`, `tomo_reg_folio`, `genero`

### 2. Descarga de PDF (`GET /pdf/{fallo_id}`)

- **URL:** `https://api.tsj-sc.inteligencialegal.com.ar/pdf/{fallo_id}`
- **Disponibilidad:** enlazado desde el botón *"Ver PDF"* y *"Abrir PDF"* cuando `has_pdf` es `true`.

### 3. Endpoints auxiliares observados

- `GET /filters`: devuelve `tribunales` (13 tribunales) y `materias` (9 materias: `Acuerdos`, `Administrativo/Constitucional`, `Civil y Comercial`, `Contencioso-Administrativo`, `Electoral`, `Familia`, `Honorarios`, `Laboral`, `Penal`).
- `GET /searchStats`: devuelve `fallos_relevados` (`2894`), `doctrinas_identificadas` (`13938`) y `sumarios_relevados` (`2734`) al 2026-12-27.
- `GET /latestCases`: lista los fallos más recientes mostrados en la pestaña *"Últimos fallos"*.

## Enlace por fallo y `obtener(id_externo)` (RF7)

- Al presionar *"Ver fallo"* en el portal se abre un modal **sin disparar ningún pedido XHR**: el texto íntegro (`texto_completo`) ya viene incluido en la respuesta de `hybridSearch` (y de `latestCases`).
- No existe una URL web individual por fallo en `jurisprudencia.jussantacruz.gob.ar`.
- Por lo tanto:
  - El campo `url` del `Resultado` apunta al PDF (`{api_base}/pdf/{fallo_id}`) cuando `has_pdf` es `true`, y cae al portal `https://jurisprudencia.jussantacruz.gob.ar/` cuando `has_pdf` es `false`.
  - `TsjSantaCruzAdapter.obtener(id_externo)` hereda el comportamiento por defecto (`None`), ya que no hay un endpoint de detalle separado.

## Borrador de pedido de autorización al TSJ (NO enviado)

> **Asunto:** Solicitud de autorización para consulta moderada del buscador de jurisprudencia — Sistema `foros`
>
> Secretaría de Superintendencia y Jurisprudencia del Excmo. Tribunal Superior de Justicia de Santa Cruz:
>
> Nos comunicamos respecto de `foros`, un sistema de gestión para estudios jurídicos de código abierto (licencia GPLv3) destinado al trabajo interno de profesionales del derecho.
>
> Observamos que el buscador público de jurisprudencia (`https://jurisprudencia.jussantacruz.gob.ar/`) consulta la interfaz `https://api.tsj-sc.inteligencialegal.com.ar/hybridSearch` y sirve PDFs por `/pdf/{fallo_id}`.
>
> Antes de habilitar esta integración en un entorno productivo, solicitamos confirmación o autorización para realizar consultas puntuales iniciadas por usuarios (cacheadas 24 horas para evitar tráfico innecesario), manteniendo atribución y enlace al portal/PDF oficial. Asimismo, consultamos si existe documentación oficial o lineamientos de uso (límite de frecuencia, `User-Agent`, condiciones).
>
> Quedamos a disposición y agradecemos su tiempo.
>
> Atentamente,
> [Nombre / matrícula / estudio / correo de contacto]
