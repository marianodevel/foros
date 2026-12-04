# Agenda: cierre de menores — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cerrar los cinco puntos menores de la agenda: fechas visibles en el filtro, presentación de todo el día, HTMX real en el dashboard y la cobertura de tests faltante.

**Architecture:** Cambios acotados sobre la app `foros/agenda`: la vista de lista expone `desde`/`hasta` y un rango honesto; las plantillas de detalle ramifican por `todo_el_dia`; un partial `_htmx.html` centraliza el script que ya usan `base_app.html` y ahora también el dashboard; los tests de borde y de API fijan comportamiento existente. Sin migraciones ni cambios de modelo.

**Tech Stack:** Django 6.0.5, DRF 3.17.1, HTMX 1.9.10, pytest, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-03-agenda-menores-design.md`

## Global Constraints

- UI y mensajes en español; el proyecto usa `LANGUAGE_CODE = "es-ar"` y zona `America/Argentina/Buenos_Aires`.
- Todos los tests se ejecutan con Docker: `docker compose -f docker-compose.local.yml run --rm django pytest`.
- `ruff` y `ruff format` deben quedar limpios antes de cada commit.
- Navegación del calendario con links reales (`href`) y mejora progresiva con HTMX.
- No se toca el modelo `Evento`/`Cita` ni se agregan migraciones.
- Acceso a datos sólo a través de `foros/core/permisos.py`.

## Review Focus

1. **Día del calendario con fechas en la URL**: la lista muestra “Desde” y “Hasta” precargados, el Rango visible no dice “Pendientes” cuando las fechas mandan, y “Limpiar fechas” conserva los demás filtros.
2. **Actividad 31/12 23:30 local**: cuenta en diciembre y no en enero, tanto en el calendario como agrupada en la lista.
3. **Todo el día**: ningún detalle (evento, cita o causa) muestra una hora sin sentido.
4. **HTMX en el dashboard**: el script se carga y la navegación de mes sigue funcionando por URL sin JS.
5. **Rango por defecto y API**: cancelados ocultos por defecto; update/delete y filtros `desde`/`hasta`/`q` de la API cubiertos por tests.

---

### Task 0: Preparar la rama

**Files:**
- Ninguno.

- [ ] **Step 1: Crear la rama desde `main`**

```bash
git switch main
git switch -c feat/agenda-menores
```

- [ ] **Step 2: Verificar árbol limpio**

Run: `git status --short`
Expected: sin salida (el spec sin commitear se agrega en Task 6; si aparece, commitearlo antes).

---

### Task 1: Filtro de fechas visible

**Files:**
- Modify: `foros/agenda/views.py` (`agenda_lista`)
- Modify: `foros/templates/agenda/lista.html`
- Test: `foros/agenda/tests/test_views.py`

**Interfaces:**
- Consumes: `parsear_fecha(valor)` de `foros/agenda/fechas.py`.
- Produces: contexto de `agenda/lista.html` con `desde` y `hasta` (`datetime.date | None`) y `rango` ya resuelto al valor efectivo.

- [ ] **Step 1: Escribir los tests que fallan**

En `foros/agenda/tests/test_views.py`, agregar:

```python
def test_dia_del_calendario_precarga_las_fechas(client, user, causa: Causa) -> None:
    objetivo = _en_dias(3)
    Evento.objects.create(causa=causa, titulo="Ese día", inicio=objetivo)
    client.force_login(user)
    fecha = timezone.localtime(objetivo).date().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {"desde": fecha, "hasta": fecha},
    )

    contenido = respuesta.content.decode()
    assert 'name="desde"' in contenido
    assert f'value="{fecha}"' in contenido
    assert 'name="hasta"' in contenido
    # Las fechas mandan sobre el rango: el select no puede decir "Pendientes".
    assert '<option value="todas" selected' in contenido
    assert "Limpiar fechas" in contenido


