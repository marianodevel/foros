# Tipo de usuario Cliente — diseño

## Intención

Agregar el **tipo de usuario `Cliente`** (`User.tipo = "cliente"`), vinculado a un `Contacto` de tipo `cliente` del mismo estudio, con acceso estrictamente limitado a las causas en las que esté vinculado y **expresamente autorizado** por un Administrador o Abogado del estudio.

## Modelo de datos

### `foros.users.models.User`
- `tipo`: `CharField(choices=TipoUsuario, default="miembro", db_index=True)` (`"miembro"` | `"cliente"`).
- `contacto`: `OneToOneField("contactos.Contacto", null=True, blank=True, on_delete=SET_NULL, related_name="usuario_portal", limit_choices_to={"tipo": "cliente"})`.
- `expira_en`: `DateTimeField(null=True, blank=True, db_index=True)`. Para cuentas `cliente`, se fija por defecto a `CLIENTE_TTL_HORAS_DEFECTO` (**24 horas**, configurable vía `DJANGO_CLIENTE_TTL_HORAS_DEFECTO`); para miembros del estudio siempre es `None`.
- Propiedad `es_cliente`: `self.tipo == TipoUsuario.CLIENTE`.
- Propiedad `esta_expirado`: `True` si es `cliente` y `expira_en <= timezone.now()`.
- Ciclo de vida y purga automática:
  - Al vencer, `permisos_efectivos()` devuelve `frozenset()` (bloqueo inmediato incluso con token DRF).
  - `ExpiracionUsuarioClienteMiddleware` cierra la sesión y elimina físicamente la cuenta ante la primera petición web.
  - `AccountAdapter.authenticate()` rechaza y elimina físicamente una cuenta cliente expirada al intentar iniciar sesión.
  - La tarea Celery `users.purgar_clientes_expirados` (programada cada 15 minutos en `CELERY_BEAT_SCHEDULE`), el comando `manage.py purgar_clientes_expirados` y la apertura del listado `/estudio/usuarios/` eliminan físicamente las cuentas vencidas sin afectar `Contacto`, `Causa` ni `CausaContacto`.
- Defensa en profundidad:
  - Un usuario `cliente` no puede ser `is_superuser` ni tener un rol administrador.
  - `permisos_efectivos()` devuelve siempre `frozenset({"causas.ver"})` si está activo (o vacío si está inactivo), ignorando `permisos_extra`, `permisos_denegados` y cambios en el rol.
  - `es_administrador_estudio()` devuelve siempre `False` para clientes.
  - `contacto` debe pertenecer al mismo `estudio` y tener `tipo == "cliente"`.

### `foros.core.models.CausaContacto`
- `autorizado_portal`: `BooleanField(default=False, db_index=True)`.
- `autorizado_por`: `ForeignKey(AUTH_USER_MODEL, null=True, blank=True, on_delete=SET_NULL, related_name="+")`.
- `autorizado_en`: `DateTimeField(null=True, blank=True)`.

Estar vinculado como contacto en una causa **no otorga acceso** hasta que se active expresamente `autorizado_portal = True`.

### Catálogo y roles (`foros/users/permisos_catalogo.py`)
- Nuevo permiso `causas.autorizar_clientes` ("Autorizar acceso de clientes a causas"), incluido por defecto en `Administrador` y `Abogado` (no en `Asistente`, `Lectura` ni `Cliente`).
- Nuevo rol predefinido `Cliente` (`es_administrador=False`, `permisos=["causas.ver"]`).

## Reglas de acceso y alcance

### `causas_visibles(usuario)`
- Para un `cliente`: requiere `CAUSAS_VER` y `contacto_id`. Devuelve únicamente causas del mismo `estudio` donde exista `CausaContacto(contacto_id=usuario.contacto_id, contacto__tipo="cliente", autorizado_portal=True)`.
- Para un miembro del estudio: mantiene el filtro actual por `estudio_id`.

### Qué ve un usuario `Cliente`
- Redirigido a `/causas/` desde `/` y `/dashboard/`.
- En la navbar: sin `Resumen`, `Tablero`, `Agenda`, `Contactos`, `SIPED` ni `Estudio`; en el perfil sin `Cuentas externas`.
- En `/causas/<pk>/`: datos generales (número, carátula, tipo, estado, juzgado y organismo en texto plano, secretaría, último movimiento), **movimientos de SIPED** (sin enlaces de descarga interna ni intranet) y **eventos** (texto plano, sin enlace a agenda).
- Ocultos y bloqueados: `causa.notas`, `sistema`/`referencia_externa`, responsables, pestaña `Pendientes`/tablero, pestaña `Contactos`, creación/edición/eliminación de causas, `/tablero/`, `/agenda/`, `/contactos/`, `/estudio/`.
- En API DRF: `CausaViewSet` usa `CausaClienteSerializer` (sin `notas`, `sistema`, `referencia_externa`). `CausaContactoSerializer` marca `autorizado_portal` como solo lectura; la autorización se gestiona únicamente vía `POST /api/causa-contactos/<pk>/autorizar/` con permiso `causas.autorizar_clientes`.

## Gestión de autorización y alta de clientes

- En la pestaña **Contactos** de una causa, los vínculos de tipo `cliente` muestran badge (`Autorizado` / `Sin acceso` y estado de cuenta de portal) y, para usuarios con `causas.autorizar_clientes`, botón HTMX `POST` (`Autorizar acceso` / `Revocar acceso`).
- En `/estudio/usuarios/`, el formulario permite elegir `tipo` (`Miembro del estudio` o `Cliente`) y, para clientes, seleccionar un `Contacto(tipo="cliente")` disponible del mismo estudio.

## Criterios de aceptación

- [x] `User.tipo` y `User.contacto` (1:1 a contacto `cliente` del mismo estudio), rol predefinido `Cliente` y permiso `causas.autorizar_clientes` en `Administrador` y `Abogado`.
- [x] Un `Cliente` no puede escalar privilegios (ni superusuario, ni rol admin, ni `permisos_extra`).
- [x] Estar vinculado por `CausaContacto` con `autorizado_portal=False` no da acceso en web ni API (`404`).
- [x] Al autorizar (`core:causa_contacto_autorizar` o `/api/causa-contactos/<pk>/autorizar/`), el `Cliente` ve datos generales, movimientos SIPED y eventos, pero no `notas`, `pendientes`, `contactos`, `sistema` ni enlaces internos.
- [x] Al revocar o desvincular el contacto, el `Cliente` pierde acceso inmediatamente (`404`).
- [x] `Asistente` y `Lectura` reciben `403` al intentar autorizar o revocar.
- [x] No se permite autorizar contactos que no sean de tipo `cliente`.
- [x] `Cliente` redirige a `/causas/` desde `/` y `/dashboard/` y recibe `403` en los demás módulos.
- [x] Aislamiento estricto entre estudios para clientes y contactos.
- [x] Cuentas cliente tienen TTL por defecto de 24 horas (configurable al crear/editar en `/estudio/usuarios/`), se bloquean de inmediato al vencer y se eliminan físicamente (middleware, login, tarea Celery, comando y apertura de `/estudio/usuarios/`).
- [x] Suite completa de tests, `manage.py check`, `makemigrations --check --dry-run` y `ruff` limpios.
