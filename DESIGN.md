---
name: foros
description: Sistema de gestión de estudios jurídicos Open Source
colors:
  primary: "#5e81ac"
  navbar-dark: "#2e3440"
  surface-canvas: "#eceff4"
  surface-base: "#ffffff"
  surface-subtle: "#e5e9f0"
  surface-muted: "#d8dee9"
  border-default: "#d8dee9"
  text-primary: "#2e3440"
  text-muted: "#4c566a"
  state-pending: "#bf616a"
  state-pending-bg: "#fdf2f3"
  state-done: "#4f7742"
  state-done-bg: "#f3f8ef"
  state-waiting: "#5e81ac"
  state-waiting-bg: "#eff4f9"
  state-archived: "#4c566a"
  state-archived-bg: "#e5e9f0"
typography:
  body:
    fontFamily: "'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  title:
    fontFamily: "'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.015em"
  label:
    fontFamily: "'IBM Plex Mono', ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.2
rounded:
  sm: "0.375rem"
  md: "0.5rem"
spacing:
  xs: "0.375rem"
  sm: "0.5rem"
  md: "0.75rem"
  lg: "1rem"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface-base}"
    rounded: "{rounded.sm}"
    padding: "0.25rem 0.5rem"
  celda-card:
    backgroundColor: "{colors.surface-base}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.sm}"
    padding: "0.75rem 0.875rem"
---

# Design System: foros

## Overview
**Creative North Star: "Mesa de Trabajo Jurídica"**

La interfaz de **foros** está diseñada para operación diaria intensa en estudios jurídicos: densa, funcional y con foco absoluto en lectura rápida y acción directa. Se apoya en Bootstrap 5.3.2 y Bootstrap Icons, priorizando familiaridad, consistencia y cero ornamentos innecesarios.

**Key Characteristics:**
- Jerarquía clara mediante tipografía sans-serif del sistema y capas tonales neutras.
- Semántica de color reservada exclusivamente para acciones primarias y estados operativos.
- Vistas de alta densidad (como el Tablero Master-Detail) pensadas para manejar decenas de causas sin fricción.

## Colors
Paleta sobria y contenida sobre fondos claros, con acentos semánticos de alto contraste para estados.

### Primary & Neutral
- **Azul Judicial** (`#0d6efd`): Acción primaria, selección activa en listas e índices.
- **Papel Base** (`#ffffff`): Superficie principal de lectura, paneles y modales.
- **Superficie Auxiliar** (`#f8f9fa`): Barra de navegación, cabeceras de panel e índice lateral.
- **Superficie Inactiva** (`#f1f3f5`): Causas inactivas y elementos archivados.
- **Borde Estructural** (`#dee2e6`): Separación limpia entre paneles, filas y tarjetas.

### Semantic States (Tablero)
- **Pendiente (`rojo`)**: `#dc3545` sobre `#fff5f5` (borde `#f5c2c7`).
- **Completado (`verde`)**: `#198754` sobre `#f0fdf4` (borde `#badbcc`).
- **Esperando actividad externa (`azul`)**: `#0d6efd` sobre `#eff6ff` (borde `#b6d4fe`).
- **Desactivado o archivado (`gris`)**: `#6c757d` sobre `#f1f3f5` (borde `#d3d6d8`).

## Typography
**Body / UI Fonts:** `system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif`.

### Hierarchy
- **Title** (`1.25rem`, weight `600`, line-height `1.3`): Encabezados de sección y causa seleccionada.
- **Body** (`1rem` / `0.875rem` en listas, weight `400`, line-height `1.5`): Descripciones, formularios y contenido principal.
- **Label / Metadata** (`0.75rem`, weight `500`): Números de expediente, fechas (`tabular-nums`) y badges.

## Layout
- **Contenedor principal:** `container-fluid` de Bootstrap con navegación superior fija.
- **Tablero Master-Detail:** Grid de 2 columnas (`330px 1fr`, `gap: 1rem`) con altura acotada al viewport (`calc(100vh - 130px)`) y scroll independiente en índice y panel principal; colapsa a 1 columna debajo de `992px`.

## Elevation & Depth
Capas tonales suaves (`#ffffff` sobre `#f8f9fa`) con sombras mínimas solo en tarjetas interactivas y menús desplegables:
- **Card resting:** `0 1px 2px rgba(15, 23, 42, 0.04)`
- **Card hover:** `0 3px 8px rgba(15, 23, 42, 0.08)`

## Shapes
- **Bordes:** `1px solid #dee2e6` para estructura; `0.5rem` en paneles contenedores y `0.375rem` en tarjetas, botones e inputs.
- Sin barras laterales gruesas en tarjetas redondeadas: el estado se comunica con tintado completo suave, borde fino y punto indicador (`9px`).

## Components
- **Botones:** Bootstrap `btn-sm` para barras de herramientas y acciones en panel; `btn-primary` reservado para la acción principal de cada vista.
- **Tarjetas de celda (`.celda-card`):** Tintado semántico completo + punto de estado + título + fecha en `tabular-nums`; clic abre modal de detalle/edición y soporta drag & drop.
- **Ítems de índice (`.causa-item`):** Fondo blanco, borde azul al seleccionar (`.active`), badge numérico de pendientes y soporte drag & drop.

## Do's and Don'ts
- **Do:** Usar `tabular-nums` en fechas y contadores; mantener mensajes y etiquetas en español.
- **Don't:** No agregar animaciones decorativas ni barras laterales gruesas de color en tarjetas redondeadas.
