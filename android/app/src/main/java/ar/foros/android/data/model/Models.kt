package ar.foros.android.data.model

enum class ThemeMode(val label: String, val storedValue: String) {
    SISTEMA("Sistema", "sistema"),
    CLARO("Claro", "claro"),
    OSCURO("Oscuro", "oscuro");

    companion object {
        fun fromStored(value: String?): ThemeMode =
            entries.firstOrNull { it.storedValue == value } ?: SISTEMA
    }
}

data class HealthStatus(
    val status: String,
    val app: String,
    val apiActiva: Boolean,
    val latencyMs: Long,
)

data class UsuarioInfo(
    val username: String,
    val name: String,
    val email: String,
    val esCliente: Boolean,
    val esAdministradorEstudio: Boolean,
    val esSuperusuario: Boolean,
) {
    val displayName: String
        get() = name.ifBlank { username }
}

data class EstudioInfo(
    val id: Int,
    val nombre: String,
    val slug: String,
)

data class SessionInfo(
    val usuario: UsuarioInfo,
    val estudio: EstudioInfo,
    val permisos: Set<String>,
    val funcionesActivas: Set<String>,
) {
    fun tieneFuncion(codigo: String): Boolean = codigo in funcionesActivas
    fun tienePermiso(codigo: String): Boolean = codigo in permisos

    val puedeVerCausas: Boolean
        get() = tieneFuncion("causas") && tienePermiso("causas.ver")

    val puedeCrearCausas: Boolean
        get() = !usuario.esCliente && tieneFuncion("causas") && tienePermiso("causas.crear")

    val puedeVerTablero: Boolean
        get() = !usuario.esCliente && tieneFuncion("tablero") && tienePermiso("tablero.ver")

    val puedeEditarTablero: Boolean
        get() = !usuario.esCliente && tieneFuncion("tablero") && tienePermiso("tablero.editar")

    val puedeVerAgenda: Boolean
        get() = !usuario.esCliente && tieneFuncion("agenda") && tienePermiso("agenda.ver")

    val puedeCrearAgenda: Boolean
        get() = !usuario.esCliente && tieneFuncion("agenda") && tienePermiso("agenda.crear")

    val puedeVerContactos: Boolean
        get() = !usuario.esCliente && tieneFuncion("contactos") && tienePermiso("contactos.ver")

    val puedeCrearContactos: Boolean
        get() = !usuario.esCliente && tieneFuncion("contactos") && tienePermiso("contactos.crear")

    val puedeVerSiped: Boolean
        get() = !usuario.esCliente && tieneFuncion("siped")

    val puedeVerPjn: Boolean
        get() = !usuario.esCliente && tieneFuncion("pjn")
}

data class PagedResult<T>(
    val count: Int,
    val next: String?,
    val items: List<T>,
)

data class Causa(
    val id: Int,
    val tipo: String,
    val tipoDisplay: String,
    val numero: String,
    val caratula: String,
    val estado: String,
    val fechaUltMov: String?,
    val inactivaTablero: Boolean,
    val notas: String,
    val sistemaNombre: String,
    val referenciaExterna: String,
    val juzgadoNombre: String,
    val organismoNombre: String,
    val actualizado: String,
)

data class MovimientoExterno(
    val id: String,
    val codigoEscrito: String,
    val tipo: String,
    val estado: String,
    val generadoPor: String,
    val descripcion: String,
    val tasa: String,
    val fechaPresentacion: String?,
    val fechaFirma: String?,
    val fechaPublicacion: String?,
    val linkEscrito: String,
) {
    val fechaPrincipal: String?
        get() = fechaPublicacion ?: fechaFirma ?: fechaPresentacion
}

data class CeldaTablero(
    val id: Int,
    val causaId: Int,
    val causaNumero: String,
    val causaCaratula: String,
    val titulo: String,
    val descripcion: String,
    val fecha: String?,
    val color: String,
    val orden: Int,
) {
    val colorLabel: String
        get() = when (color) {
            "rojo" -> "Pendiente"
            "verde" -> "Completado"
            "azul" -> "Esperando"
            "gris" -> "Archivado"
            else -> color.replaceFirstChar { it.uppercase() }
        }
}

data class Evento(
    val id: Int,
    val causaId: Int,
    val causaNumero: String,
    val causaCaratula: String,
    val tipo: String,
    val tipoDisplay: String,
    val titulo: String,
    val inicio: String,
    val fin: String?,
    val todoElDia: Boolean,
    val estado: String,
    val estadoDisplay: String,
    val notas: String,
)

