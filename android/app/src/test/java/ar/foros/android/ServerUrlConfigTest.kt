package ar.foros.android.data.network

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerUrlConfigTest {

    @Test
    fun normalizaIpLocalYAgregaHttp() {
        val res = ServerUrlConfig.normalizeBaseUrl("192.168.1.25:8000/", allowHttp = true)
        assertTrue(res.isSuccess)
        assertEquals("http://192.168.1.25:8000", res.getOrThrow())
        assertTrue(ServerUrlConfig.isLocalNetworkUrl(res.getOrThrow()))
    }

    @Test
    fun normalizaEmuladorYQuitaSufijoApi() {
        val res = ServerUrlConfig.normalizeBaseUrl("http://10.0.2.2:8000/api/", allowHttp = true)
        assertTrue(res.isSuccess)
        assertEquals("http://10.0.2.2:8000", res.getOrThrow())
        assertTrue(ServerUrlConfig.isLocalNetworkUrl(res.getOrThrow()))
    }

    @Test
    fun normalizaDominioPublicoAHttps() {
        val res = ServerUrlConfig.normalizeBaseUrl("estudio.foros.com.ar/api", allowHttp = false)
        assertTrue(res.isSuccess)
        assertEquals("https://estudio.foros.com.ar", res.getOrThrow())
        assertFalse(ServerUrlConfig.isLocalNetworkUrl(res.getOrThrow()))
    }

    @Test
    fun rechazaHttpCuandoSoloSePermiteHttps() {
        val res = ServerUrlConfig.normalizeBaseUrl("http://estudio.foros.com.ar", allowHttp = false)
        assertTrue(res.isFailure)
    }

    @Test
    fun rechazaUrlVaciaOEsquemaInvalido() {
        assertTrue(ServerUrlConfig.normalizeBaseUrl("   ").isFailure)
        assertTrue(ServerUrlConfig.normalizeBaseUrl("ftp://192.168.1.5:8000").isFailure)
    }
}
