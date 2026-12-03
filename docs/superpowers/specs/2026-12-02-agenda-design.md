# Agenda: eventos de causa y citas — diseño

## Intención

El estudio ya tiene causas y contactos. Falta lo que ordena el día a día:
saber qué audiencias, vencimientos y plazos se vienen, y qué citas hay
agendadas. Sin eso, la causa es un expediente muerto y el abogado depende de
su memoria o de una libreta.

La agenda resuelve dos cosas distintas, y el diseño las mantiene separadas:

- **Evento**: siempre cuelga de una causa. Es un audiencia, vencimiento o
  plazo procesal. No existe sin causa.
- **Cita**: es independiente. Una reunión con un cliente, un trámite, una
  entrevista. Puede mencionar un contacto, pero no una causa.

Los recordatorios (avisos antes del vencimiento) quedan para la etapa
siguiente. Esta etapa deja los datos y las pantallas; el widget de
recordatorios del dashboard sigue como está.

## Objetivos

- Registrar eventos de causa y citas independientes, con fecha y hora.
- Ver la agenda como una lista única ordenada por fecha, agrupada por día y
  filtrable.
- Convertir el calendario del dashboard (hoy un dibujo en JavaScript) en un
  calendario con datos reales del mes, navegable y enlazado a la lista.
- CRUD completo por pantalla y por API.
- Mantener la regla vigente: todo el estudio ve todo; los permisos se
  resuelven en un solo lugar.

## No objetivos

- Recordatorios, notificaciones y tareas programadas. Etapa siguiente.
- Recurrencia, adjuntos, invitaciones, integración con calendarios externos.
- Sincronizar fechas desde SIPED u otro sistema externo.
- Una pantalla de calendario mensual a página completa. El calendario del
  dashboard y la lista cubren la necesidad; si más adelante hace falta, se
  agrega sin cambiar los modelos.
- Editar los tipos de evento desde la interfaz. Son una lista fija por ahora.

## Anti-objetivos

- Una cita con causa o un evento sin causa. Si aparece esa necesidad, es un
  cambio de concepto, no un campo opcional.
- Un calendario que dibuje el navegador con datos traídos por JavaScript: sin
  links reales, sin HTML accesible y sin funcionar sin JS.

## Restricciones

- Django 6.0.5, HTMX 1.9.10, django-crispy-forms 2.6, DRF 3.17.1.
- Zona horaria `America/Argentina/Buenos_Aires`, `USE_TZ = True`. Las fechas
  se guardan en UTC y se muestran y agrupan en hora local.
- App nueva `foros/agenda`, registrada en `LOCAL_APPS`.
- Patrones existentes: `RegistroAuditado`, `FormularioBase` (crispy),
  vistas función con `@login_required`, partials de Django 6
  (`{% partialdef %}` + `render("tpl#partial")`), `_paginacion.html` con
  `{% querystring %}`.
- Español en modelos, mensajes y pantallas.
- Tests con Docker (`docker compose ... run --rm django pytest`).

## Enfoques considerados

**A. Dos modelos con base abstracta (elegido).** `Evento` y `Cita` son tablas
separadas que heredan de una `Actividad` abstracta con título, inicio, fin,
estado y notas. Cada uno agrega lo suyo: el evento, la causa y el tipo; la
cita, el lugar y el contacto opcional. La lista mezcla ambas por fecha.

**B. Una sola tabla `Actividad` con `causa` opcional.** Menos código, pero
permite citas con causa y eventos sin causa: exactamente lo que el dominio
separa. Se descartó.

**C. Mantener el calendario en JavaScript y alimentarlo con JSON.** Más
JavaScript, sin links reales ni HTML accesible. Se descartó.

## Diseño

### Modelos (`foros/agenda/models.py`)

Constantes en `foros/agenda/constants.py`:

- `TipoEvento`: `audiencia`, `vencimiento`, `plazo`, `otro`.
- `EstadoActividad`: `pendiente`, `cumplido`, `cancelado`.

`Actividad(RegistroAuditado)` abstracta:

| Campo | Tipo | Detalle |
|---|---|---|
| `titulo` | `CharField(200)` | obligatorio |
| `inicio` | `DateTimeField(db_index=True)` | obligatorio |
| `fin` | `DateTimeField(null=True, blank=True)` | opcional |
| `todo_el_dia` | `BooleanField(default=False)` | sólo afecta la presentación |
| `estado` | `CharField(choices=EstadoActividad)` | default `pendiente` |
| `notas` | `TextField(blank=True)` | |

