package ar.foros.android.data.model

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SessionModelsTest {

    @Test
    fun miembroRespetaFuncionesActivasYPermisos() {
        val session = SessionInfo(
            usuario = UsuarioInfo("abog", "Abogado", "a@b.com", false, false, false),
            estudio = EstudioInfo(1, "Estudio", "estudio"),
            permisos = setOf("causas.ver", "tablero.ver", "agenda.ver"),
            funcionesActivas = setOf("causas", "tablero", "siped", "api_rest"),
        )
        assertTrue(session.puedeVerCausas)
        assertTrue(session.puedeVerTablero)
        assertFalse(session.puedeCrearCausas)
        assertFalse(session.puedeVerAgenda)
        assertFalse(session.puedeVerContactos)
        assertTrue(session.puedeVerSiped)
        assertFalse(session.puedeVerPjn)
    }

    @Test
    fun clienteSoloVeCausas() {
        val session = SessionInfo(
            usuario = UsuarioInfo("cli", "Cliente", "c@b.com", true, false, false),
            estudio = EstudioInfo(1, "Estudio", "estudio"),
            permisos = setOf("causas.ver", "tablero.ver", "agenda.ver", "contactos.ver"),
            funcionesActivas = setOf("causas", "tablero", "agenda", "contactos", "siped", "pjn", "portal_clientes"),
        )
        assertTrue(session.puedeVerCausas)
        assertFalse(session.puedeCrearCausas)
        assertFalse(session.puedeVerTablero)
        assertFalse(session.puedeVerAgenda)
        assertFalse(session.puedeVerContactos)
        assertFalse(session.puedeVerSiped)
        assertFalse(session.puedeVerPjn)
    }
}