def test_limpiar_fechas_conserva_los_demas_filtros(
    client,
    user,
    causa: Causa,
) -> None:
    client.force_login(user)
    fecha = timezone.localdate().isoformat()

    respuesta = client.get(
        reverse("agenda:lista"),
        {
            "desde": fecha,
            "hasta": fecha,
            "tipo": "eventos",
            "q": "Audi",
        },
    )

    contenido = respuesta.content.decode()
    assert 'id="quitar-fechas"' in contenido
    assert "tipo=eventos" in contenido
    assert "q=Audi" in contenido
```

- [ ] **Step 2: Correr los tests para verlos fallar**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_views.py::test_dia_del_calendario_precarga_las_fechas \
  foros/agenda/tests/test_views.py::test_limpiar_fechas_conserva_los_demas_filtros -q
```

Expected: FAIL; no aparece `name="desde"` ni `Limpiar fechas`.

- [ ] **Step 3: Exponer las fechas y el rango efectivo en la vista**

En `agenda_lista`, reemplazar el cálculo de `rango_efectivo` por:

```python
# Un filtro explícito de estado o de fechas manda sobre el rango por defecto.
rango_efectivo = "todas" if rango == "pendientes" and (estado or desde or hasta) else rango
```

Usar `rango_efectivo` tanto para `_filtrar_por_rango` como para el contexto:

```python
"rango": rango_efectivo,
"desde": desde,
"hasta": hasta,
```

- [ ] **Step 4: Agregar los campos y el link de limpieza en `lista.html`**

Dentro del `<form>` existente, después del `<div>` del botón “Filtrar”, agregar:

```html
<div class="col-sm-3">
  <label class="form-label small mb-1" for="desde">Desde</label>
  <input class="form-control" type="date" id="desde" name="desde"
         value="{{ desde|date:'Y-m-d' }}" />
</div>
<div class="col-sm-3">
  <label class="form-label small mb-1" for="hasta">Hasta</label>
  <input class="form-control" type="date" id="hasta" name="hasta"
         value="{{ hasta|date:'Y-m-d' }}" />
</div>
<div class="col-sm-3 d-flex align-items-end">
  {% if desde or hasta %}
    <a id="quitar-fechas" class="btn btn-link px-0"
       href="{% querystring desde=None hasta=None %}">Limpiar fechas</a>
  {% endif %}
</div>
```

- [ ] **Step 5: Correr los tests para verlos pasar**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_views.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add foros/agenda/views.py foros/templates/agenda/lista.html foros/agenda/tests/test_views.py
git commit -m "feat(agenda): mostrar y conservar el filtro de fechas en la lista"
```

---

### Task 2: Todo el día sin hora en los detalles

**Files:**
- Modify: `foros/templates/core/causa_detalle.html`
- Modify: `foros/templates/agenda/evento_detalle.html`
- Modify: `foros/templates/agenda/cita_detalle.html`
- Test: `foros/agenda/tests/test_views.py`

**Interfaces:**
- Consumes: campo booleano `todo_el_dia` de `Evento` y `Cita`.
- Produces: ninguna interfaz nueva.

- [ ] **Step 1: Escribir los tests que fallan**

Agregar en `foros/agenda/tests/test_views.py`:

```python
def _actividad_todo_el_dia(anio: int, mes: int) -> tuple:
    inicio = datetime(anio, mes, 10, 0, 0, tzinfo=timezone.get_current_timezone())
    fin = datetime(anio, mes, 11, 0, 0, tzinfo=timezone.get_current_timezone())
    return inicio, fin


def test_evento_todo_el_dia_no_muestra_hora(client, user, causa: Causa) -> None:
    inicio, fin = _actividad_todo_el_dia(2026, 12)
    evento = Evento.objects.create(
        causa=causa,
        titulo="Feriado",
        inicio=inicio,
        fin=fin,
        todo_el_dia=True,
    )
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:evento_detalle", args=[evento.pk]),
    ).content.decode()

    assert "10 de diciembre de 2026" in contenido
    assert "00:00" not in contenido


def test_cita_todo_el_dia_no_muestra_hora(client, user) -> None:
    inicio, fin = _actividad_todo_el_dia(2026, 12)
    cita = Cita.objects.create(
        titulo="Trámite",
        inicio=inicio,
        fin=fin,
        todo_el_dia=True,
    )
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:cita_detalle", args=[cita.pk]),
    ).content.decode()

    assert "10 de diciembre de 2026" in contenido
    assert "00:00" not in contenido


