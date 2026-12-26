# Usuarios: correcciones de configuración — documento de trabajo

## Intención

Reunir y especificar las correcciones a los hallazgos detectados en la configuración de usuarios de Django (`foros.users`, `foros.core`, `config/settings/base.py`, `foros/templates/base.html`) para empezar a implementarlos en orden.

La autenticación de **SIPED** (`foros.siped`) es externa, independiente de `users.User`, y queda fuera del alcance de este documento.

## Hallazgos y correcciones propuestas

### 1. Navegación hacia el perfil y cuentas externas (`foros/templates/base.html`)

- **Estado actual:** En `foros/templates/base.html` (líneas 142-144), el nombre del usuario autenticado en la navbar es un `<span class="navbar-text">` sin enlace. Las rutas `users:detail` (`/users/<username>/`) y `core:cuentas` (`/cuentas/`) no tienen acceso visible desde la navegación principal (solo se llega tras el redirect post-login o por URL directa).
- **Propuesta:** Convertir el indicador de usuario autenticado en un enlace (o menú de usuario) hacia `users:detail` —y evaluar un acceso directo a `core:cuentas`—, manteniendo la consistencia visual y la accesibilidad de `navbar-foros`.
- **Archivos/tests impactados:** `foros/templates/base.html`, `foros/templates/users/user_detail.html`, tests de vistas/navegación.

### 2. Búsqueda de usuarios en Django Admin y `autocomplete_fields` (`foros/users/admin.py`)

- **Estado actual:** `UserAdmin.search_fields = ["name"]` no incluye `username` ni `email`. Como `CausaUsuarioInline` y `CuentaExternaAdmin` (`foros/core/admin.py`) usan `autocomplete_fields = ["usuario"]`, los usuarios sin `name` cargado no pueden encontrarse al buscar por `username` o `email`.
- **Propuesta:** Actualizar `search_fields = ["username", "name", "email"]` (y evaluar sumar `email` o `is_active` a `list_display` si aporta).
- **Archivos/tests impactados:** `foros/users/admin.py`, `foros/users/tests/test_admin.py` (ampliar `test_search` para cubrir búsqueda por `username`, `name` y `email`).

### 3. Restricción de visibilidad en `UserDetailView` (`foros/users/views.py`)

- **Estado actual:** `UserViewSet` (`/api/users/`) limita estrictamente el queryset a `id=request.user.id`, mientras que `UserDetailView` (`/users/<username>/`) permite a cualquier usuario autenticado ver el perfil básico (`username` y `name`) de otro usuario (solo oculta los botones de acción cuando `object != request.user`).
- **Decisión confirmada:** Cada usuario ve únicamente su propio perfil. Se restringe `UserDetailView.get_queryset()` a `pk=self.request.user.pk`, devolviendo `404` para terceros (alineado con `UserViewSet`).
- **Archivos/tests impactados:** `foros/users/views.py`, `foros/users/tests/test_views.py` (`TestUserDetailView.test_authenticated` actualizado al propio usuario y nuevo test para `404` en terceros).

### 4. Unificación de criterio de administrador: `is_superuser` vs `is_staff` (`foros/core/permisos.py`, `foros/core/api/views.py`, `config/settings/base.py`) — *Diferido*

- **Estado actual:** `puede_administrar_usuarios()` en `foros/core/permisos.py` exige `is_authenticated and is_superuser`, y los tests `test_sistemas_externos_solo_para_superusuarios` y `test_cuentas_externas_solo_para_superusuarios` en `foros/core/tests/test_api.py` reflejan esa intención. Sin embargo, `SistemaExternoViewSet`, `CuentaExternaViewSet` y `SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"]` usan `rest_framework.permissions.IsAdminUser`, que evalúa `is_staff`. Un usuario con `is_staff=True` y `is_superuser=False` accede a la API aunque `puede_administrar_usuarios()` devuelva `False`.
- **Propuesta:** Crear una clase de permiso DRF propia (por ejemplo `EsAdministradorUsuarios` o `IsSuperUser`, delegando en `puede_administrar_usuarios(request.user)`) y aplicarla tanto en `SistemaExternoViewSet` / `CuentaExternaViewSet` como en `SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"]`.
- **Estado:** **Diferido.** Se acordó que ambos (viewsets admin y OpenAPI/Swagger) deben exigir el mismo criterio, pero se resolverá más adelante.
- **Archivos/tests impactados:** `foros/core/api/permissions.py` (o `foros/core/api/views.py`), `foros/core/tests/test_api.py`, `config/settings/base.py` y `foros/users/tests/api/test_openapi.py`.

