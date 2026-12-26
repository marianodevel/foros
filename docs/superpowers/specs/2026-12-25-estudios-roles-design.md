# Estudios, roles y permisos — diseño

## Intención

Incorporar el modelo de **Estudios**, **Roles editables por estudio** y **permisos granulares** en `foros`, manteniendo:

- Aislamiento estricto de datos entre estudios en `core`, `contactos` y `agenda`.
- Visibilidad compartida dentro del mismo estudio (regida por permisos `*.ver` del módulo) y control de escritura/eliminación según permisos efectivos.
- Alta y baja lógica de usuarios gestionada por los administradores de cada estudio (con `ACCOUNT_ALLOW_REGISTRATION` deshabilitado por defecto).
- Separación total respecto de la autenticación externa de **SIPED** (`foros.siped`), salvo la asignación de `estudio` al espejar expedientes.

## Modelo de datos

### `foros.users.models.Estudio`
- `nombre`: `CharField(150)`
- `slug`: `SlugField(100, unique=True)`
- `activo`: `BooleanField(default=True)`
- `creado`, `actualizado`: timestamps
- Estudio por defecto: `slug="principal"`, `nombre="Estudio Principal"`.
- Al crearse un `Estudio`, genera automáticamente sus 4 roles predefinidos (`Administrador`, `Abogado`, `Asistente`, `Lectura`).

### `foros.users.models.RolEstudio`
- `estudio`: `ForeignKey(Estudio, on_delete=CASCADE, related_name="roles")`
- `nombre`: `CharField(100)` (único por estudio)
- `descripcion`: `CharField(255, blank=True)`
- `es_administrador`: `BooleanField(default=False)`
- `es_predefinido`: `BooleanField(default=False)`
- `permisos`: `JSONField(default=list, blank=True)` (códigos normalizados del catálogo)
- Si `es_administrador=True`, garantiza incluir los permisos de administración (`estudio.administrar_usuarios`, `estudio.administrar_roles`).

### `foros.users.models.User`
- `estudio`: `ForeignKey(Estudio, on_delete=PROTECT, related_name="usuarios")` (**obligatorio**, `null=False`)
- `rol`: `ForeignKey(RolEstudio, on_delete=PROTECT, related_name="usuarios")` (**obligatorio**, `null=False`, debe pertenecer al mismo `estudio`)
- `permisos_extra`: `JSONField(default=list, blank=True)`
- `permisos_denegados`: `JSONField(default=list, blank=True)` (sin superposición con `permisos_extra`)
- Métodos: `permisos_efectivos()`, `tiene_permiso(codigo)`, `es_administrador_estudio()`.

### Entidades de dominio con `estudio`
- `Causa` (`core`): `estudio` obligatorio (`PROTECT`); constraint `causa_unica_por_sistema` pasa a `(estudio, sistema, referencia_externa)`. Sus hijos (`CeldaTablero`, `Evento`, `CausaUsuario`, `CausaContacto`) heredan el aislamiento por `causa.estudio`.
- `Contacto` (`contactos`): `estudio` obligatorio (`PROTECT`); constraint `contacto_institucional_nombre_unico` pasa a `(estudio, tipo, nombre)`.
- `Cita` (`agenda`): `estudio` obligatorio (`PROTECT`).
- `SistemaExterno` y `RolContacto` permanecen como catálogos globales.

## Catálogo de permisos (`foros/users/permisos_catalogo.py`)

| Módulo | Códigos |
|---|---|
| Causas | `causas.ver`, `causas.crear`, `causas.editar`, `causas.eliminar` |
| Tablero | `tablero.ver`, `tablero.editar` |
| Agenda | `agenda.ver`, `agenda.crear`, `agenda.editar`, `agenda.eliminar` |
| Contactos | `contactos.ver`, `contactos.crear`, `contactos.editar`, `contactos.eliminar` |
| Estudio | `estudio.administrar_usuarios`, `estudio.administrar_roles` |

### Roles predefinidos por estudio
- **Administrador** (`es_administrador=True`): todos los permisos.
- **Abogado**: todos los permisos de `causas`, `tablero`, `agenda` y `contactos` (sin `estudio.*`).
- **Asistente**: `ver`, `crear`, `editar` en `causas`/`agenda`/`contactos`, y `tablero.ver`/`tablero.editar` (sin `eliminar` ni `estudio.*`).
- **Lectura**: `causas.ver`, `tablero.ver`, `agenda.ver`, `contactos.ver`.