def test_causa_no_muestra_hora_en_evento_de_todo_el_dia(
    client,
    user,
    causa: Causa,
) -> None:
    inicio, fin = _actividad_todo_el_dia(2026, 12)
    Evento.objects.create(
        causa=causa,
        titulo="Feriado",
        inicio=inicio,
        fin=fin,
        todo_el_dia=True,
    )
    client.force_login(user)

    contenido = client.get(
        reverse("core:causa_detalle", args=[causa.pk]),
    ).content.decode()

    assert "10/12/2026" in contenido
    assert "00:00" not in contenido
```

Agregar `from datetime import datetime` junto a `from datetime import timedelta` en ese archivo.

- [ ] **Step 2: Correr los tests para verlos fallar**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_views.py -k todo_el_dia -q
```

Expected: FAIL; aparece `00:00` en Fin (y en la tabla de la causa).

- [ ] **Step 3: Ramificar la presentación**

En `evento_detalle.html` y `cita_detalle.html`, reemplazar la fila “Fin” por:

```html
<dt class="col-sm-3">Fin</dt>
<dd class="col-sm-9">
  {% if evento.todo_el_dia %}
    {{ evento.fin|date:"l j \d\e F \d\e Y"|default:"—" }}
  {% else %}
    {{ evento.fin|date:"l j \d\e F \d\e Y, H:i"|default:"—" }}
  {% endif %}
</dd>
```

(usar `cita.` en `cita_detalle.html`).

En `core/causa_detalle.html`, reemplazar la celda de inicio:

```html
<td>
  {% if evento.todo_el_dia %}
    {{ evento.inicio|date:"j/m/Y" }}
  {% else %}
    {{ evento.inicio|date:"j/m/Y H:i" }}
  {% endif %}
</td>
```

- [ ] **Step 4: Correr los tests para verlos pasar**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_views.py -k todo_el_dia -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add foros/templates/core/causa_detalle.html \
  foros/templates/agenda/evento_detalle.html \
  foros/templates/agenda/cita_detalle.html \
  foros/agenda/tests/test_views.py
git commit -m "fix(agenda): no mostrar hora en actividades de todo el día"
```

---

### Task 3: HTMX compartido en el dashboard

**Files:**
- Create: `foros/templates/_htmx.html`
- Modify: `foros/templates/base_app.html`
- Modify: `foros/templates/pages/dashboard.html`
- Test: `foros/agenda/tests/test_calendario.py`

**Interfaces:**
- Produces: partial `_htmx.html` que sólo contiene el `<script>` de HTMX; `base_app.html` y `pages/dashboard.html` lo incluyen en `{% block htmx %}`.

- [ ] **Step 1: Escribir los tests que fallan**

Agregar en `foros/agenda/tests/test_calendario.py`:

```python
def test_dashboard_carga_htmx(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("dashboard")).content.decode()

    assert "htmx.org@1.9.10" in contenido


def test_paginas_de_la_app_cargan_htmx(client, user) -> None:
    client.force_login(user)

    contenido = client.get(reverse("agenda:lista")).content.decode()

    assert "htmx.org@1.9.10" in contenido
```

- [ ] **Step 2: Correr los tests para verlos fallar**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_calendario.py::test_dashboard_carga_htmx \
  foros/agenda/tests/test_calendario.py::test_paginas_de_la_app_cargan_htmx -q
```

Expected: el del dashboard FAIL; el de la lista PASS (ya lo carga `base_app.html`).

- [ ] **Step 3: Crear el partial y usarlo**

Crear `foros/templates/_htmx.html` con el script que hoy está en `base_app.html`:

```html
<script defer
        src="https://unpkg.com/htmx.org@1.9.10"
        integrity="sha384-D1Kt99CQMDuVetoL1lrYwg5t+9QdHe7NLX/SoJYkXDFfX37iInKRy5xLSi8nO7UC"
        crossorigin="anonymous"
        referrerpolicy="no-referrer"></script>
```

