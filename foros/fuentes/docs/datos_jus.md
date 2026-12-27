# Relevamiento: Base SAIJ de Normativa Provincial (`datos_jus`)

- **Fecha del relevamiento:** 2026-12-27
- **Dataset oficial:** https://datos.jus.gob.ar/dataset/base-saij-de-normativa-provincial
- **Organismo responsable:** Ministerio de Justicia · Secretaría de Justicia · Dirección Nacional del Sistema Argentino de Información Jurídica (`datosabiertos@saij.gob.ar`)
- **Licencia:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Modo actual:** `ingesta`
- **Frecuencia de actualización:** Mensual (actualizado 2026-12-02, datos al 2026-11-30)

## `robots.txt` de `datos.jus.gob.ar`

- `Disallow: /dataset/rate/`, `/revision/`, `/dataset/*/history`, `/api/`
- `Crawl-Delay: 10`

Descarga directa de CSV permitida bajo licencia CC BY 4.0.

## URLs oficiales verificadas

- **CSV completo (`DATOS_JUS_CSV_URL`):**
  `https://datos.jus.gob.ar/dataset/d59c2d29-d561-4ad2-a032-cc82b40db2d3/resource/0ebc70cc-0e71-4158-ab75-9759339e4cbd/download/base-saij-normativa-provincial.csv`
- **Documentación de metadatos:**
  `https://github.com/datos-justicia-argentina/Base-SAIJ-de-Normativa-Provincial/blob/master/Base-SAIJ-de-Normativa-Provincial-metadata.md`

## Esquema real verificado (12 columnas, UTF-8)

```text
provincia_nombre, tipo_norma, numero_norma, estado_vigencia,
fecha, fecha_publicacion, nombre_norma, titulo_resumido,
titulo_sumario, informacion_digesto, texto_actualizado, provincia_id
```

## Verificación sobre el CSV real completo

- Tamaño: `28.644.772` bytes (~27,3 MiB).
- Registros totales: **`81.796`** normas de **24 jurisdicciones**.
- Registros de **Santa Cruz**: **`4.005`**.
- Fechas inválidas (`fecha` y `fecha_publicacion`): `0`.
- `texto_actualizado` vacíos: `0`.
- `texto_actualizado` únicos: **`81.796`**, todos con formato `www.saij.gob.ar/<ID>` (sin esquema `https://`).
  - El adaptador extrae el último segmento como `id_externo` (ej. `LPZ0000000`) y antepone `https://` al construir `url`.
- Fixture recortada en `foros/fuentes/tests/fixtures/datos_jus_provincial.csv` (3 normas de alcance general: Constitución de Buenos Aires, Constitución de Santa Cruz y Ley 10 de Santa Cruz).

## Uso

- Importación manual completa: `just manage importar_datos_jus <ruta.csv|ruta.zip>`
- Importación filtrada por provincia: `just manage importar_datos_jus <ruta.csv> --provincia "Santa Cruz"`
- Actualización programada: configurar `DATOS_JUS_CSV_URL` en el entorno; Celery beat ejecuta `fuentes.actualizar_datos_jus` todos los domingos a las 04:30.