### 5. Auto-registro abierto por defecto (`config/settings/base.py`) — *Resuelto en Estudios*

- **Estado actual:** Resuelto como parte de [2026-12-25-estudios-roles-design.md](2026-12-25-estudios-roles-design.md): `ACCOUNT_ALLOW_REGISTRATION = env.bool("DJANGO_ACCOUNT_ALLOW_REGISTRATION", False)`.
- **Archivos/tests impactados:** `config/settings/base.py`, `foros/users/tests/test_estudios.py`.

### 6. Limpieza de boilerplate de cookiecutter-django sin uso activo (`allauth.socialaccount`, `foros/users/tasks.py`)

- **Estado actual:**
  - `allauth.socialaccount`, `SocialAccountAdapter` (`foros/users/adapters.py`) y `UserSocialSignupForm` (`foros/users/forms.py`) están instalados y configurados sin proveedores en `SOCIALACCOUNT_PROVIDERS`.
  - `foros/users/tasks.py` contiene únicamente la tarea de demostración `get_users_count()` y su test `foros/users/tests/test_tasks.py`.
- **Propuesta / estado:**
  - **6a (en alcance actual):** Eliminar `foros/users/tasks.py` y `foros/users/tests/test_tasks.py`, verificando antes que no haya referencias.
  - **6b (diferido):** Evaluar la remoción o uso de `allauth.socialaccount` al implementar grupos.
- **Archivos/tests impactados:** `foros/users/tasks.py`, `foros/users/tests/test_tasks.py`; y a futuro si se remueve socialaccount: `config/settings/base.py`, `foros/users/adapters.py`, `foros/users/forms.py`, `foros/users/tests/`.

## No objetivos

- No modificar la autenticación externa de SIPED (`foros/siped/views.py`, `SesionSIPED`, cookies cifradas, decoradores `@siped_login_required` / `@movel_login_required`).
- No introducir un sistema de roles o grupos de negocio en `foros/core/permisos.py`.
- No modificar el esquema del modelo `users.User` ni agregar migraciones en `foros.users`.

## Orden sugerido de trabajo

1. **Alcance actual:**
   - Hallazgo #2: `UserAdmin.search_fields` y tests de admin.
   - Hallazgo #1: enlace al perfil / cuentas externas en `base.html`.
   - Hallazgo #3: restricción de visibilidad en `UserDetailView` (cada usuario ve su propio perfil).
   - Hallazgo #6a: eliminación de `foros/users/tasks.py` y su test.
2. **Diferido para próxima etapa:**
   - Hallazgo #4: unificación de criterio `is_superuser` vs `is_staff` en viewsets admin y OpenAPI/Swagger.
   - Hallazgo #5: valor por defecto de `ACCOUNT_ALLOW_REGISTRATION` (junto con grupos y estudios).
   - Hallazgo #6b: decisión sobre `allauth.socialaccount` (junto con grupos).

## Criterios de aceptación

### Alcance actual
- [x] **#1:** Un usuario autenticado puede navegar desde la navbar a su perfil (`users:detail`) y acceder a `core:cuentas` sin escribir la URL.
- [x] **#2:** Django Admin y los autocompletes de `CausaUsuarioInline` / `CuentaExternaAdmin` encuentran usuarios por `username`, `name` y `email`.
- [x] **#3:** `UserDetailView` permite ver únicamente el propio perfil (`404` para terceros), con tests actualizados.
- [x] **#6a:** `foros/users/tasks.py` y `foros/users/tests/test_tasks.py` eliminados sin referencias rotas.

### Diferidos
- [ ] **#4:** Viewsets admin (`SistemaExternoViewSet`, `CuentaExternaViewSet`) y OpenAPI/Swagger exigen el mismo criterio de administrador.
- [ ] **#6b:** `allauth.socialaccount` resuelto al implementar grupos.

### Resuelto en Estudios
- [x] **#5:** `ACCOUNT_ALLOW_REGISTRATION` con default `False` en [2026-12-25-estudios-roles-design.md](2026-12-25-estudios-roles-design.md).

## Verificación

Al completar cada bloque (y al cierre del trabajo):

```bash
docker compose -f docker-compose.local.yml run --rm django pytest
docker compose -f docker-compose.local.yml run --rm django python ./manage.py check
docker compose -f docker-compose.local.yml run --rm django python ./manage.py makemigrations --check --dry-run
ruff check .
```