En `base_app.html`, reemplazar el bloque `htmx` por:

```html
{% block htmx %}{% include "_htmx.html" %}{% endblock htmx %}
```

En `pages/dashboard.html`, agregar el mismo bloque (por ejemplo, antes de `{% block content %}`):

```html
{% block htmx %}{% include "_htmx.html" %}{% endblock htmx %}
```

- [ ] **Step 4: Correr los tests para verlos pasar**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_calendario.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add foros/templates/_htmx.html foros/templates/base_app.html \
  foros/templates/pages/dashboard.html foros/agenda/tests/test_calendario.py
git commit -m "feat(agenda): cargar HTMX en el dashboard y compartir el partial"
```

---

### Task 4: Tests de borde del calendario y de la lista

**Files:**
- Test: `foros/agenda/tests/test_calendario.py`
- Test: `foros/agenda/tests/test_views.py`

**Interfaces:**
- Ninguna interfaz nueva; fija comportamiento existente.

- [ ] **Step 1: Escribir los tests**

En `test_calendario.py`, agregar:

```python
def test_ultimo_dia_del_mes_a_las_23_30_cuenta_en_diciembre(
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Nochevieja",
        inicio=_local(2026, 12, 31, hora=23, minuto=30),
    )

    diciembre = construir_mes(2026, 12, user)
    enero = construir_mes(2027, 1, user)
    celdas_diciembre = {
        celda["fecha"].isoformat(): celda
        for semana in diciembre["semanas"]
        for celda in semana
    }
    celdas_enero = {
        celda["fecha"].isoformat(): celda
        for semana in enero["semanas"]
        for celda in semana
    }

    assert celdas_diciembre["2026-12-31"]["cantidad"] == 1
    assert celdas_enero["2027-01-01"]["cantidad"] == 0
```

Extender el helper `_local` con `minuto: int = 0` y pasarlo a `datetime(...)`. A las 23:30 locales del 31/12, el instante se guarda como 2027-01-01 02:30 UTC; el test fija que la agrupación local lo deja en diciembre.

```python
def test_navegacion_de_diciembre_a_enero_por_url(
    client,
    user,
    causa: Causa,
) -> None:
    Evento.objects.create(causa=causa, titulo="Fin de año", inicio=_local(2026, 12, 31))
    client.force_login(user)

    diciembre = client.get(reverse("dashboard"), {"mes": "2026-12"})
    contenido = diciembre.content.decode()
    assert "?mes=2027-01" in contenido
    assert "Diciembre 2026" in contenido

    enero = client.get(reverse("dashboard"), {"mes": "2027-01"})
    assert "Enero 2027" in enero.content.decode()
```

En `test_views.py`:

- Agregar una cita cancelada al test `test_por_defecto_muestra_vencidos_pendientes_y_esconde_cumplidos` y afirmar que no aparece; renombrarlo a `..._esconde_cumplidos_y_cancelados`.
- Agregar:

```python
def test_lista_agrupa_por_dia_local_un_evento_de_23_30(
    client,
    user,
    causa: Causa,
) -> None:
    inicio = datetime(2026, 12, 31, 23, 30, tzinfo=timezone.get_current_timezone())
    Evento.objects.create(causa=causa, titulo="Nochevieja", inicio=inicio)
    client.force_login(user)

    contenido = client.get(
        reverse("agenda:lista"),
        {"rango": "todas"},
    ).content.decode()

    assert 'data-fecha="2026-12-31"' in contenido
    assert 'data-fecha="2027-01-01"' not in contenido
```

(requiere `from datetime import datetime`, que ya se agregó en Task 2).

- [ ] **Step 2: Correr los tests**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_calendario.py foros/agenda/tests/test_views.py -q
```

Expected: PASS. Son tests de fijación; si alguno falla, el comportamiento no es el esperado y hay que corregir la implementación, no el test.

- [ ] **Step 3: Commit**

```bash
git add foros/agenda/tests/test_calendario.py foros/agenda/tests/test_views.py
git commit -m "test(agenda): cubrir bordes de mes, zona horaria y cancelados"
```

---

### Task 5: Tests de API (update, delete y filtros)

