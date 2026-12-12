# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Estudio jurídico y abogados litigantes que gestionan diariamente causas judiciales y administrativas, audiencias, vencimientos, contactos y seguimiento de expedientes en SIPED.

## Product Purpose

Centralizar causas, agenda, contactos, tablero operativo y sincronización con SIPED en un solo lugar, permitiendo trabajar sin depender exclusivamente de la intranet externa.

## Positioning

Sistema de gestión jurídica Open Source que combina el dominio neutral del estudio (`core`, `agenda`, `contactos`, tablero operativo) con integración desacoplada a sistemas externos como SIPED.

## Operating Context

- Uso diario en navegador (escritorio y móvil) durante la operación del estudio jurídico.
- Flujos principales: consulta y actualización de causas, agenda de eventos/citas, directorio de contactos, tablero master-detail de pendientes por causa y sincronización/polling con SIPED.
- Terminología del dominio jurídico argentino en español (carátula, expediente, juzgado, secretaría, movimientos, audiencias, vencimientos).

## Capabilities and Constraints

- Aplicación Django (cookiecutter-django) ejecutada sobre Docker (`django`, `postgres`, `redis`, `celeryworker`, `celerybeat`, `flower`, `mailpit`).
- UI y mensajes del dominio completamente en español.
- La validez de sesión de SIPED la determina la respuesta de la intranet, y las excepciones de dominio (`SesionSIPEDExpirada`, `PaginaInesperada`) deben propagarse hasta Celery.
- Open Source.

## Brand Commitments

- Nombre del producto: **foros**.
- Descripción: Sistema de gestión de estudios jurídicos Open Source.

## Evidence on Hand

- Código fuente del producto en `/home/mariano/foros/foros/` (`core`, `agenda`, `contactos`, `siped`, `users`).
- Datos iniciales de seguimiento importados desde `Causas.xlsx` hacia el tablero de causas.

## Product Principles

1. **Operación primero:** cada pantalla debe facilitar la tarea diaria con claridad, densidad adecuada y mínima fricción.
2. **Dominio propio desacoplado:** las causas, agenda y contactos viven en el sistema neutral del estudio, independientemente de SIPED.
3. **Trazabilidad y honestidad de estado:** los estados de sincronización, errores de sesión y pendientes deben ser explícitos y visibles.
4. **Simplicidad sostenible:** priorizar patrones familiares y consistentes sobre complejidad innecesaria.
