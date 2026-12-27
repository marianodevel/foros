# Relevamiento: Boletín Oficial de la República Argentina (`bora`)

- **Fecha del relevamiento:** 2026-12-27
- **Portal:** https://www.boletinoficial.gob.ar/
- **Modo actual:** `enlace`

## Hallazgos

- `robots.txt` (HTTP 200): bloquea `/detalleAviso/segunda/*`, `/seccion/segunda/*` y `/seccion/segunda`.
- El buscador avanzado (`https://www.boletinoficial.gob.ar/busquedaAvanzada/all`) envía `POST /busquedaAvanzada/realizarBusqueda` (`application/x-www-form-urlencoded`) y recibe JSON con un bloque HTML embebido en `content.html`.
- El sitio utiliza sesión PHP (`BoletinWebSession`) y **cookies anti-bot F5 BIG-IP ASM** (`TS0101c369`, `TS62299162027`).
- No se encontró API JSON pública documentada.

## Decisión

Conforme a los límites del proyecto (*no eludir controles anti-bot ni depender de HTML protegido*), **`bora` permanece en modo `enlace`**. La normativa nacional publicada en Primera Sección ya se cubre de forma oficial y bajo licencia CC BY 4.0 a través de **`infoleg`**.

## Borrador de consulta a la Dirección Nacional del Registro Oficial (NO enviado)

Canal oficial: `https://www.boletinoficial.gob.ar/contacto`

> **Asunto:** Consulta sobre API pública o datos abiertos de Primera Sección — Sistema `foros`
>
> Estimados/as:
>
> Estamos desarrollando `foros`, un sistema de gestión para estudios jurídicos de código abierto (licencia GPLv3). Quisiéramos consultar si la Dirección Nacional del Registro Oficial ofrece una API pública, feed RSS o dataset abierto oficial para consultar avisos y normativa de la Primera Sección del Boletín Oficial sin depender de scraping web.
>
> Muchas gracias por su tiempo.
>
> Atentamente,
> [Nombre / matrícula / estudio / correo de contacto]