`Meta.ordering = ["inicio"]`. `__str__` devuelve el título.
`clean()` valida que `fin` sea posterior a `inicio` cuando existe.

`Evento(Actividad)`:

- `causa`: FK a `core.Causa`, `CASCADE`, `related_name="eventos"`.
- `tipo`: `CharField(choices=TipoEvento)`, default `otro`.

`Cita(Actividad)`:

- `contacto`: FK a `contactos.Contacto`, `SET_NULL`, `null=True`,
  `blank=True`, `related_name="citas"`.
- `lugar`: `CharField(200, blank=True)`.

No se agregan constraints de unicidad: dos audiencias el mismo día a la misma
hora son válidas (y el solapamiento no se valida en esta etapa).

`todo_el_dia` no cambia el almacenamiento: la fecha y hora se guardan como se
ingresaron y la pantalla muestra sólo la fecha. Se documenta así para no
inventar una normalización que después haya que deshacer.

### Reglas de acceso (`foros/core/permisos.py`)

Se agregan `eventos_visibles(usuario)` y `citas_visibles(usuario)` con la misma
regla que causas y contactos: autenticado ve todo, anónimo no ve nada. Las
vistas usan esas funciones, nunca `Evento.objects` directo.

### Pantallas

Navegación: ítem **Agenda** en `base.html` entre Dashboard y Causas. La
tarjeta Agenda del inicio deja de estar deshabilitada y enlaza a la lista.

**Lista `/agenda/`**

- Filtros: rango (`pendientes` por defecto, `hoy`, `semana`, `mes`, `todas`),
  tipo (`todos`, `eventos`, `citas`), causa, estado y búsqueda por título.
- **`pendientes` (por defecto)**: todo lo que tiene `estado=pendiente`, sin
  límite de fechas, ascendente. Así lo vencido sin cumplir aparece primero y
  no se esconde; lo cumplido y lo cancelado sólo se ve eligiendo otro rango o
  el filtro de estado.
- `hoy`: el día de hoy; `semana`: hoy más 6 días; `mes`: el mes calendario de
  hoy; `todas`: sin límite. Estos rangos no filtran por estado: muestran lo
  que haya en la ventana y el filtro de estado lo acota.
- Todos los rangos filtran por `inicio`; `fin` es una duración, no un evento
  de varios días. Un rango de fechas nunca parte una actividad.
- También acepta `desde`/`hasta` (YYYY-MM-DD, inclusivos, en hora local) para
  el link de un día del calendario; pisan al rango.
- Orden ascendente por `inicio`; agrupada por día con encabezado
  ("Miércoles 2 de diciembre").
- Cada fila: hora (u "Todo el día"), título, tipo o "Cita", estado, causa o
  contacto, y link al detalle.
- Paginación de 20 sobre la lista mezclada; HTMX devuelve sólo el partial
  `#tabla-agenda`.

La mezcla se hace en Python: se traen los dos querysets ya filtrados y
ordenados, se encadenan y se pagina la lista resultante. Con el volumen de un
estudio es correcto y simple; si la agenda crece a decenas de miles de filas,
se reemplaza por un `UNION` en SQL sin cambiar pantallas ni modelos.

**Alta y edición**

- `/agenda/eventos/nuevo/` y `/agenda/eventos/<pk>/editar/`, con
  `EventoForm`. Acepta `?causa=<pk>` para precargar la causa desde el detalle
  de la causa.
- `/agenda/citas/nueva/` y `/agenda/citas/<pk>/editar/`, con `CitaForm`.
- Formularios crispy con `FormularioBase`. `inicio` y `fin` usan
  `datetime-local`; `fin` es opcional.
- Detalle de evento y de cita con los datos, el vínculo (causa o contacto) y
  los botones Editar/Eliminar.
- Baja con confirmación en una pantalla compartida
  (`agenda/confirmar_eliminar.html`).
- Mensajes de éxito/error con `django.contrib.messages`, como en el resto.

**Detalle de causa**

Se agrega una sección "Eventos" en `core/causa_detalle.html` con los eventos de
la causa ordenados por fecha y un botón "Nuevo evento" que precarga la causa.
`causa_detalle` suma `causa.eventos.all()` al contexto. No hay migración de
`core`.

### Calendario del dashboard

Se elimina el calendario en JavaScript (`static/js/dashboard.js` y su include).
En su lugar:

- `foros/agenda/calendario.py` arma el mes: etiqueta, mes anterior, mes
  siguiente y semanas de lunes a domingo con sus celdas (fecha, día, si
  pertenece al mes, si es hoy, actividades del día).