**Files:**
- Test: `foros/agenda/tests/test_api.py`

**Interfaces:**
- Consumes: rutas `api:evento-detail` (`PATCH`/`DELETE`) y filtros existentes en `foros/agenda/api/views.py`.

- [ ] **Step 1: Escribir los tests**

Agregar en `foros/agenda/tests/test_api.py`:

```python
def test_actualizar_evento_registra_actualizado_por(
    api_client,
    user,
    causa: Causa,
) -> None:
    evento = Evento.objects.create(
        causa=causa,
        titulo="Original",
        inicio="2026-12-02T10:00-03:00",
    )
    api_client.force_authenticate(user)

    respuesta = api_client.patch(
        reverse("api:evento-detail", args=[evento.pk]),
        {"titulo": "Corregido"},
        format="json",
    )

    assert respuesta.status_code == 200  # noqa: PLR2004
    evento.refresh_from_db()
    assert evento.titulo == "Corregido"
    assert evento.actualizado_por == user


def test_eliminar_evento(api_client, user, causa: Causa) -> None:
    evento = Evento.objects.create(
        causa=causa,
        titulo="Para borrar",
        inicio="2026-12-02T10:00-03:00",
    )
    api_client.force_authenticate(user)

    respuesta = api_client.delete(reverse("api:evento-detail", args=[evento.pk]))

    assert respuesta.status_code == 204  # noqa: PLR2004
    assert not Evento.objects.filter(pk=evento.pk).exists()


def test_filtra_eventos_por_fechas_y_texto(api_client, user, causa: Causa) -> None:
    Evento.objects.create(
        causa=causa,
        titulo="Audiencia inicial",
        inicio="2026-12-02T10:00-03:00",
    )
    Evento.objects.create(
        causa=causa,
        titulo="Reunión de prueba",
        inicio="2026-12-10T10:00-03:00",
    )
    api_client.force_authenticate(user)

    por_fecha = api_client.get(
        reverse("api:evento-list"),
        {"desde": "2026-12-05", "hasta": "2026-12-15"},
    )
    por_texto = api_client.get(reverse("api:evento-list"), {"q": "audien"})

    assert [r["titulo"] for r in por_fecha.json()["results"]] == ["Reunión de prueba"]
    assert [r["titulo"] for r in por_texto.json()["results"]] == ["Audiencia inicial"]
```

- [ ] **Step 2: Correr los tests**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest \
  foros/agenda/tests/test_api.py -q
```

Expected: PASS. Si `actualizado_por` no se registra o el delete falla, corregir `foros/agenda/api/views.py`, no el test.

- [ ] **Step 3: Commit**

```bash
git add foros/agenda/tests/test_api.py
git commit -m "test(agenda): cubrir update, delete y filtros de la API"
```

---

### Task 6: Verificación final y commit del spec

**Files:**
- Add: `docs/superpowers/specs/2026-12-03-agenda-menores-design.md`

- [ ] **Step 1: Verificación completa**

Run:

```bash
docker compose -f docker-compose.local.yml run --rm django pytest -q
docker compose -f docker-compose.local.yml run --rm django ruff check foros
docker compose -f docker-compose.local.yml run --rm django ruff format --check foros
docker compose -f docker-compose.local.yml run --rm django mypy --no-incremental foros/agenda foros/core
docker compose -f docker-compose.local.yml run --rm django python ./manage.py check
docker compose -f docker-compose.local.yml run --rm django python ./manage.py makemigrations --check --dry-run
```

Expected: suite completa en verde; `ruff` y `ruff format --check` sin errores; `mypy` sin issues; `check` sin issues; `No changes detected`.

- [ ] **Step 2: Commit del spec**

```bash
git add docs/superpowers/specs/2026-12-03-agenda-menores-design.md
git commit -m "docs(agenda): diseño del cierre de menores"
```

- [ ] **Step 3: Revisión final**

Despachar un revisor de contexto fresco sobre `git diff main..HEAD` contra el spec, con foco en los cinco puntos de Review Focus. Aplicar críticos/importantes con RED→GREEN y volver a correr la suite.
