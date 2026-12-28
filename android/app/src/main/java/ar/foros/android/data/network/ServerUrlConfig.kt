package ar.foros.android.data.network

import java.net.URI

object ServerUrlConfig {
    const val EMULATOR_URL = "http://10.0.2.2:8000"
    const val LAN_TEMPLATE = "http://192.168.1.100:8000"
    const val PROD_TEMPLATE = "https://foros.tu-estudio.com.ar"

    fun normalizeBaseUrl(raw: String, allowHttp: Boolean = true): Result<String> {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) {
            return Result.failure(IllegalArgumentException("Ingresá la dirección del servidor."))
        }

        val withScheme = if (trimmed.contains("://")) {
            trimmed
        } else {
            val hostPart = trimmed.substringBefore('/').substringBefore(':').lowercase()
            val scheme = if (isLocalHost(hostPart)) "http" else "https"
            "$scheme://$trimmed"
        }

        val uri = try {
            URI(withScheme)
        } catch (_: Exception) {
            return Result.failure(IllegalArgumentException("La dirección del servidor no es válida."))
        }

        val scheme = uri.scheme?.lowercase()
        if (scheme != "http" && scheme != "https") {
            return Result.failure(IllegalArgumentException("La URL debe comenzar con http:// o https://."))
        }

        if (!allowHttp && scheme == "http") {
            return Result.failure(
                IllegalArgumentException("En producción se requiere conexión segura (https://)."),
            )
        }

        val host = uri.host?.trim().orEmpty()
        if (host.isEmpty()) {
            return Result.failure(IllegalArgumentException("Falta el host o IP del servidor."))
        }

        val cleanPath = (uri.rawPath ?: "")
            .trimEnd('/')
            .let { path ->
                if (path.endsWith("/api", ignoreCase = true)) {
                    path.dropLast(4)
                } else {
                    path
                }
            }
            .trimEnd('/')

        val portPart = if (uri.port != -1) ":${uri.port}" else ""
        return Result.success("$scheme://$host$portPart$cleanPath")
    }

    fun isLocalNetworkUrl(url: String): Boolean {
        val uri = try {
            URI(url)
        } catch (_: Exception) {
            return false
        }
        val host = uri.host?.lowercase() ?: return false
        return isLocalHost(host)
    }

    private fun isLocalHost(host: String): Boolean {
        if (host == "localhost" || host == "127.0.0.1" || host == "10.0.2.2" || host.endsWith(".local")) {
            return true
        }
        if (host.startsWith("10.") || host.startsWith("192.168.")) {
            return true
        }
        if (host.startsWith("172.")) {
            val parts = host.split(".")
            val second = parts.getOrNull(1)?.toIntOrNull()
            if (second != null && second in 16..31) return true
        }
        return false
    }
}