- `agenda/_calendario.html` renderiza el widget con las clases `cal-*` que ya
  existen en `dashboard.css`. Muestra eventos y citas de todos los estados:
  el punto y la cantidad de un día coinciden exactamente con lo que devuelve
  el link de ese día. Cada día con actividades lleva `aria-label` con la
  cantidad; el día entero enlaza a `/agenda/?desde=...&hasta=...`. Los días
  de los meses vecinos se ven atenuados y no muestran actividades.
- El mes viaja en `?mes=YYYY-MM`. Anterior y siguiente son links reales a
  `/dashboard/?mes=YYYY-MM`, así que el calendario funciona sin JavaScript;
  con HTMX se mejoran con `hx-get` a `agenda:calendario`,
  `hx-target="#calendario"` y `hx-swap="outerHTML"`.
- `dashboard_view` lee `?mes` (mes actual si falta o es inválido) y lo pasa
  como `calendario`.
- Los estilos se ajustan en `dashboard.css` (día con actividades, link, punto).
  El resto del widget no cambia.

### API (`foros/agenda/api/`)

- `EventoViewSet` y `CitaViewSet` con CRUD completo, registrados en
  `config/api_router.py` como `eventos` y `citas`.
- Serializers con `tipo_display`/`estado_display`, `causa`, `contacto`.
- Los serializers validan `fin > inicio`, porque DRF no llama a `clean()`.
- Filtros: ambos por `estado`, `desde`, `hasta` y `q` (título); eventos
  además por `causa` y `tipo`; citas además por `contacto`.
- `perform_create`/`perform_update` completan `creado_por`/`actualizado_por`.
- Permiso global `IsAuthenticated` (ya configurado).

### Admin

`EventoAdmin` y `CitaAdmin` con `list_display`, `list_filter`, búsqueda y
`autocomplete_fields` para causa y contacto.

### Refactor menor: `FormularioBase`

`FormularioBase` vive en `foros/contactos/forms.py` y ya lo importa
`foros/core/forms.py`. Es genérico y la agenda también lo necesita. Se mueve a
`foros/core/forms.py` y contactos lo importa desde ahí. No hay ciclo:
`core.forms` importa `contactos.models`, y `contactos.forms` importa
`core.forms`; `contactos.models` no importa formularios.

## Pruebas

- Modelos: `__str__`, orden por `inicio`, `fin` anterior a `inicio` inválido,
  `todo_el_dia` no altera fechas.
- Permisos: anónimo no ve eventos ni citas; autenticado ve todo.
- Lista: el rango por defecto muestra lo pendiente con lo vencido primero y
  esconde cumplidos y cancelados; agrupa por día; filtra por rango, tipo,
  causa y estado; HTMX devuelve sólo la tabla; un día del calendario abre ese
  día.
- Alta/edición/baja de evento con causa y de cita sin causa; evento sin causa
  no valida; cita con contacto opcional.
- Detalle de causa muestra sus eventos y el botón de alta precarga la causa.
- Calendario: el mes actual muestra las actividades del mes, la navegación
  cambia de mes por URL sin JavaScript y el link del día lleva a la lista
  filtrada con los mismos números.
- API: CRUD, autenticación requerida y filtros.
- Suite completa, `ruff`, `mypy` y `makemigrations --check` en verde.

## Riesgos y decisiones a revisar

- **Mezcla en Python**: simple y suficiente hoy; el punto de cambio está
  aislado en la vista de lista.
- **El rango por defecto esconde lo cumplido y lo cancelado**: es intencional,
  la agenda muestra lo que falta hacer; el historial está en `todas` o en el
  filtro de estado.
- **Zona horaria**: agrupar por `timezone.localtime(inicio).date()` evita
  corrimientos de un día.
- **Volumen del calendario**: una consulta por mes por cada modelo (dos en
  total), no una por día.
- **Tipos de evento fijos**: agregar uno es una línea; si el estudio necesita
  administrarlos, se convierten en tabla como `RolContacto`.
- **Recordatorios**: no se crea el modelo todavía. Cuando llegue, se vinculará
  a `Evento` y `Cita` por sus claves; no hace falta cambiar lo de esta etapa.

## Lo que queda a criterio de quien implementa

- Nombres exactos de los parámetros de filtro y textos de los estados vacíos.
- Diseño fino de las celdas del calendario y de la fila de la lista.
- Si el detalle y la edición comparten plantilla o no.
