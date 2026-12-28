package ar.foros.android.data.network

import ar.foros.android.data.model.ActuacionPjn
import ar.foros.android.data.model.Causa
import ar.foros.android.data.model.CausaTablero
import ar.foros.android.data.model.CeldaTablero
import ar.foros.android.data.model.Cita
import ar.foros.android.data.model.Contacto
import ar.foros.android.data.model.EstudioInfo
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
import ar.foros.android.data.model.UsuarioInfo
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.longOrNull

/**
 * Parsers JSON puros basados en kotlinx.serialization.json (sin depender de
 * org.json de Android, para que los tests JVM funcionen sin stubs).
 */
object JsonParsers {
    private val json = Json { ignoreUnknownKeys = true }

    fun parseObject(body: String): JsonObject = json.parseToJsonElement(body).jsonObject

    private fun JsonObject.str(key: String): String =
        (this[key] as? JsonPrimitive)?.contentOrNull ?: ""

    private fun JsonObject.strOrNull(key: String): String? {
        val el = this[key] ?: return null
        if (el is JsonNull) return null
        return (el as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
    }

    private fun JsonObject.intVal(key: String, default: Int = 0): Int =
        (this[key] as? JsonPrimitive)?.intOrNull ?: default

    private fun JsonObject.longVal(key: String, default: Long = 0L): Long =
        (this[key] as? JsonPrimitive)?.longOrNull ?: default

    private fun JsonObject.stringList(key: String): List<String> {
        val arr = this[key] as? JsonArray ?: return emptyList()
        return arr.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
    }

    private fun JsonObject.intOrNull(key: String): Int? =
        (this[key] as? JsonPrimitive)?.intOrNull

    private fun JsonObject.boolVal(key: String, default: Boolean = false): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull ?: default

    private fun JsonObject.stringSet(key: String): Set<String> {
        val arr = this[key] as? JsonArray ?: return emptySet()
        return arr.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.toSet()
    }

    fun parseErrorMessage(body: String, statusCode: Int): String {
        val parsed = try {
            json.parseToJsonElement(body)
        } catch (_: Exception) {
            return defaultHttpMessage(statusCode)
        }

        if (parsed is JsonObject) {
            parsed.strOrNull("detail")?.let { return it }
            val fieldMessages = parsed.entries.mapNotNull { (key, value) ->
                val text = when (value) {
                    is JsonArray -> value.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.joinToString(" ")
                    is JsonPrimitive -> value.contentOrNull.orEmpty()
                    else -> ""
                }.trim()
                when {
                    text.isEmpty() -> null
                    key == "non_field_errors" -> text
                    else -> "$key: $text"
                }
            }
            if (fieldMessages.isNotEmpty()) return fieldMessages.joinToString("\n")
        }
        return defaultHttpMessage(statusCode)
    }

    private fun defaultHttpMessage(statusCode: Int): String = when (statusCode) {
        400 -> "Los datos enviados no son válidos."
        401 -> "Tu sesión expiró o las credenciales son incorrectas."
        403 -> "No tenés permiso para acceder a este módulo o está desactivado."
        404 -> "El recurso solicitado no existe en el servidor."
        in 500..599 -> "Error interno del servidor (HTTP $statusCode)."
        else -> "No se pudo completar la solicitud (HTTP $statusCode)."
    }

    fun parseHealth(body: String, latencyMs: Long): HealthStatus {
        val obj = parseObject(body)
        return HealthStatus(
            status = obj.str("status").ifBlank { "ok" },
            app = obj.str("app").ifBlank { "foros" },
            apiActiva = obj.boolVal("api_activa", default = true),
            latencyMs = latencyMs,
        )
    }

    fun parseToken(body: String): String {
        val obj = parseObject(body)
        return obj.str("token").ifBlank {
            throw IllegalStateException("El servidor no devolvió un token de acceso.")
        }
    }

    fun parseSession(body: String): SessionInfo {
        val obj = parseObject(body)
        val u = obj["usuario"]?.jsonObject ?: JsonObject(emptyMap())
        val e = obj["estudio"]?.jsonObject ?: JsonObject(emptyMap())
        return SessionInfo(
            usuario = UsuarioInfo(
                username = u.str("username"),
                name = u.str("name"),
                email = u.str("email"),
                esCliente = u.boolVal("es_cliente"),
                esAdministradorEstudio = u.boolVal("es_administrador_estudio"),
                esSuperusuario = u.boolVal("es_superusuario"),
            ),
            estudio = EstudioInfo(
                id = e.intVal("id"),
                nombre = e.str("nombre"),
                slug = e.str("slug"),
            ),
            permisos = obj.stringSet("permisos"),
            funcionesActivas = obj.stringSet("funciones_activas"),
        )
    }

    fun <T> parsePaged(body: String, itemParser: (JsonObject) -> T): PagedResult<T> {
        val root: JsonElement = json.parseToJsonElement(body)
        return if (root is JsonArray) {
            val items = root.map { itemParser(it.jsonObject) }
            PagedResult(count = items.size, next = null, items = items)
        } else {
            val obj = root.jsonObject
            val results = obj["results"]?.jsonArray ?: JsonArray(emptyList())
            val items = results.map { itemParser(it.jsonObject) }
            PagedResult(
                count = obj.intVal("count", items.size),
                next = obj.strOrNull("next"),
                items = items,
            )
        }
    }

    fun parseCausa(obj: JsonObject): Causa = Causa(
        id = obj.intVal("id"),
        tipo = obj.str("tipo"),
        tipoDisplay = obj.str("tipo_display").ifBlank { obj.str("tipo") },
        numero = obj.str("numero"),
        caratula = obj.str("caratula"),
        estado = obj.str("estado"),
        fechaUltMov = obj.strOrNull("fecha_ult_mov"),
        inactivaTablero = obj.boolVal("inactiva_tablero"),
        notas = obj.str("notas"),
        sistemaNombre = obj.str("sistema_nombre"),
        referenciaExterna = obj.str("referencia_externa"),
        juzgadoNombre = obj.str("juzgado_nombre"),
        organismoNombre = obj.str("organismo_nombre"),
        actualizado = obj.str("actualizado"),
    )

    fun parseMovimiento(obj: JsonObject): MovimientoExterno = MovimientoExterno(
        id = obj.str("id"),
        codigoEscrito = obj.str("codigo_escrito"),
        tipo = obj.str("tipo"),
        estado = obj.str("estado"),
        generadoPor = obj.str("generado_por"),
        descripcion = obj.str("descripcion"),
        tasa = obj.str("tasa"),
        fechaPresentacion = obj.strOrNull("fecha_presentacion"),
        fechaFirma = obj.strOrNull("fecha_firma"),
        fechaPublicacion = obj.strOrNull("fecha_publicacion"),
        linkEscrito = obj.str("link_escrito"),
    )

    fun parseCelda(obj: JsonObject): CeldaTablero = CeldaTablero(
        id = obj.intVal("id"),
        causaId = obj.intVal("causa"),
        causaNumero = obj.str("causa_numero"),
        causaCaratula = obj.str("causa_caratula"),
        titulo = obj.str("titulo"),
        descripcion = obj.str("descripcion"),
        fecha = obj.strOrNull("fecha"),
        color = obj.str("color").ifBlank { "rojo" },
        orden = obj.intVal("orden"),
    )

    fun parseEvento(obj: JsonObject): Evento = Evento(
        id = obj.intVal("id"),
        causaId = obj.intVal("causa"),
        causaNumero = obj.str("causa_numero"),
        causaCaratula = obj.str("causa_caratula"),
        tipo = obj.str("tipo"),
        tipoDisplay = obj.str("tipo_display").ifBlank { obj.str("tipo") },
        titulo = obj.str("titulo"),
        inicio = obj.str("inicio"),
        fin = obj.strOrNull("fin"),
        todoElDia = obj.boolVal("todo_el_dia"),
        estado = obj.str("estado"),
        estadoDisplay = obj.str("estado_display").ifBlank { obj.str("estado") },
        notas = obj.str("notas"),
    )

    fun parseCita(obj: JsonObject): Cita = Cita(
        id = obj.intVal("id"),
        contactoId = obj.intOrNull("contacto"),
        contactoNombre = obj.str("contacto_nombre"),
        lugar = obj.str("lugar"),
        titulo = obj.str("titulo"),
        inicio = obj.str("inicio"),
        fin = obj.strOrNull("fin"),
        todoElDia = obj.boolVal("todo_el_dia"),
        estado = obj.str("estado"),
        estadoDisplay = obj.str("estado_display").ifBlank { obj.str("estado") },
        notas = obj.str("notas"),
    )

    fun parseContacto(obj: JsonObject): Contacto = Contacto(
        id = obj.intVal("id"),
        tipo = obj.str("tipo"),
        tipoDisplay = obj.str("tipo_display").ifBlank { obj.str("tipo") },
        nombre = obj.str("nombre"),
        notas = obj.str("notas"),
        activo = obj.boolVal("activo", default = true),
    )

    fun parseCausaTablero(obj: JsonObject): CausaTablero {
        val celdasArr = obj["celdas"] as? JsonArray ?: JsonArray(emptyList())
        return CausaTablero(
            id = obj.intVal("id"),
            numero = obj.str("numero"),
            caratula = obj.str("caratula"),
            estado = obj.str("estado"),
            juzgadoNombre = obj.str("juzgado_nombre"),
            inactivaTablero = obj.boolVal("inactiva_tablero"),
            ordenTablero = obj.intVal("orden_tablero"),
            pendientesCount = obj.intVal("pendientes_count"),
            totalCeldas = obj.intVal("total_celdas"),
            celdas = celdasArr.map { parseCelda(it.jsonObject) },
        )
    }

    fun parseSipedEstado(obj: JsonObject): SipedEstado = SipedEstado(
        conectado = obj.boolVal("conectado"),
        sesionActiva = obj.boolVal("sesion_activa"),
        username = obj.str("username"),
        ultimoPolling = obj.strOrNull("ultimo_polling"),
        ultimoError = obj.str("ultimo_error"),
        novedadesSinVer = obj.intVal("novedades_sin_ver"),
        totalExpedientes = obj.intVal("total_expedientes"),
        cuentas = obj.stringList("cuentas"),
    )

    fun parseExpedienteSiped(obj: JsonObject): ExpedienteSiped = ExpedienteSiped(
        id = obj.intVal("id"),
        numeroExpediente = obj.str("numero_expediente"),
        caratula = obj.str("caratula"),
        estado = obj.str("estado"),
        fechaUltMov = obj.strOrNull("fecha_ult_mov"),
        dependencia = obj.str("dependencia"),
        secretaria = obj.str("secretaria"),
        localidad = obj.str("localidad"),
        linkDetalle = obj.str("link_detalle"),
        totalMovimientos = obj.intVal("total_movimientos"),
    )

    fun parseNovedadSiped(obj: JsonObject): NovedadSiped = NovedadSiped(
        id = obj.intVal("id"),
        expedienteId = obj.intVal("expediente_id"),
        numeroExpediente = obj.str("numero_expediente"),
        caratula = obj.str("caratula"),
        tipo = obj.str("tipo"),
        tipoDisplay = obj.str("tipo_display").ifBlank { obj.str("tipo") },
        cantidadMovimientos = obj.intVal("cantidad_movimientos"),
        detalle = obj.str("detalle"),
        detectadaEn = obj.str("detectada_en"),
        vista = obj.boolVal("vista"),
    )

    fun parsePjnEstado(obj: JsonObject): PjnEstado = PjnEstado(
        conectado = obj.boolVal("conectado"),
        sesionActiva = obj.boolVal("sesion_activa"),
        cuit = obj.str("cuit"),
        nombreUsuario = obj.str("nombre_usuario"),
        ultimoPolling = obj.strOrNull("ultimo_polling"),
        ultimoError = obj.str("ultimo_error"),
        novedadesSinVer = obj.intVal("novedades_sin_ver"),
        totalExpedientes = obj.intVal("total_expedientes"),
        cuentas = obj.stringList("cuentas"),
    )

    fun parseExpedientePjn(obj: JsonObject): ExpedientePjn = ExpedientePjn(
        id = obj.intVal("id"),
        pjnId = obj.longVal("pjn_id"),
        clave = obj.str("clave"),
        caratula = obj.str("caratula"),
        situacion = obj.str("situacion"),
        fechaUltActuacion = obj.strOrNull("fecha_ult_actuacion"),
        camaraAbreviatura = obj.str("camara_abreviatura"),
        camaraDescripcion = obj.str("camara_descripcion"),
        oficinaDescripcion = obj.str("oficina_descripcion"),
        esFavorito = obj.boolVal("es_favorito"),
        fueraDeTramite = obj.boolVal("fuera_de_tramite"),
        totalActuaciones = obj.intVal("total_actuaciones"),
    )

    fun parseActuacionPjn(obj: JsonObject): ActuacionPjn = ActuacionPjn(
        id = obj.intVal("id"),
        pjnId = obj.longVal("pjn_id"),
        fechaActuacion = obj.strOrNull("fecha_actuacion"),
        tipo = obj.str("tipo"),
        detalle = obj.str("detalle"),
        oficina = obj.str("oficina"),
        fojasTexto = obj.str("fojas_texto"),
        tieneDocumento = obj.boolVal("tiene_documento"),
        pdfCacheado = obj.boolVal("pdf_cacheado"),
    )

    fun parseNovedadPjn(obj: JsonObject): NovedadPjn = NovedadPjn(
        id = obj.intVal("id"),
        expedienteId = obj.intVal("expediente_id"),
        clave = obj.str("clave"),
        caratula = obj.str("caratula"),
        tipo = obj.str("tipo"),
        tipoDisplay = obj.str("tipo_display").ifBlank { obj.str("tipo") },
        cantidadActuaciones = obj.intVal("cantidad_actuaciones"),
        detalle = obj.str("detalle"),
        detectadaEn = obj.str("detectada_en"),
        vista = obj.boolVal("vista"),
    )
}
