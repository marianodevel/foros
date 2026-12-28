package ar.foros.android.data.network

import ar.foros.android.data.model.ActuacionPjn
import ar.foros.android.data.model.ApiException
import ar.foros.android.data.model.Causa
import ar.foros.android.data.model.CausaTablero
import ar.foros.android.data.model.CeldaTablero
import ar.foros.android.data.model.Cita
import ar.foros.android.data.model.Contacto
import ar.foros.android.data.model.Evento
import ar.foros.android.data.model.ExpedientePjn
import ar.foros.android.data.model.ExpedienteSiped
import ar.foros.android.data.model.HealthStatus
import ar.foros.android.data.model.MovimientoExterno
import ar.foros.android.data.model.NovedadPjn
import ar.foros.android.data.model.NovedadSiped
import ar.foros.android.data.model.PagedResult
import ar.foros.android.data.model.PjnEstado
import ar.foros.android.data.model.SessionInfo
import ar.foros.android.data.model.SipedEstado
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.put
import java.io.IOException
import java.net.ConnectException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.net.URLEncoder
import java.net.UnknownHostException

typealias HttpExecutor = (
    url: String,
    method: String,
    token: String?,
    jsonBody: String?,
    connectTimeoutMs: Int,
    readTimeoutMs: Int,
) -> Pair<Int, String>