data class Cita(
    val id: Int,
    val contactoId: Int?,
    val contactoNombre: String,
    val lugar: String,
    val titulo: String,
    val inicio: String,
    val fin: String?,
    val todoElDia: Boolean,
    val estado: String,
    val estadoDisplay: String,
    val notas: String,
)

data class Contacto(
    val id: Int,
    val tipo: String,
    val tipoDisplay: String,
    val nombre: String,
    val notas: String,
    val activo: Boolean,
)

data class CausaTablero(
    val id: Int,
    val numero: String,
    val caratula: String,
    val estado: String,
    val juzgadoNombre: String,
    val inactivaTablero: Boolean,
    val ordenTablero: Int,
    val pendientesCount: Int,
    val totalCeldas: Int,
    val celdas: List<CeldaTablero>,
)

data class SipedEstado(
    val conectado: Boolean = false,
    val sesionActiva: Boolean = false,
    val username: String = "",
    val ultimoPolling: String? = null,
    val ultimoError: String = "",
    val novedadesSinVer: Int = 0,
    val totalExpedientes: Int = 0,
    val cuentas: List<String> = emptyList(),
)

data class ExpedienteSiped(
    val id: Int,
    val numeroExpediente: String,
    val caratula: String,
    val estado: String,
    val fechaUltMov: String?,
    val dependencia: String,
    val secretaria: String,
    val localidad: String,
    val linkDetalle: String,
    val totalMovimientos: Int,
)

data class NovedadSiped(
    val id: Int,
    val expedienteId: Int,
    val numeroExpediente: String,
    val caratula: String,
    val tipo: String,
    val tipoDisplay: String,
    val cantidadMovimientos: Int,
    val detalle: String,
    val detectadaEn: String,
    val vista: Boolean,
)

data class PjnEstado(
    val conectado: Boolean = false,
    val sesionActiva: Boolean = false,
    val cuit: String = "",
    val nombreUsuario: String = "",
    val ultimoPolling: String? = null,
    val ultimoError: String = "",
    val novedadesSinVer: Int = 0,
    val totalExpedientes: Int = 0,
    val cuentas: List<String> = emptyList(),
)

data class ExpedientePjn(
    val id: Int,
    val pjnId: Long,
    val clave: String,
    val caratula: String,
    val situacion: String,
    val fechaUltActuacion: String?,
    val camaraAbreviatura: String,
    val camaraDescripcion: String,
    val oficinaDescripcion: String,
    val esFavorito: Boolean,
    val fueraDeTramite: Boolean,
    val totalActuaciones: Int,
)

data class ActuacionPjn(
    val id: Int,
    val pjnId: Long,
    val fechaActuacion: String?,
    val tipo: String,
    val detalle: String,
    val oficina: String,
    val fojasTexto: String,
    val tieneDocumento: Boolean,
    val pdfCacheado: Boolean,
)

data class NovedadPjn(
    val id: Int,
    val expedienteId: Int,
    val clave: String,
    val caratula: String,
    val tipo: String,
    val tipoDisplay: String,
    val cantidadActuaciones: Int,
    val detalle: String,
    val detectadaEn: String,
    val vista: Boolean,
)

class ApiException(
    val statusCode: Int?,
    val userMessage: String,
    cause: Throwable? = null,
) : Exception(userMessage, cause) {
    val isUnauthorized: Boolean get() = statusCode == 401
    val isForbidden: Boolean get() = statusCode == 403
}

object CatalogosForos {
    val coloresTablero = listOf(
        "rojo" to "Pendiente",
        "azul" to "Esperando",
        "verde" to "Completado",
        "gris" to "Archivado",
    )

    val tiposCausa = listOf(
        "judicial" to "Judicial",
        "administrativa" to "Administrativa",
    )

    val tiposEvento = listOf(
        "audiencia" to "Audiencia",
        "vencimiento" to "Vencimiento",
        "tarea" to "Tarea",
    )

    val estadosActividad = listOf(
        "pendiente" to "Pendiente",
        "cumplido" to "Cumplido",
        "cancelado" to "Cancelado",
    )

    val tiposContacto = listOf(
        "cliente" to "Cliente",
        "contraparte" to "Contraparte",
        "abogado" to "Abogado",
        "juzgado" to "Juzgado",
        "organismo" to "Organismo",
        "perito" to "Perito",
        "tercero" to "Tercero",
    )

    val etiquetasFunciones = mapOf(
        "causas" to "Causas",
        "tablero" to "Tablero operativo",
        "agenda" to "Agenda y calendario",
        "contactos" to "Contactos",
        "siped" to "Integración SIPED",
        "pjn" to "Integración PJN",
        "portal_clientes" to "Portal de clientes",
        "api_rest" to "API REST",
        "registro_publico" to "Registro público",
        "mfa" to "MFA",
    )
}
