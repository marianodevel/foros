# Agenda: cierre de menores — diseño breve

## Intención

Cerrar los puntos menores que quedaron de la revisión de la agenda, sin
abrir todavía la etapa de recordatorios. Son ajustes de filtro,
presentación, carga de HTMX y cobertura de tests; no cambian el modelo de
datos ni el alcance funcional.

## Alcance

1. **Filtro de fechas visible.** El link de un día del calendario abre la
   lista con `?desde=YYYY-MM-DD&hasta=YYYY-MM-DD`. Esas fechas hoy no se
   muestran ni se conservan al filtrar. Se agregan dos campos “Desde” y
   “Hasta” al formulario, precargados, y un link “Limpiar fechas”.
2. **Todo el día en los detalles.** Cuando una actividad tiene
   `todo_el_dia`, el detalle de la causa y los detalles de evento y cita
   muestran sólo la fecha, sin hora.
3. **HTMX en el dashboard.** El calendario ya emite `hx-get` para navegar
   meses, pero `dashboard.html` no carga HTMX. Se carga el mismo script que
   usan las páginas de `base_app.html`, mediante un partial compartido.
4. **Cobertura faltante.** Tests de borde del calendario (31/12 23:30
   local, último día del mes), del rango por defecto (cancelados ocultos),
   y de la API (update, delete, `desde`/`hasta`, `q`).

## Decisiones

- **Fechas visibles (opción A)** en lugar de descartar el rango al filtrar
  (opción B). El formulario queda explícito y composable, sin JavaScript.
  Las fechas siguen teniendo prioridad sobre `rango`, como ya define la
  vista.
- **Cargar HTMX en el dashboard** en lugar de quitar los `hx-*`: realiza
  la mejora que el diseño original pedía y deja de ser código muerto.
- `{% querystring desde=None hasta=None %}` para “Limpiar fechas”,
  conservando el resto de los filtros.
- Los tests nuevos no cambian comportamiento: fijan el que ya existe.

## No objetivos

- Recordatorios, notificaciones y tareas programadas (etapa siguiente).
- Cambiar el modelo `Evento`/`Cita` o agregar migraciones.
- Rehacer el formulario de filtros o el calendario.

## Detalles

- `foros/agenda/views.py` agrega `desde` y `hasta` (fechas ya parseadas) al
  contexto de la lista.
- `foros/templates/agenda/lista.html` agrega los dos `<input type="date">`
  y el link de limpieza dentro del formulario existente.
- `foros/templates/core/causa_detalle.html`,
  `foros/templates/agenda/evento_detalle.html` y
  `foros/templates/agenda/cita_detalle.html` ramifican por
  `todo_el_dia` también en el fin.
- `foros/templates/_htmx.html` contiene el `<script>` de HTMX;
  `base_app.html` y `dashboard.html` lo incluyen en el bloque `htmx`.
- Tests: en `foros/agenda/tests/test_views.py`, `test_calendario.py` y
  `test_api.py`.

## Criterio de aceptación

- Un día del calendario abre la lista mostrando sus fechas en el
  formulario; filtrar las conserva; “Limpiar fechas” las quita sin perder
  el resto de los filtros.
- Un evento o cita de todo el día no muestra hora en ningún detalle.
- El dashboard carga HTMX y la navegación del calendario sigue funcionando
  sin JS.
- Suite completa, `ruff`, `mypy`, `check` y `makemigrations --check`
  limpios.
