# Relevamiento: Base InfoLEG de Normativa Nacional (`infoleg`)

- **Fecha del relevamiento:** 2026-12-27
- **Dataset oficial:** https://datos.jus.gob.ar/dataset/base-de-datos-legislativos-infoleg
- **Organismo responsable:** Ministerio de Justicia · Secretaría de Justicia · Dirección Nacional del Sistema Argentino de Información Jurídica (`datosabiertos@saij.gob.ar`)
- **Licencia:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Modo actual:** `ingesta`
- **Frecuencia de actualización:** Mensual (actualizado 2026-12-02, datos al 2026-11-30)

## `robots.txt` de `datos.jus.gob.ar`

- `Disallow: /dataset/rate/`
- `Disallow: /revision/`
- `Disallow: /dataset/*/history`
- `Disallow: /api/`
- `Crawl-Delay: 10`

La descarga directa de recursos CSV/ZIP está permitida y se programa semanalmente con Celery beat (`fuentes.actualizar_infoleg`).

## URLs oficiales verificadas

- **ZIP completo (`INFOLEG_ZIP_URL`):**
  `https://datos.jus.gob.ar/dataset/d9a963ea-8b1d-4ca3-9dd9-07a4773e8c23/resource/bf0ec116-ad4e-4572-a476-e57167a84403/download/base-infoleg-normativa-nacional.zip`
- **Muestreo de 1.000 registros (CSV):**
  `https://datos.jus.gob.ar/dataset/d9a963ea-8b1d-4ca3-9dd9-07a4773e8c23/resource/8b1c2310-564e-41e6-9a84-99cfa9939bbc/download/base-infoleg-normativa-nacional-muestreo.csv`
- **Documentación de metadatos:**
  `https://github.com/datos-justicia-argentina/Base-de-datos-legislativos-infoleg/blob/master/Base-de-datos-legislativos-Infoleg-metadata.md`

También existen recursos complementarios (normas modificadas y normas modificatorias) en el mismo dataset.

## Esquema real verificado (17 columnas, UTF-8 con BOM)

```text
id_norma, tipo_norma, numero_norma, clase_norma, organismo_origen,
fecha_sancion, numero_boletin, fecha_boletin, pagina_boletin,
titulo_resumido, titulo_sumario, texto_resumido, observaciones,
texto_original, texto_actualizado, modificada_por, modifica_a
```

## Verificación sobre el muestreo real (1.000 filas)

- Codificación: UTF-8 con BOM (`\xef\xbb\xbf`), compatible con `utf-8-sig`.
- Tamaño del muestreo: `731.108` bytes (`1.000` registros).
- `id_norma` vacíos: `0`.
- Fechas inválidas en `fecha_sancion`: `0`.
- Esquemas de URL (`texto_actualizado` o `texto_original`): `373` filas con `http://servicios.infoleg.gob.ar/...` y `627` vacías.
- Fixture recortada en `foros/fuentes/tests/fixtures/infoleg_muestreo.csv` (3 normas de alcance general sin datos personales).

## Uso

- Importación manual: `just manage importar_infoleg <ruta.zip|ruta.csv>`
- Actualización programada: configurar `INFOLEG_ZIP_URL` en el entorno; Celery beat ejecuta `fuentes.actualizar_infoleg` todos los domingos a las 04:00.
