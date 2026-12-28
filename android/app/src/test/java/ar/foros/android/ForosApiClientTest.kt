package ar.foros.android.data.network

import ar.foros.android.data.model.ApiException
import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.net.InetSocketAddress
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration
import java.util.concurrent.atomic.AtomicReference

class ForosApiClientTest {
    private lateinit var server: HttpServer
    private lateinit var baseUrl: String
    private val lastAuthHeader = AtomicReference<String?>(null)
    private val lastMethod = AtomicReference<String?>(null)
    private val lastBody = AtomicReference<String?>(null)
    private val jdkHttpClient = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(3))
        .build()

    // OpenJDK HttpURLConnection rechaza PATCH (JDK-7016595); Android lo soporta vía OkHttp.
    // En tests JVM usamos java.net.http.HttpClient para enviar PATCH real sobre HTTP.
    private val client = ForosApiClient(
        connectTimeoutMs = 3_000,
        readTimeoutMs = 3_000,
        httpExecutor = { url, method, token, jsonBody, _, readTimeoutMs ->
            val builder = HttpRequest.newBuilder()
                .uri(URI.create(url))
                .timeout(Duration.ofMillis(readTimeoutMs.toLong()))
                .header("Accept", "application/json")
            if (!token.isNullOrBlank()) {
                builder.header("Authorization", "Token $token")
            }
            val publisher = if (jsonBody != null) {
                builder.header("Content-Type", "application/json; charset=utf-8")
                HttpRequest.BodyPublishers.ofString(jsonBody, Charsets.UTF_8)
            } else {
                HttpRequest.BodyPublishers.noBody()
            }
            builder.method(method, publisher)
            val resp = jdkHttpClient.send(builder.build(), HttpResponse.BodyHandlers.ofString(Charsets.UTF_8))
            resp.statusCode() to resp.body()
        },
    )

    @Before
    fun setUp() {
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        baseUrl = "http://127.0.0.1:${server.address.port}"

        server.createContext("/api/salud/") { ex ->
            respond(ex, 200, """{"status":"ok","app":"foros","api_activa":true}""")
        }
        server.createContext("/api/auth-token/") { ex ->
            capture(ex)
            respond(ex, 200, """{"token":"tok-prueba-123"}""")
        }
        server.createContext("/api/sesion/") { ex ->
            capture(ex)
            val auth = ex.requestHeaders.getFirst("Authorization")
            if (auth != "Token tok-prueba-123") {
                respond(ex, 401, """{"detail":"Invalid token."}""")
            } else {
                respond(
                    ex,
                    200,
                    """{
                        "usuario":{"username":"abog","name":"Ana Ruiz","email":"ana@estudio.ar","es_cliente":false,"es_administrador_estudio":true,"es_superusuario":false},
                        "estudio":{"id":1,"nombre":"Estudio Ruiz","slug":"estudio-ruiz"},
                        "permisos":["causas.ver","causas.crear","tablero.ver","tablero.editar","agenda.ver","contactos.ver"],
                        "funciones_activas":["causas","tablero","contactos","api_rest"]
                    }""",
                )
            }
        }
        server.createContext("/api/causas/") { ex ->
            capture(ex)
            when {
                ex.requestMethod == "POST" && ex.requestURI.path.endsWith("/toggle-inactiva/") -> {
                    respond(ex, 200, """{"id":10,"inactiva_tablero":true}""")
                }
                ex.requestMethod == "POST" && ex.requestURI.path.endsWith("/importar-eventos/") -> {
                    respond(ex, 200, """{"importados":2}""")
                }
                ex.requestMethod == "POST" -> {
                    respond(
                        ex,
                        201,
                        """{"id":10,"tipo":"judicial","tipo_display":"Judicial","numero":"CIV-10/2026","caratula":"ACTOR C/ DEMANDADO","estado":"En trámite","fecha_ult_mov":"2026-12-20","inactiva_tablero":false,"notas":"","sistema_nombre":"","referencia_externa":"","juzgado_nombre":"Juzgado 1","organismo_nombre":"","actualizado":"2026-12-20T10:00:00Z"}""",
                    )
                }
                ex.requestURI.path.endsWith("/movimientos/") -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":"m1","codigo_escrito":"E1","tipo":"DESPACHO","estado":"PUBLICADO","generado_por":"Juzgado 1","descripcion":"Téngase presente","tasa":"","fecha_presentacion":null,"fecha_firma":null,"fecha_publicacion":"2026-12-20T12:00:00Z","link_escrito":""}]}""",
                    )
                }
                else -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":10,"tipo":"judicial","tipo_display":"Judicial","numero":"CIV-10/2026","caratula":"ACTOR C/ DEMANDADO","estado":"En trámite","fecha_ult_mov":"2026-12-20","inactiva_tablero":false,"notas":"","sistema_nombre":"SIPED","referencia_externa":"99","juzgado_nombre":"Juzgado 1","organismo_nombre":"","actualizado":"2026-12-20T10:00:00Z"}]}""",
                    )
                }
            }
        }
        server.createContext("/api/tablero-celdas/") { ex ->
            capture(ex)
            when {
                ex.requestURI.path == "/api/tablero-celdas/causas/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":10,"numero":"CIV-10/2026","caratula":"ACTOR C/ DEMANDADO","estado":"En trámite","juzgado_nombre":"Juzgado 1","inactiva_tablero":false,"orden_tablero":1,"pendientes_count":1,"total_celdas":1,"celdas":[{"id":5,"causa":10,"causa_numero":"CIV-10/2026","causa_caratula":"ACTOR C/ DEMANDADO","titulo":"Presentar escrito","descripcion":"Apelación","fecha":"2026-12-28","color":"rojo","orden":0}]}]}""",
                    )
                }
                ex.requestMethod == "PATCH" && ex.requestURI.path == "/api/tablero-celdas/5/" -> {
                    respond(
                        ex,
                        200,
                        """{"id":5,"causa":10,"causa_numero":"CIV-10/2026","causa_caratula":"ACTOR C/ DEMANDADO","titulo":"Presentar escrito","descripcion":"Actualizado","fecha":"2026-12-29","color":"verde","orden":0}""",
                    )
                }
                else -> {
                    respond(
                        ex,
                        403,
                        """{"detail":"El módulo «Tablero operativo» se encuentra desactivado."}""",
                    )
                }
            }
        }
        server.createContext("/api/siped/") { ex ->
            capture(ex)
            when (ex.requestURI.path) {
                "/api/siped/estado/", "/api/siped/login/", "/api/siped/logout/" -> {
                    val conectado = !ex.requestURI.path.endsWith("/logout/")
                    respond(
                        ex,
                        200,
                        """{"conectado":$conectado,"sesion_activa":$conectado,"username":"abog.siped","ultimo_polling":"2026-12-28T10:00:00Z","ultimo_error":"","novedades_sin_ver":1,"total_expedientes":1,"cuentas":["abog.siped"]}""",
                    )
                }
                "/api/siped/expedientes/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":7,"numero_expediente":"123/2026","caratula":"PEREZ C/ LOPEZ","estado":"En trámite","fecha_ult_mov":"2026-12-27","dependencia":"Juzg. Civil 1","secretaria":"Sec. 2","localidad":"Rawson","link_detalle":"","total_movimientos":3}]}""",
                    )
                }
                "/api/siped/expedientes/7/movimientos/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":"m7","codigo_escrito":"E7","tipo":"PROVEIDO","estado":"PUBLICADO","generado_por":"Juzg. Civil 1","descripcion":"Pase a despacho","tasa":"","fecha_presentacion":null,"fecha_firma":null,"fecha_publicacion":"2026-12-27T14:00:00Z","link_escrito":""}]}""",
                    )
                }
                "/api/siped/novedades/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":3,"expediente_id":7,"numero_expediente":"123/2026","caratula":"PEREZ C/ LOPEZ","tipo":"nuevos_movimientos","tipo_display":"Nuevos movimientos","cantidad_movimientos":1,"detalle":"1 movimiento nuevo","detectada_en":"2026-12-28T09:00:00Z","vista":false}]}""",
                    )
                }
                "/api/siped/novedades/vistas/" -> {
                    respond(ex, 200, """{"actualizadas":1}""")
                }
                "/api/siped/sincronizar/" -> {
                    respond(ex, 202, """{"ok":true}""")
                }
                else -> respond(ex, 404, """{"detail":"No encontrado."}""")
            }
        }
        server.createContext("/api/pjn/") { ex ->
            capture(ex)
            when (ex.requestURI.path) {
                "/api/pjn/estado/", "/api/pjn/login/", "/api/pjn/logout/" -> {
                    val conectado = !ex.requestURI.path.endsWith("/logout/")
                    respond(
                        ex,
                        200,
                        """{"conectado":$conectado,"sesion_activa":$conectado,"cuit":"20123456789","nombre_usuario":"Ana Ruiz","ultimo_polling":"2026-12-28T10:30:00Z","ultimo_error":"","novedades_sin_ver":2,"total_expedientes":1,"cuentas":["20123456789"]}""",
                    )
                }
                "/api/pjn/expedientes/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":12,"pjn_id":9876543210,"clave":"COM 001234/2026","caratula":"GOMEZ C/ BANCO","situacion":"EN DESPACHO","fecha_ult_actuacion":"2026-12-26","camara_abreviatura":"COM","camara_descripcion":"Cámara Comercial","oficina_descripcion":"Juzgado 4","es_favorito":true,"fuera_de_tramite":false,"total_actuaciones":5}]}""",
                    )
                }
                "/api/pjn/expedientes/12/actuaciones/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":44,"pjn_id":5555555555,"fecha_actuacion":"2026-12-26","tipo":"ESCRITO","detalle":"Contesta traslado","oficina":"Juzgado 4","fojas_texto":"12/15","tiene_documento":true,"pdf_cacheado":false}]}""",
                    )
                }
                "/api/pjn/novedades/" -> {
                    respond(
                        ex,
                        200,
                        """{"count":1,"next":null,"results":[{"id":8,"expediente_id":12,"clave":"COM 001234/2026","caratula":"GOMEZ C/ BANCO","tipo":"nuevas_actuaciones","tipo_display":"Nuevas actuaciones","cantidad_actuaciones":2,"detalle":"2 actuaciones nuevas","detectada_en":"2026-12-28T09:30:00Z","vista":false}]}""",
                    )
                }
                "/api/pjn/novedades/vistas/" -> {
                    respond(ex, 200, """{"actualizadas":2}""")
                }
                "/api/pjn/sincronizar/" -> {
                    respond(ex, 202, """{"ok":true}""")
                }
                else -> respond(ex, 404, """{"detail":"No encontrado."}""")
            }
        }
        server.createContext("/api/contactos/") { ex ->
            capture(ex)
            respond(
                ex,
                400,
                """{"nombre":["Este campo es obligatorio."]}""",
            )
        }
        server.start()
    }

    @After
    fun tearDown() {
        server.stop(0)
    }

    private fun capture(ex: HttpExchange) {
        lastAuthHeader.set(ex.requestHeaders.getFirst("Authorization"))
        lastMethod.set(ex.requestMethod)
        lastBody.set(ex.requestBody.bufferedReader(Charsets.UTF_8).readText())
    }

    private fun respond(ex: HttpExchange, status: Int, json: String) {
        val bytes = json.toByteArray(Charsets.UTF_8)
        ex.responseHeaders.set("Content-Type", "application/json; charset=utf-8")
        ex.sendResponseHeaders(status, bytes.size.toLong())
        ex.responseBody.use { it.write(bytes) }
    }

    @Test
    fun flujoCompletoSaludLoginSesionYCausas() = runBlocking {
        val health = client.checkHealth(baseUrl)
        assertEquals("ok", health.status)
        assertTrue(health.apiActiva)

        val token = client.login(baseUrl, "abog", "secreto")
        assertEquals("tok-prueba-123", token)
        assertTrue(lastBody.get()!!.contains("\"username\":\"abog\""))

        val session = client.getSession(baseUrl, token)
        assertEquals("Token tok-prueba-123", lastAuthHeader.get())
        assertEquals("Estudio Ruiz", session.estudio.nombre)
        assertTrue(session.puedeVerTablero)
        assertFalse(session.puedeVerAgenda)

        val causas = client.getCausas(baseUrl, token, query = "CIV")
        assertEquals(1, causas.count)
        assertEquals("CIV-10/2026", causas.items.first().numero)
        assertEquals("SIPED", causas.items.first().sistemaNombre)

        val movs = client.getMovimientos(baseUrl, token, 10)
        assertEquals(1, movs.size)
        assertEquals("Téngase presente", movs.first().descripcion)
    }

    @Test
    fun traduceErrores401_403_y_400() = runBlocking {
        val err401 = runCatching { client.getSession(baseUrl, "mal-token") }.exceptionOrNull() as ApiException
        assertTrue(err401.isUnauthorized)

        val err403 = runCatching { client.getTableroCeldas(baseUrl, "tok-prueba-123") }.exceptionOrNull() as ApiException
        assertTrue(err403.isForbidden)
        assertTrue(err403.userMessage.contains("Tablero operativo"))

        val err400 = runCatching {
            client.createContacto(baseUrl, "tok-prueba-123", "cliente", "", "")
        }.exceptionOrNull() as ApiException
        assertEquals(400, err400.statusCode)
        assertTrue(err400.userMessage.contains("nombre"))
    }

    @Test
    fun tableroCausasToggleInactivaImportarYEditarCelda() = runBlocking {
        val token = "tok-prueba-123"
        val causas = client.getTableroCausas(baseUrl, token, query = "CIV")
        assertEquals(1, causas.size)
        assertEquals(1, causas.first().pendientesCount)
        assertEquals("Presentar escrito", causas.first().celdas.first().titulo)

        val editada = client.updateCeldaTablero(
            baseUrl = baseUrl,
            token = token,
            celdaId = 5,
            titulo = "Presentar escrito",
            descripcion = "Actualizado",
            fecha = "2026-12-29",
            color = "verde",
        )
        assertEquals("PATCH", lastMethod.get())
        assertEquals("verde", editada.color)
        assertEquals("Actualizado", editada.descripcion)

        assertTrue(client.toggleCausaInactiva(baseUrl, token, 10))
        assertEquals(2, client.importarEventosTablero(baseUrl, token, 10))
    }

    @Test
    fun flujoCompletoSiped() = runBlocking {
        val token = "tok-prueba-123"
        val estado = client.getSipedEstado(baseUrl, token)
        assertTrue(estado.conectado)
        assertEquals("abog.siped", estado.username)

        val login = client.loginSiped(baseUrl, token, "abog.siped", "clave")
        assertTrue(login.sesionActiva)
        assertTrue(lastBody.get()!!.contains("\"username\":\"abog.siped\""))

        val expedientes = client.getSipedExpedientes(baseUrl, token, query = "123")
        assertEquals(1, expedientes.size)
        assertEquals("123/2026", expedientes.first().numeroExpediente)

        val movs = client.getSipedMovimientos(baseUrl, token, 7)
        assertEquals(1, movs.size)
        assertEquals("Pase a despacho", movs.first().descripcion)

        val novedades = client.getSipedNovedades(baseUrl, token)
        assertEquals(1, novedades.size)
        assertFalse(novedades.first().vista)

        assertEquals(1, client.marcarNovedadesSipedVistas(baseUrl, token))
        client.sincronizarSiped(baseUrl, token, "novedades")
        assertTrue(lastBody.get()!!.contains("\"fase\":\"novedades\""))

        val logout = client.logoutSiped(baseUrl, token)
        assertFalse(logout.conectado)
    }

    @Test
    fun flujoCompletoPjn() = runBlocking {
        val token = "tok-prueba-123"
        val estado = client.getPjnEstado(baseUrl, token)
        assertTrue(estado.conectado)
        assertEquals("20123456789", estado.cuit)

        val login = client.loginPjn(baseUrl, token, "20123456789", "clave")
        assertTrue(login.sesionActiva)
        assertTrue(lastBody.get()!!.contains("\"cuit\":\"20123456789\""))

        val expedientes = client.getPjnExpedientes(baseUrl, token, query = "GOMEZ", soloFavoritos = true)
        assertEquals(1, expedientes.size)
        assertEquals(9876543210L, expedientes.first().pjnId)
        assertTrue(expedientes.first().esFavorito)

        val actuaciones = client.getPjnActuaciones(baseUrl, token, 12)
        assertEquals(1, actuaciones.size)
        assertEquals(5555555555L, actuaciones.first().pjnId)
        assertTrue(actuaciones.first().tieneDocumento)

        val novedades = client.getPjnNovedades(baseUrl, token)
        assertEquals(1, novedades.size)
        assertEquals(2, novedades.first().cantidadActuaciones)

        assertEquals(2, client.marcarNovedadesPjnVistas(baseUrl, token))
        client.sincronizarPjn(baseUrl, token, "actuaciones", expedienteId = 12)
        assertTrue(lastBody.get()!!.contains("\"expediente_id\":12"))

        val logout = client.logoutPjn(baseUrl, token)
        assertFalse(logout.conectado)
    }
}