class ForosApiClient(
    private val connectTimeoutMs: Int = 10_000,
    private val readTimeoutMs: Int = 15_000,
    private val httpExecutor: HttpExecutor = ::defaultHttpExecutor,
) {
    private fun encode(value: String): String = URLEncoder.encode(value, "UTF-8")

    private fun buildQuery(params: Map<String, String?>): String {
        val pairs = params.entries
            .filter { !it.value.isNullOrBlank() }
            .joinToString("&") { "${encode(it.key)}=${encode(it.value!!)}" }
        return if (pairs.isNotEmpty()) "?$pairs" else ""
    }

    private suspend fun execute(
        baseUrl: String,
        path: String,
        method: String = "GET",
        token: String? = null,
        jsonBody: String? = null,
    ): String = withContext(Dispatchers.IO) {
        val normalizedBase = baseUrl.trimEnd('/')
        try {
            val (code, body) = httpExecutor(
                "$normalizedBase$path",
                method,
                token,
                jsonBody,
                connectTimeoutMs,
                readTimeoutMs,
            )
            if (code !in 200..299) {
                throw ApiException(
                    statusCode = code,
                    userMessage = JsonParsers.parseErrorMessage(body, code),
                )
            }
            body
        } catch (exc: ApiException) {
            throw exc
        } catch (exc: UnknownHostException) {
            throw ApiException(
                statusCode = null,
                userMessage = "No se encontró el servidor. Revisá la dirección ingresada.",
                cause = exc,
            )
        } catch (exc: ConnectException) {
            throw ApiException(
                statusCode = null,
                userMessage = "No se pudo conectar al servidor. Verificá que esté encendido y en la misma red local.",
                cause = exc,
            )
        } catch (exc: SocketTimeoutException) {
            throw ApiException(
                statusCode = null,
                userMessage = "El servidor tardó demasiado en responder.",
                cause = exc,
            )
        } catch (exc: IOException) {
            throw ApiException(
                statusCode = null,
                userMessage = "Error de red al comunicarse con el servidor: ${exc.message ?: "conexión interrumpida"}.",
                cause = exc,
            )
        }
    }

    suspend fun checkHealth(baseUrl: String): HealthStatus {
        val start = System.currentTimeMillis()
        val body = execute(baseUrl, "/api/salud/")
        val latency = (System.currentTimeMillis() - start).coerceAtLeast(1L)
        return JsonParsers.parseHealth(body, latency)
    }

    suspend fun login(baseUrl: String, username: String, password: String): String {
        val payload = buildJsonObject {
            put("username", username.trim())
            put("password", password)
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/auth-token/",
            method = "POST",
            jsonBody = payload,
        )
        return JsonParsers.parseToken(body)
    }

    suspend fun getSession(baseUrl: String, token: String): SessionInfo {
        val body = execute(baseUrl, "/api/sesion/", token = token)
        return JsonParsers.parseSession(body)
    }

    suspend fun getCausas(
        baseUrl: String,
        token: String,
        query: String = "",
        page: Int = 1,
    ): PagedResult<Causa> {
        val qs = buildQuery(
            mapOf(
                "q" to query.trim().ifEmpty { null },
                "page" to if (page > 1) page.toString() else null,
            ),
        )
        val body = execute(baseUrl, "/api/causas/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseCausa)
    }

    suspend fun getCausa(baseUrl: String, token: String, id: Int): Causa {
        val body = execute(baseUrl, "/api/causas/$id/", token = token)
        return JsonParsers.parseCausa(JsonParsers.parseObject(body))
    }

    suspend fun createCausa(
        baseUrl: String,
        token: String,
        tipo: String,
        numero: String,
        caratula: String,
        estado: String,
        notas: String,
    ): Causa {
        val payload = buildJsonObject {
            put("tipo", tipo)
            put("numero", numero.trim())
            put("caratula", caratula.trim())
            put("estado", estado.trim())
            put("notas", notas.trim())
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/causas/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseCausa(JsonParsers.parseObject(body))
    }

    suspend fun getMovimientos(
        baseUrl: String,
        token: String,
        causaId: Int,
    ): List<MovimientoExterno> {
        val body = execute(baseUrl, "/api/causas/$causaId/movimientos/", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseMovimiento).items
    }

    suspend fun getTableroCeldas(
        baseUrl: String,
        token: String,
        causaId: Int? = null,
        color: String? = null,
        page: Int = 1,
    ): PagedResult<CeldaTablero> {
        val qs = buildQuery(
            mapOf(
                "causa" to causaId?.toString(),
                "color" to color?.ifBlank { null },
                "page" to if (page > 1) page.toString() else null,
            ),
        )
        val body = execute(baseUrl, "/api/tablero-celdas/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseCelda)
    }

    suspend fun createCeldaTablero(
        baseUrl: String,
        token: String,
        causaId: Int,
        titulo: String,
        descripcion: String,
        fecha: String?,
        color: String,
    ): CeldaTablero {
        val payload = buildJsonObject {
            put("causa", causaId)
            put("titulo", titulo.trim())
            put("descripcion", descripcion.trim())
            if (fecha.isNullOrBlank()) put("fecha", JsonNull) else put("fecha", fecha.trim())
            put("color", color)
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/tablero-celdas/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseCelda(JsonParsers.parseObject(body))
    }

    suspend fun updateCeldaTableroColor(
        baseUrl: String,
        token: String,
        celdaId: Int,
        color: String,
    ): CeldaTablero {
        val payload = buildJsonObject { put("color", color) }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/tablero-celdas/$celdaId/",
            method = "PATCH",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseCelda(JsonParsers.parseObject(body))
    }

    suspend fun deleteCeldaTablero(baseUrl: String, token: String, celdaId: Int) {
        execute(
            baseUrl = baseUrl,
            path = "/api/tablero-celdas/$celdaId/",
            method = "DELETE",
            token = token,
        )
    }

    suspend fun getEventos(
        baseUrl: String,
        token: String,
        causaId: Int? = null,
        estado: String? = null,
        page: Int = 1,
    ): PagedResult<Evento> {
        val qs = buildQuery(
            mapOf(
                "causa" to causaId?.toString(),
                "estado" to estado?.ifBlank { null },
                "page" to if (page > 1) page.toString() else null,
            ),
        )
        val body = execute(baseUrl, "/api/eventos/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseEvento)
    }

    suspend fun createEvento(
        baseUrl: String,
        token: String,
        causaId: Int,
        tipo: String,
        titulo: String,
        inicioIso: String,
        todoElDia: Boolean,
        notas: String,
    ): Evento {
        val payload = buildJsonObject {
            put("causa", causaId)
            put("tipo", tipo)
            put("titulo", titulo.trim())
            put("inicio", inicioIso.trim())
            put("todo_el_dia", todoElDia)
            put("notas", notas.trim())
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/eventos/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseEvento(JsonParsers.parseObject(body))
    }

    suspend fun updateEventoEstado(
        baseUrl: String,
        token: String,
        eventoId: Int,
        estado: String,
    ): Evento {
        val payload = buildJsonObject { put("estado", estado) }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/eventos/$eventoId/",
            method = "PATCH",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseEvento(JsonParsers.parseObject(body))
    }

    suspend fun getCitas(
        baseUrl: String,
        token: String,
        estado: String? = null,
        page: Int = 1,
    ): PagedResult<Cita> {
        val qs = buildQuery(
            mapOf(
                "estado" to estado?.ifBlank { null },
                "page" to if (page > 1) page.toString() else null,
            ),
        )
        val body = execute(baseUrl, "/api/citas/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseCita)
    }

    suspend fun createCita(
        baseUrl: String,
        token: String,
        titulo: String,
        inicioIso: String,
        lugar: String,
        todoElDia: Boolean,
        notas: String,
    ): Cita {
        val payload = buildJsonObject {
            put("titulo", titulo.trim())
            put("inicio", inicioIso.trim())
            put("lugar", lugar.trim())
            put("todo_el_dia", todoElDia)
            put("notas", notas.trim())
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/citas/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseCita(JsonParsers.parseObject(body))
    }

    suspend fun updateCitaEstado(
        baseUrl: String,
        token: String,
        citaId: Int,
        estado: String,
    ): Cita {
        val payload = buildJsonObject { put("estado", estado) }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/citas/$citaId/",
            method = "PATCH",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseCita(JsonParsers.parseObject(body))
    }

    suspend fun getContactos(
        baseUrl: String,
        token: String,
        query: String = "",
        tipo: String = "",
        page: Int = 1,
    ): PagedResult<Contacto> {
        val qs = buildQuery(
            mapOf(
                "q" to query.trim().ifEmpty { null },
                "tipo" to tipo.trim().ifEmpty { null },
                "page" to if (page > 1) page.toString() else null,
            ),
        )
        val body = execute(baseUrl, "/api/contactos/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseContacto)
    }

    suspend fun createContacto(
        baseUrl: String,
        token: String,
        tipo: String,
        nombre: String,
        notas: String,
    ): Contacto {
        val payload = buildJsonObject {
            put("tipo", tipo)
            put("nombre", nombre.trim())
            put("notas", notas.trim())
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/contactos/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseContacto(JsonParsers.parseObject(body))
    }

    // ---- Tablero master-detail ----

    suspend fun getTableroCausas(
        baseUrl: String,
        token: String,
        query: String = "",
    ): List<CausaTablero> {
        val qs = buildQuery(mapOf("q" to query.trim().ifEmpty { null }))
        val body = execute(baseUrl, "/api/tablero-celdas/causas/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseCausaTablero).items
    }

    suspend fun updateCeldaTablero(
        baseUrl: String,
        token: String,
        celdaId: Int,
        titulo: String,
        descripcion: String,
        fecha: String?,
        color: String,
    ): CeldaTablero {
        val payload = buildJsonObject {
            put("titulo", titulo.trim())
            put("descripcion", descripcion.trim())
            if (fecha.isNullOrBlank()) put("fecha", JsonNull) else put("fecha", fecha.trim())
            put("color", color)
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/tablero-celdas/$celdaId/",
            method = "PATCH",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseCelda(JsonParsers.parseObject(body))
    }

    suspend fun toggleCausaInactiva(
        baseUrl: String,
        token: String,
        causaId: Int,
    ): Boolean {
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/causas/$causaId/toggle-inactiva/",
            method = "POST",
            token = token,
            jsonBody = "{}",
        )
        return JsonParsers.parseObject(body)["inactiva_tablero"]?.jsonPrimitive?.booleanOrNull ?: false
    }

    suspend fun importarEventosTablero(
        baseUrl: String,
        token: String,
        causaId: Int,
    ): Int {
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/causas/$causaId/importar-eventos/",
            method = "POST",
            token = token,
            jsonBody = "{}",
        )
        return JsonParsers.parseObject(body)["importados"]?.jsonPrimitive?.intOrNull ?: 0
    }

    // ---- SIPED ----

    suspend fun getSipedEstado(baseUrl: String, token: String): SipedEstado {
        val body = execute(baseUrl, "/api/siped/estado/", token = token)
        return JsonParsers.parseSipedEstado(JsonParsers.parseObject(body))
    }

    suspend fun loginSiped(
        baseUrl: String,
        token: String,
        username: String,
        password: String,
    ): SipedEstado {
        val payload = buildJsonObject {
            put("username", username.trim())
            put("password", password)
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/siped/login/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parseSipedEstado(JsonParsers.parseObject(body))
    }

    suspend fun logoutSiped(baseUrl: String, token: String): SipedEstado {
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/siped/logout/",
            method = "POST",
            token = token,
            jsonBody = "{}",
        )
        return JsonParsers.parseSipedEstado(JsonParsers.parseObject(body))
    }

    suspend fun getSipedExpedientes(
        baseUrl: String,
        token: String,
        query: String = "",
    ): List<ExpedienteSiped> {
        val qs = buildQuery(mapOf("q" to query.trim().ifEmpty { null }))
        val body = execute(baseUrl, "/api/siped/expedientes/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseExpedienteSiped).items
    }

    suspend fun getSipedMovimientos(
        baseUrl: String,
        token: String,
        expedienteId: Int,
    ): List<MovimientoExterno> {
        val body = execute(baseUrl, "/api/siped/expedientes/$expedienteId/movimientos/", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseMovimiento).items
    }

    suspend fun getSipedNovedades(
        baseUrl: String,
        token: String,
        todas: Boolean = false,
    ): List<NovedadSiped> {
        val qs = if (todas) "?todas=1" else ""
        val body = execute(baseUrl, "/api/siped/novedades/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseNovedadSiped).items
    }

    suspend fun marcarNovedadesSipedVistas(baseUrl: String, token: String): Int {
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/siped/novedades/vistas/",
            method = "POST",
            token = token,
            jsonBody = "{}",
        )
        return JsonParsers.parseObject(body)["actualizadas"]?.jsonPrimitive?.intOrNull ?: 0
    }

    suspend fun sincronizarSiped(baseUrl: String, token: String, fase: String) {
        val payload = buildJsonObject { put("fase", fase) }.toString()
        execute(
            baseUrl = baseUrl,
            path = "/api/siped/sincronizar/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
    }

    // ---- PJN ----

    suspend fun getPjnEstado(baseUrl: String, token: String): PjnEstado {
        val body = execute(baseUrl, "/api/pjn/estado/", token = token)
        return JsonParsers.parsePjnEstado(JsonParsers.parseObject(body))
    }

    suspend fun loginPjn(
        baseUrl: String,
        token: String,
        cuit: String,
        password: String,
    ): PjnEstado {
        val payload = buildJsonObject {
            put("cuit", cuit.trim())
            put("password", password)
        }.toString()
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/pjn/login/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
        return JsonParsers.parsePjnEstado(JsonParsers.parseObject(body))
    }

    suspend fun logoutPjn(baseUrl: String, token: String): PjnEstado {
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/pjn/logout/",
            method = "POST",
            token = token,
            jsonBody = "{}",
        )
        return JsonParsers.parsePjnEstado(JsonParsers.parseObject(body))
    }

    suspend fun getPjnExpedientes(
        baseUrl: String,
        token: String,
        query: String = "",
        soloFavoritos: Boolean = false,
    ): List<ExpedientePjn> {
        val qs = buildQuery(
            mapOf(
                "q" to query.trim().ifEmpty { null },
                "favoritos" to if (soloFavoritos) "1" else null,
            ),
        )
        val body = execute(baseUrl, "/api/pjn/expedientes/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseExpedientePjn).items
    }

    suspend fun getPjnActuaciones(
        baseUrl: String,
        token: String,
        expedienteId: Int,
    ): List<ActuacionPjn> {
        val body = execute(baseUrl, "/api/pjn/expedientes/$expedienteId/actuaciones/", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseActuacionPjn).items
    }

    suspend fun getPjnNovedades(
        baseUrl: String,
        token: String,
        todas: Boolean = false,
    ): List<NovedadPjn> {
        val qs = if (todas) "?todas=1" else ""
        val body = execute(baseUrl, "/api/pjn/novedades/$qs", token = token)
        return JsonParsers.parsePaged(body, JsonParsers::parseNovedadPjn).items
    }

    suspend fun marcarNovedadesPjnVistas(baseUrl: String, token: String): Int {
        val body = execute(
            baseUrl = baseUrl,
            path = "/api/pjn/novedades/vistas/",
            method = "POST",
            token = token,
            jsonBody = "{}",
        )
        return JsonParsers.parseObject(body)["actualizadas"]?.jsonPrimitive?.intOrNull ?: 0
    }

    suspend fun sincronizarPjn(
        baseUrl: String,
        token: String,
        tipo: String,
        expedienteId: Int? = null,
    ) {
        val payload = buildJsonObject {
            put("tipo", tipo)
            if (expedienteId != null) put("expediente_id", expedienteId)
        }.toString()
        execute(
            baseUrl = baseUrl,
            path = "/api/pjn/sincronizar/",
            method = "POST",
            token = token,
            jsonBody = payload,
        )
    }
}

private fun defaultHttpExecutor(
    urlString: String,
    method: String,
    token: String?,
    jsonBody: String?,
    connectTimeoutMs: Int,
    readTimeoutMs: Int,
): Pair<Int, String> {
    val url = URL(urlString)
    var connection: HttpURLConnection? = null
    return try {
        connection = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = connectTimeoutMs
            readTimeout = readTimeoutMs
            setRequestProperty("Accept", "application/json")
            if (!token.isNullOrBlank()) {
                setRequestProperty("Authorization", "Token $token")
            }
            if (jsonBody != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                outputStream.use { out ->
                    out.write(jsonBody.toByteArray(Charsets.UTF_8))
                }
            }
        }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
        code to body
    } finally {
        connection?.disconnect()
    }
}
