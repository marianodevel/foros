# forOS Android

Aplicación nativa en **Kotlin + Jetpack Compose** para acceder a **forOS** desde dispositivos Android, respetando la paleta **Nord** (`DESIGN.md`), los permisos del estudio y los módulos activos del servidor.

## Conexión en pruebas (red local) vs. producción (desplegado)

- **Compilaciones `debug`**: permiten tráfico HTTP local (`cleartextTrafficPermitted="true"` en `app/src/debug/res/xml/network_security_config.xml`) para probar contra el stack Docker de desarrollo.
  - Emulador Android: `http://10.0.2.2:8000` (valor por defecto).
  - Teléfono físico en la misma Wi-Fi/LAN: `http://<IP-de-tu-PC>:8000`.
  - Desde la pantalla de **Login** o **Ajustes** podés cambiar la URL en cualquier momento y usar **Probar conexión** (`GET /api/salud/`).
- **Compilaciones `release`**: exigen **HTTPS** (`cleartextTrafficPermitted="false"` en `app/src/main/res/xml/network_security_config.xml`) para proteger credenciales y datos jurídicos cuando el servidor esté desplegado.

### Levantar el backend para pruebas en red local

```bash
docker compose -f docker-compose.local.yml up
```

El servicio `django` expone el puerto `8000` (`ALLOWED_HOSTS = ["*"]` en `config/settings/local.py`).

### Compilar y ejecutar tests

Desde `/home/mariano/foros/android`:

```bash
# Tests unitarios JVM (incluye cliente HTTP contra servidor embebido)
./gradlew testDebugUnitTest

# APK debug (opcionalmente fijando la IP local por defecto)
./gradlew assembleDebug -PforosApiBaseUrl=http://192.168.1.50:8000

# APK release apuntando al servidor desplegado HTTPS
./gradlew assembleRelease -PforosProdApiBaseUrl=https://foros.tu-estudio.com.ar
```

El APK debug se genera en `app/build/outputs/apk/debug/app-debug.apk`.

## Endpoints consumidos

- `GET /api/salud/` — verificación pública de conectividad y estado de la API.
- `POST /api/auth-token/` — autenticación DRF por token.
- `GET /api/sesion/` — usuario, estudio, permisos efectivos y módulos activos.
- `GET/POST /api/causas/`, `GET /api/causas/<id>/movimientos/`
- `GET/POST/PATCH/DELETE /api/tablero-celdas/`
- `GET/POST/PATCH /api/eventos/` y `/api/citas/`
- `GET/POST /api/contactos/`