### Permisos efectivos
- Usuario inactivo: `frozenset()`.
- Superusuario: todos los permisos válidos.
- Resto: `(rol.permisos | (permisos_admin if rol.es_administrador) | permisos_extra) - permisos_denegados`.

## Invariantes de seguridad

- **Último administrador activo:** un administrador activo no puede desactivarse a sí mismo ni perder su condición de administrador (por baja lógica, cambio de rol, `permisos_denegados`, cambio en `RolEstudio.es_administrador` o borrado) si es el único administrador activo de su estudio.
- **Coherencia de estudio:** el `rol` de un `User` debe pertenecer a su mismo `estudio`.
- **Aislamiento web y API:** las vistas web, formularios, DRF viewsets y el panel `/estudio/` filtran estrictamente por `request.user.estudio_id` y validan relaciones cross-estudio para prevenir IDOR.
- **Alta y baja lógica:** los administradores crean usuarios con contraseña inicial o dejando la contraseña vacía (crea `EmailAddress` verificado y dispara correo de restablecimiento/activación con `ResetPasswordForm`). La baja es lógica (`is_active=False`) para preservar auditoría.
- **Auto-registro:** `ACCOUNT_ALLOW_REGISTRATION` pasa a default `False`.

## Integración con SIPED (`foros/core/espejo.py`)

`foros.siped` conserva su autenticación y tablas desacopladas. Al espejar un `Expediente` en `Causa` (y su `Contacto` juzgado):
- Si existe una `CuentaExterna` activa para `(sistema, expediente.usuario_asignado)`, se usa el `estudio` del usuario dueño de esa cuenta (o el `estudio` explícito pasado desde `espejar_expedientes_de_cuenta`).
- En ausencia de cuenta vinculada, se usa `Estudio.obtener_por_defecto()`.
- Los `CausaUsuario` se vinculan únicamente dentro del `estudio` resuelto.

## Panel de administración del estudio (`/estudio/`)

- `GET /estudio/` → redirige a usuarios o roles según permisos.
- `GET /estudio/usuarios/`, `GET/POST /estudio/usuarios/nuevo/`, `GET/POST /estudio/usuarios/<pk>/editar/`, `POST /estudio/usuarios/<pk>/estado/`.
- `GET /estudio/roles/`, `GET/POST /estudio/roles/nuevo/`, `GET/POST /estudio/roles/<pk>/editar/`, `POST /estudio/roles/<pk>/eliminar/`.
- Protegido por `estudio.administrar_usuarios` y `estudio.administrar_roles` respectivamente.
- Templates en `foros/templates/users/estudio/` extendiendo `base.html`, en español, con checkboxes agrupados por módulo.

## Criterios de aceptación

- [x] Todo `User` tiene `estudio` y `rol` obligatorios; cada `Estudio` nace con los 4 roles predefinidos.
- [x] `permisos_efectivos()` combina rol base, `permisos_extra`, `permisos_denegados`, superusuario e inactividad correctamente.
- [x] El invariante de último administrador activo impide dejar un estudio sin administradores activos (baja, edición de rol, permisos denegados, cambio de `RolEstudio`, borrado) y prohíbe auto-desactivación.
- [x] Aislamiento estricto entre estudios en vistas web, formularios, API DRF y panel `/estudio/`.
- [x] Roles `Lectura`, `Asistente`, `Abogado` y `Administrador` aplicados en web y API.
- [x] `espejar_expediente` y `espejar_expedientes_de_cuenta` asignan `estudio` desde la cuenta externa (o el estudio por defecto).
- [x] `ACCOUNT_ALLOW_REGISTRATION` tiene default `False`.
- [x] Panel `/estudio/` operativo para alta (con clave o invitación por email), edición, baja lógica/reactivación y gestión de roles.
- [x] Suite completa de tests, `manage.py check`, `makemigrations --check --dry-run` y `ruff` en los archivos modificados/nuevos limpios.

## Verificación

```bash
docker compose -f docker-compose.local.yml run --rm django python ./manage.py makemigrations --check --dry-run
docker compose -f docker-compose.local.yml run --rm django python ./manage.py migrate
docker compose -f docker-compose.local.yml run --rm django python ./manage.py check
docker compose -f docker-compose.local.yml run --rm django pytest
.venv/bin/ruff check foros/users/ foros/core/ foros/contactos/ foros/agenda/ config/
```
