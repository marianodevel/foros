# Panel de administración de superusuario (`/sistema/`) — diseño

## Intención

Proveer un panel web dedicado para superusuarios bajo `/sistema/` (`namespace="sistema"`), separado de Django Admin (`/admin/`) y del panel por estudio (`/estudio/`), para administrar la plataforma globalmente con estética consistente (Bootstrap 5 / Nord, completamente en español).

## Acceso y permisos

- Todas las vistas de `/sistema/` usan `@requiere_superusuario` (`is_authenticated and is_active and is_superuser`):
  - Anónimo → `302` a `account_login`.
  - Autenticado no superusuario (incluyendo administradores de estudio e `is_staff=True` sin `is_superuser`) → `403 Forbidden`.
- En `base.html`, el enlace **Sistema** solo se renderiza si `request.user.is_superuser`.
- El login mantiene su redirección normal al dashboard operativo.

## Secciones y rutas

| Sección | Rutas | Responsabilidad |
|---|---|---|
| Resumen | `GET /sistema/` | KPIs globales (estudios activos/totales, usuarios activos, miembros, clientes vigentes, clientes expirados, superusuarios, causas, contactos, catálogos), botón rápido de purga si hay expirados, tabla de estudios y acceso secundario a `/admin/`. |
| Estudios | `GET /sistema/estudios/`, `GET/POST /sistema/estudios/nuevo/`, `GET /sistema/estudios/<pk>/`, `GET/POST /sistema/estudios/<pk>/editar/`, `POST /sistema/estudios/<pk>/estado/` | Alta de estudio (con slug automático y primer administrador opcional), detalle con usuarios/roles/métricas, edición y activación/desactivación. |
| Usuarios globales | `GET /sistema/usuarios/`, `GET/POST /sistema/usuarios/nuevo/`, `GET/POST /sistema/usuarios/<pk>/editar/`, `POST /sistema/usuarios/<pk>/estado/`, `POST /sistema/usuarios/purgar-clientes/` | Listado multi-estudio con filtros (`estudio`, `tipo`, `estado`, `q`) y paginación; alta y edición en cualquier estudio (miembro, cliente temporal con TTL, superusuario/staff); activación/desactivación y purga global de clientes expirados. |
| Sistemas externos | `GET /sistema/sistemas-externos/`, `GET/POST .../nuevo/`, `GET/POST .../<pk>/editar/`, `POST .../<pk>/estado/` | Gestión de catálogo global `SistemaExterno`. |
| Roles de contacto | `GET /sistema/roles-contacto/`, `GET/POST .../nuevo/`, `GET/POST .../<pk>/editar/`, `POST .../<pk>/eliminar/` | Gestión de catálogo global `RolContacto` (maneja `ProtectedError` si tiene vínculos en uso). |

## Invariantes protegidos

- No se permite desactivar el último estudio activo del sistema.
- Un usuario no puede auto-desactivarse.
- No se permite desactivar ni quitar `is_superuser` al último superusuario activo del sistema.
- Se mantiene el invariante de último administrador activo por estudio al editar/desactivar usuarios.
- Las cuentas de tipo `cliente` no pueden tener `is_superuser=True` ni `is_staff=True` y mantienen su vínculo obligatorio con un `Contacto(tipo="cliente")` del mismo estudio y su TTL.

## Criterios de aceptación

- [x] Acceso restringido estrictamente a `is_superuser` (`403` para no superusuarios e `is_staff` sin `is_superuser`; `302` para anónimos).
- [x] Enlace *Sistema* visible en la navbar únicamente para superusuarios.
- [x] Resumen global con métricas reales y acción rápida de purga de clientes expirados.
- [x] CRUD de estudios con primer administrador opcional y protección del último estudio activo.
- [x] CRUD de usuarios globales con filtros, paginación, coherencia por estudio/tipo, purga global y protección del último superusuario activo.
- [x] CRUD de catálogos globales (`SistemaExterno`, `RolContacto`) con manejo de `ProtectedError`.
- [x] Sin migraciones nuevas; suite completa, `manage.py check`, `makemigrations --check --dry-run` y `ruff` limpios.
