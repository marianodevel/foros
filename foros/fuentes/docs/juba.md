# Relevamiento: JUBA — Suprema Corte de Buenos Aires (`juba`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://juba.scba.gov.ar/
- **Modo actual:** `en_vivo` (habilitado para uso local / no productivo)
- **Adaptador:** `foros/fuentes/adapters/juba.py` (`JubaAdapter`)

## Flujo HTML verificado (ASP.NET WebForms)

### 1. Búsqueda (`GET` + `POST /Buscar.aspx`)

- `GET https://juba.scba.gov.ar/Buscar.aspx` para obtener los `<input type="hidden">` de WebForms (`__VIEWSTATE`, `__VIEWSTATEGENERATOR`, `__PREVIOUSPAGE`, `__EVENTVALIDATION`).
- `POST https://juba.scba.gov.ar/Buscar.aspx` con esos campos ocultos más:
  - `ctl00$cphMainContent$txtExpresionBusquedaRapida={consulta}`
  - `ctl00$cphMainContent$ddlMateria=Todos`
  - `ctl00$cphMainContent$btnUnicaBusqueda=Buscar`
- Selectores de resultados:
  - Contenedor por resultado: `span[id^="cphMainContent_RepeaterDatosResultados_lblCantidad_"]` -> `<div id="{n}">` padre.
  - `div.grupo-flex`: `h2` (materia) y `p` (código de sumario, ej. `B259895`).
  - `tr.filaRepeater`: voces y texto del sumario (y `Obs. del Sumario:` cuando existe).
  - Última `tr` del bloque: referencia del fallo (`DD/MM/YYYY`), `Carátula:`, `Magistrados Votantes:`, `Tribunal Origen:` y enlace `VerTextoCompleto.aspx?idFallo={id}`.
- `id_externo`: `{codigo_sumario}:{id_fallo}` cuando hay `idFallo` (permite evitar colisiones entre varios sumarios del mismo fallo), o `{codigo_sumario}` si no tiene fallo enlazado.

### 2. Texto completo (`GET /VerTextoCompleto.aspx?idFallo={id}`, RF7)

- Spans de metadatos: `#lblMateria`, `#lblTipoDeFallo`, `#lblTribunalEmisor`, `#lblCausa`, `#lblFecha`, `#lblNroregistroInterno`, `#lblCaratulaPublica`, `#lblmagistradosVotantes`, `#lblTribunalOrigen`.
- Texto íntegro dentro de `#cphMainContent_UpdatePanelRepeaterGeneral`, en la tabla que contiene `TEXTO COMPLETO`.
- Si un sumario no tiene `idFallo`, `buscar()` ya guarda el texto del sumario y `obtener()` devuelve `None` sin pedir red.
