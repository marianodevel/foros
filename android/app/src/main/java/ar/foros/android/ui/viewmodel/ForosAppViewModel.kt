package ar.foros.android.ui.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ar.foros.android.BuildConfig
import ar.foros.android.data.local.SessionStorage
import ar.foros.android.data.local.SharedPreferencesSessionStore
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
import ar.foros.android.data.model.PjnEstado
import ar.foros.android.data.model.SessionInfo
import ar.foros.android.data.model.SipedEstado
import ar.foros.android.data.model.ThemeMode
import ar.foros.android.data.network.ForosApiClient
import ar.foros.android.data.network.ServerUrlConfig
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class CausaDetailState(
    val causa: Causa? = null,
    val movimientos: List<MovimientoExterno> = emptyList(),
    val celdas: List<CeldaTablero> = emptyList(),
    val eventos: List<Evento> = emptyList(),
    val isLoading: Boolean = false,
    val error: String? = null,
)

data class HealthCheckState(
    val isChecking: Boolean = false,
    val status: HealthStatus? = null,
    val error: String? = null,
)

data class SipedUiState(
    val estado: SipedEstado = SipedEstado(),
    val expedientes: List<ExpedienteSiped> = emptyList(),
    val query: String = "",
    val novedades: List<NovedadSiped> = emptyList(),
    val selectedExpediente: ExpedienteSiped? = null,
    val movimientos: List<MovimientoExterno> = emptyList(),
    val isLoading: Boolean = false,
    val isLoggingIn: Boolean = false,
    val isLoadingMovimientos: Boolean = false,
    val error: String? = null,
)

data class PjnUiState(
    val estado: PjnEstado = PjnEstado(),
    val expedientes: List<ExpedientePjn> = emptyList(),
    val query: String = "",
    val soloFavoritos: Boolean = false,
    val novedades: List<NovedadPjn> = emptyList(),
    val selectedExpediente: ExpedientePjn? = null,
    val actuaciones: List<ActuacionPjn> = emptyList(),
    val isLoading: Boolean = false,
    val isLoggingIn: Boolean = false,
    val isLoadingActuaciones: Boolean = false,
    val error: String? = null,
)

data class AppUiState(
    val isBootstrapping: Boolean = true,
    val serverUrl: String = BuildConfig.DEFAULT_API_BASE_URL,
    val token: String? = null,
    val savedUsername: String = "",
    val session: SessionInfo? = null,
    val themeMode: ThemeMode = ThemeMode.SISTEMA,
    val isLoggingIn: Boolean = false,
    val loginError: String? = null,
    val healthCheck: HealthCheckState = HealthCheckState(),
    val isRefreshing: Boolean = false,
    val generalError: String? = null,
    val snackbarMessage: String? = null,
    val causas: List<Causa> = emptyList(),
    val causasCount: Int = 0,
    val causasQuery: String = "",
    val causasNextPage: Int? = null,
    val isLoadingCausas: Boolean = false,
    val causaDetail: CausaDetailState = CausaDetailState(),
    val tableroCausas: List<CausaTablero> = emptyList(),
    val tableroQuery: String = "",
    val tableroCeldas: List<CeldaTablero> = emptyList(),
    val tableroFilterColor: String = "",
    val isLoadingTablero: Boolean = false,
    val eventos: List<Evento> = emptyList(),
    val citas: List<Cita> = emptyList(),
    val isLoadingAgenda: Boolean = false,
    val contactos: List<Contacto> = emptyList(),
    val contactosQuery: String = "",
    val contactosFilterTipo: String = "",
    val isLoadingContactos: Boolean = false,
    val siped: SipedUiState = SipedUiState(),
    val pjn: PjnUiState = PjnUiState(),
) {
    val isAuthenticated: Boolean get() = !token.isNullOrBlank() && session != null
}

class ForosAppViewModel(application: Application) : AndroidViewModel(application) {
    private val store: SessionStorage = SharedPreferencesSessionStore(application)
    private val api = ForosApiClient()

    private val _uiState = MutableStateFlow(
        AppUiState(
            serverUrl = store.serverUrl,
            token = store.authToken,
            savedUsername = store.username.orEmpty(),
            themeMode = store.themeMode,
        ),
    )
    val uiState: StateFlow<AppUiState> = _uiState.asStateFlow()

    init {
        bootstrap()
    }

    private fun bootstrap() {
        val token = store.authToken
        val url = store.serverUrl
        if (token.isNullOrBlank() || url.isBlank()) {
            _uiState.update { it.copy(isBootstrapping = false) }
            return
        }
        viewModelScope.launch {
            try {
                val session = api.getSession(url, token)
                _uiState.update {
                    it.copy(
                        isBootstrapping = false,
                        session = session,
                        savedUsername = session.usuario.username,
                        loginError = null,
                    )
                }
                refreshAll()
            } catch (exc: ApiException) {
                if (exc.isUnauthorized) {
                    store.clearAuth()
                    _uiState.update {
                        it.copy(
                            isBootstrapping = false,
                            token = null,
                            session = null,
                            loginError = "Tu sesión venció. Volvé a ingresar.",
                        )
                    }
                } else {
                    _uiState.update {
                        it.copy(
                            isBootstrapping = false,
                            loginError = exc.userMessage,
                        )
                    }
                }
            }
        }
    }

    fun consumeSnackbar() {
        _uiState.update { it.copy(snackbarMessage = null) }
    }

    fun setThemeMode(mode: ThemeMode) {
        store.themeMode = mode
        _uiState.update { it.copy(themeMode = mode) }
    }

    fun testConnection(rawUrl: String) {
        val normalized = ServerUrlConfig.normalizeBaseUrl(
            raw = rawUrl,
            allowHttp = BuildConfig.ALLOW_LOCAL_HTTP,
        )
        normalized.onFailure { err ->
            _uiState.update {
                it.copy(
                    healthCheck = HealthCheckState(
                        isChecking = false,
                        status = null,
                        error = err.message ?: "URL inválida.",
                    ),
                )
            }
            return
        }
        val cleanUrl = normalized.getOrThrow()
        store.serverUrl = cleanUrl
        _uiState.update {
            it.copy(
                serverUrl = cleanUrl,
                healthCheck = HealthCheckState(isChecking = true),
            )
        }
        viewModelScope.launch {
            try {
                val health = api.checkHealth(cleanUrl)
                _uiState.update {
                    it.copy(
                        healthCheck = HealthCheckState(
                            isChecking = false,
                            status = health,
                            error = if (health.apiActiva) null else "El servidor responde, pero la API REST está desactivada.",
                        ),
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update {
                    it.copy(
                        healthCheck = HealthCheckState(
                            isChecking = false,
                            status = null,
                            error = exc.userMessage,
                        ),
                    )
                }
            }
        }
    }

    fun updateServerUrl(rawUrl: String): Boolean {
        val normalized = ServerUrlConfig.normalizeBaseUrl(
            raw = rawUrl,
            allowHttp = BuildConfig.ALLOW_LOCAL_HTTP,
        )
        normalized.onFailure { err ->
            _uiState.update {
                it.copy(snackbarMessage = err.message ?: "URL inválida.")
            }
            return false
        }
        val cleanUrl = normalized.getOrThrow()
        store.serverUrl = cleanUrl
        _uiState.update {
            it.copy(
                serverUrl = cleanUrl,
                healthCheck = HealthCheckState(),
                snackbarMessage = "Servidor actualizado: $cleanUrl",
            )
        }
        if (_uiState.value.isAuthenticated) {
            refreshSessionAndData()
        }
        return true
    }

    fun login(rawUrl: String, username: String, password: String) {
        val normalized = ServerUrlConfig.normalizeBaseUrl(
            raw = rawUrl,
            allowHttp = BuildConfig.ALLOW_LOCAL_HTTP,
        )
        normalized.onFailure { err ->
            _uiState.update { it.copy(loginError = err.message ?: "Dirección de servidor inválida.") }
            return
        }
        if (username.isBlank() || password.isEmpty()) {
            _uiState.update { it.copy(loginError = "Ingresá usuario y contraseña.") }
            return
        }

        val cleanUrl = normalized.getOrThrow()
        store.serverUrl = cleanUrl
        _uiState.update {
            it.copy(
                serverUrl = cleanUrl,
                isLoggingIn = true,
                loginError = null,
            )
        }

        viewModelScope.launch {
            try {
                val token = api.login(cleanUrl, username, password)
                val session = api.getSession(cleanUrl, token)
                store.authToken = token
                store.username = session.usuario.username
                _uiState.update {
                    it.copy(
                        isLoggingIn = false,
                        token = token,
                        session = session,
                        savedUsername = session.usuario.username,
                        loginError = null,
                        generalError = null,
                    )
                }
                refreshAll()
            } catch (exc: ApiException) {
                _uiState.update {
                    it.copy(
                        isLoggingIn = false,
                        loginError = exc.userMessage,
                    )
                }
            }
        }
    }

    fun logout() {
        store.clearAuth()
        _uiState.update {
            AppUiState(
                isBootstrapping = false,
                serverUrl = it.serverUrl,
                savedUsername = it.savedUsername,
                themeMode = it.themeMode,
            )
        }
    }

    private fun handleApiError(exc: ApiException, fallbackMessage: String? = null) {
        if (exc.isUnauthorized) {
            store.clearAuth()
            _uiState.update {
                AppUiState(
                    isBootstrapping = false,
                    serverUrl = it.serverUrl,
                    savedUsername = it.savedUsername,
                    themeMode = it.themeMode,
                    loginError = "Tu sesión expiró. Ingresá nuevamente.",
                )
            }
        } else {
            _uiState.update {
                it.copy(
                    generalError = exc.userMessage,
                    snackbarMessage = fallbackMessage ?: exc.userMessage,
                )
            }
        }
    }

    fun refreshSessionAndData() {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isRefreshing = true, generalError = null) }
            try {
                val session = api.getSession(url, token)
                _uiState.update { it.copy(session = session) }
                refreshAll()
            } catch (exc: ApiException) {
                handleApiError(exc)
            } finally {
                _uiState.update { it.copy(isRefreshing = false) }
            }
        }
    }

    fun refreshAll() {
        val session = _uiState.value.session ?: return
        _uiState.update { it.copy(generalError = null) }
        if (session.puedeVerCausas) loadCausas(_uiState.value.causasQuery, page = 1)
        if (session.puedeVerTablero) {
            loadTableroCausas(_uiState.value.tableroQuery)
            loadTablero(_uiState.value.tableroFilterColor)
        }
        if (session.puedeVerAgenda) loadAgenda()
        if (session.puedeVerContactos) {
            loadContactos(_uiState.value.contactosQuery, _uiState.value.contactosFilterTipo)
        }
        if (session.puedeVerSiped) loadSiped()
        if (session.puedeVerPjn) loadPjn()
    }

    fun loadCausas(query: String = _uiState.value.causasQuery, page: Int = 1) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(causasQuery = query, isLoadingCausas = true) }
        viewModelScope.launch {
            try {
                val res = api.getCausas(url, token, query = query, page = page)
                _uiState.update { state ->
                    val merged = if (page > 1) state.causas + res.items else res.items
                    state.copy(
                        causas = merged,
                        causasCount = res.count,
                        causasNextPage = if (res.next != null) page + 1 else null,
                        isLoadingCausas = false,
                        generalError = null,
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(isLoadingCausas = false) }
                handleApiError(exc)
            }
        }
    }

    fun createCausa(
        tipo: String,
        numero: String,
        caratula: String,
        estado: String,
        notas: String,
        onSuccess: () -> Unit,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.createCausa(url, token, tipo, numero, caratula, estado, notas)
                _uiState.update { it.copy(snackbarMessage = "Causa creada.") }
                loadCausas(query = "", page = 1)
                onSuccess()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun loadCausaDetail(causaId: Int) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        val session = _uiState.value.session ?: return
        _uiState.update { it.copy(causaDetail = CausaDetailState(isLoading = true)) }
        viewModelScope.launch {
            try {
                val causa = api.getCausa(url, token, causaId)
                val movimientos = try {
                    api.getMovimientos(url, token, causaId)
                } catch (_: ApiException) {
                    emptyList()
                }
                val celdas = if (session.puedeVerTablero) {
                    try {
                        api.getTableroCeldas(url, token, causaId = causaId).items
                    } catch (_: ApiException) {
                        emptyList()
                    }
                } else {
                    emptyList()
                }
                val eventos = if (session.puedeVerAgenda) {
                    try {
                        api.getEventos(url, token, causaId = causaId).items
                    } catch (_: ApiException) {
                        emptyList()
                    }
                } else {
                    emptyList()
                }
                _uiState.update {
                    it.copy(
                        causaDetail = CausaDetailState(
                            causa = causa,
                            movimientos = movimientos,
                            celdas = celdas,
                            eventos = eventos,
                            isLoading = false,
                        ),
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update {
                    it.copy(causaDetail = CausaDetailState(isLoading = false, error = exc.userMessage))
                }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun loadTableroCausas(query: String = _uiState.value.tableroQuery) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(tableroQuery = query, isLoadingTablero = true) }
        viewModelScope.launch {
            try {
                val causas = api.getTableroCausas(url, token, query = query)
                _uiState.update {
                    it.copy(
                        tableroCausas = causas,
                        tableroCeldas = causas.flatMap { c -> c.celdas },
                        isLoadingTablero = false,
                        generalError = null,
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(isLoadingTablero = false) }
                handleApiError(exc)
            }
        }
    }

    fun loadTablero(color: String = _uiState.value.tableroFilterColor) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(tableroFilterColor = color, isLoadingTablero = true) }
        viewModelScope.launch {
            try {
                val res = api.getTableroCeldas(url, token, color = color.ifBlank { null })
                _uiState.update {
                    it.copy(
                        tableroCeldas = res.items,
                        isLoadingTablero = false,
                        generalError = null,
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(isLoadingTablero = false) }
                handleApiError(exc)
            }
        }
    }

    fun createCeldaTablero(
        causaId: Int,
        titulo: String,
        descripcion: String,
        fecha: String?,
        color: String,
        onSuccess: () -> Unit,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.createCeldaTablero(url, token, causaId, titulo, descripcion, fecha, color)
                _uiState.update { it.copy(snackbarMessage = "Pendiente agregado al tablero.") }
                loadTableroCausas()
                if (_uiState.value.causaDetail.causa?.id == causaId) {
                    loadCausaDetail(causaId)
                }
                onSuccess()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun updateCeldaTablero(
        celdaId: Int,
        titulo: String,
        descripcion: String,
        fecha: String?,
        color: String,
        onSuccess: () -> Unit,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.updateCeldaTablero(url, token, celdaId, titulo, descripcion, fecha, color)
                _uiState.update { it.copy(snackbarMessage = "Pendiente actualizado.") }
                loadTableroCausas()
                _uiState.value.causaDetail.causa?.id?.let { loadCausaDetail(it) }
                onSuccess()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun updateCeldaColor(celdaId: Int, color: String) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.updateCeldaTableroColor(url, token, celdaId, color)
                _uiState.update { it.copy(snackbarMessage = "Estado actualizado.") }
                loadTableroCausas()
                _uiState.value.causaDetail.causa?.id?.let { loadCausaDetail(it) }
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun deleteCelda(celdaId: Int) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.deleteCeldaTablero(url, token, celdaId)
                _uiState.update { it.copy(snackbarMessage = "Celda eliminada.") }
                loadTableroCausas()
                _uiState.value.causaDetail.causa?.id?.let { loadCausaDetail(it) }
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun toggleCausaInactiva(causaId: Int) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                val inactiva = api.toggleCausaInactiva(url, token, causaId)
                _uiState.update {
                    it.copy(
                        snackbarMessage = if (inactiva) {
                            "Causa marcada como inactiva en el tablero."
                        } else {
                            "Causa reactivada en el tablero."
                        },
                    )
                }
                loadTableroCausas()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun importarEventosTablero(causaId: Int) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                val importados = api.importarEventosTablero(url, token, causaId)
                _uiState.update {
                    it.copy(
                        snackbarMessage = if (importados > 0) {
                            "Se importaron $importados evento(s) de agenda."
                        } else {
                            "No había eventos nuevos para importar."
                        },
                    )
                }
                loadTableroCausas()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    // ---- SIPED ----

    fun loadSiped(query: String = _uiState.value.siped.query) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(siped = it.siped.copy(isLoading = true, query = query, error = null)) }
        viewModelScope.launch {
            try {
                val estado = api.getSipedEstado(url, token)
                val expedientes = if (estado.conectado) {
                    api.getSipedExpedientes(url, token, query = query)
                } else {
                    emptyList()
                }
                val novedades = if (estado.conectado) {
                    api.getSipedNovedades(url, token)
                } else {
                    emptyList()
                }
                _uiState.update {
                    it.copy(
                        siped = it.siped.copy(
                            estado = estado,
                            expedientes = expedientes,
                            novedades = novedades,
                            isLoading = false,
                            error = null,
                        ),
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(siped = it.siped.copy(isLoading = false, error = exc.userMessage)) }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun loginSiped(username: String, password: String) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(siped = it.siped.copy(isLoggingIn = true, error = null)) }
        viewModelScope.launch {
            try {
                val estado = api.loginSiped(url, token, username, password)
                _uiState.update {
                    it.copy(
                        siped = it.siped.copy(estado = estado, isLoggingIn = false, error = null),
                        snackbarMessage = "Sesión SIPED iniciada.",
                    )
                }
                loadSiped()
            } catch (exc: ApiException) {
                _uiState.update { it.copy(siped = it.siped.copy(isLoggingIn = false, error = exc.userMessage)) }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun logoutSiped() {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                val estado = api.logoutSiped(url, token)
                _uiState.update {
                    it.copy(
                        siped = it.siped.copy(estado = estado),
                        snackbarMessage = "Sesión SIPED desconectada.",
                    )
                }
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun openSipedExpediente(expedienteId: Int) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        val exp = _uiState.value.siped.expedientes.firstOrNull { it.id == expedienteId }
        _uiState.update {
            it.copy(
                siped = it.siped.copy(
                    selectedExpediente = exp,
                    movimientos = emptyList(),
                    isLoadingMovimientos = true,
                    error = null,
                ),
            )
        }
        viewModelScope.launch {
            try {
                val movs = api.getSipedMovimientos(url, token, expedienteId)
                _uiState.update {
                    it.copy(
                        siped = it.siped.copy(
                            movimientos = movs,
                            isLoadingMovimientos = false,
                        ),
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update {
                    it.copy(
                        siped = it.siped.copy(
                            isLoadingMovimientos = false,
                            error = exc.userMessage,
                        ),
                    )
                }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun marcarNovedadesSipedVistas() {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.marcarNovedadesSipedVistas(url, token)
                _uiState.update { it.copy(snackbarMessage = "Novedades SIPED marcadas como vistas.") }
                loadSiped()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun sincronizarSiped(fase: String, label: String) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.sincronizarSiped(url, token, fase)
                _uiState.update { it.copy(snackbarMessage = "Se encoló: $label.") }
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    // ---- PJN ----

    fun loadPjn(
        query: String = _uiState.value.pjn.query,
        soloFavoritos: Boolean = _uiState.value.pjn.soloFavoritos,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update {
            it.copy(
                pjn = it.pjn.copy(
                    isLoading = true,
                    query = query,
                    soloFavoritos = soloFavoritos,
                    error = null,
                ),
            )
        }
        viewModelScope.launch {
            try {
                val estado = api.getPjnEstado(url, token)
                val expedientes = if (estado.conectado) {
                    api.getPjnExpedientes(url, token, query = query, soloFavoritos = soloFavoritos)
                } else {
                    emptyList()
                }
                val novedades = if (estado.conectado) {
                    api.getPjnNovedades(url, token)
                } else {
                    emptyList()
                }
                _uiState.update {
                    it.copy(
                        pjn = it.pjn.copy(
                            estado = estado,
                            expedientes = expedientes,
                            novedades = novedades,
                            isLoading = false,
                            error = null,
                        ),
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(pjn = it.pjn.copy(isLoading = false, error = exc.userMessage)) }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun loginPjn(cuit: String, password: String) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(pjn = it.pjn.copy(isLoggingIn = true, error = null)) }
        viewModelScope.launch {
            try {
                val estado = api.loginPjn(url, token, cuit, password)
                _uiState.update {
                    it.copy(
                        pjn = it.pjn.copy(estado = estado, isLoggingIn = false, error = null),
                        snackbarMessage = "Sesión PJN iniciada.",
                    )
                }
                loadPjn()
            } catch (exc: ApiException) {
                _uiState.update { it.copy(pjn = it.pjn.copy(isLoggingIn = false, error = exc.userMessage)) }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun logoutPjn() {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                val estado = api.logoutPjn(url, token)
                _uiState.update {
                    it.copy(
                        pjn = it.pjn.copy(estado = estado),
                        snackbarMessage = "Sesión PJN desconectada.",
                    )
                }
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun openPjnExpediente(expedienteId: Int) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        val exp = _uiState.value.pjn.expedientes.firstOrNull { it.id == expedienteId }
        _uiState.update {
            it.copy(
                pjn = it.pjn.copy(
                    selectedExpediente = exp,
                    actuaciones = emptyList(),
                    isLoadingActuaciones = true,
                    error = null,
                ),
            )
        }
        viewModelScope.launch {
            try {
                val acts = api.getPjnActuaciones(url, token, expedienteId)
                _uiState.update {
                    it.copy(
                        pjn = it.pjn.copy(
                            actuaciones = acts,
                            isLoadingActuaciones = false,
                        ),
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update {
                    it.copy(
                        pjn = it.pjn.copy(
                            isLoadingActuaciones = false,
                            error = exc.userMessage,
                        ),
                    )
                }
                if (exc.isUnauthorized) handleApiError(exc)
            }
        }
    }

    fun marcarNovedadesPjnVistas() {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.marcarNovedadesPjnVistas(url, token)
                _uiState.update { it.copy(snackbarMessage = "Novedades PJN marcadas como vistas.") }
                loadPjn()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun sincronizarPjn(tipo: String, label: String, expedienteId: Int? = null) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.sincronizarPjn(url, token, tipo, expedienteId)
                _uiState.update { it.copy(snackbarMessage = "Se encoló: $label.") }
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun loadAgenda() {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update { it.copy(isLoadingAgenda = true) }
        viewModelScope.launch {
            try {
                val eventos = api.getEventos(url, token).items
                val citas = api.getCitas(url, token).items
                _uiState.update {
                    it.copy(
                        eventos = eventos,
                        citas = citas,
                        isLoadingAgenda = false,
                        generalError = null,
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(isLoadingAgenda = false) }
                handleApiError(exc)
            }
        }
    }

    fun createEvento(
        causaId: Int,
        tipo: String,
        titulo: String,
        inicioIso: String,
        todoElDia: Boolean,
        notas: String,
        onSuccess: () -> Unit,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.createEvento(url, token, causaId, tipo, titulo, inicioIso, todoElDia, notas)
                _uiState.update { it.copy(snackbarMessage = "Evento creado.") }
                loadAgenda()
                onSuccess()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun updateEventoEstado(eventoId: Int, estado: String) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.updateEventoEstado(url, token, eventoId, estado)
                _uiState.update { it.copy(snackbarMessage = "Estado de evento actualizado.") }
                loadAgenda()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun createCita(
        titulo: String,
        inicioIso: String,
        lugar: String,
        todoElDia: Boolean,
        notas: String,
        onSuccess: () -> Unit,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.createCita(url, token, titulo, inicioIso, lugar, todoElDia, notas)
                _uiState.update { it.copy(snackbarMessage = "Cita creada.") }
                loadAgenda()
                onSuccess()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun updateCitaEstado(citaId: Int, estado: String) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.updateCitaEstado(url, token, citaId, estado)
                _uiState.update { it.copy(snackbarMessage = "Estado de cita actualizado.") }
                loadAgenda()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }

    fun loadContactos(
        query: String = _uiState.value.contactosQuery,
        tipo: String = _uiState.value.contactosFilterTipo,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        _uiState.update {
            it.copy(
                contactosQuery = query,
                contactosFilterTipo = tipo,
                isLoadingContactos = true,
            )
        }
        viewModelScope.launch {
            try {
                val res = api.getContactos(url, token, query = query, tipo = tipo)
                _uiState.update {
                    it.copy(
                        contactos = res.items,
                        isLoadingContactos = false,
                        generalError = null,
                    )
                }
            } catch (exc: ApiException) {
                _uiState.update { it.copy(isLoadingContactos = false) }
                handleApiError(exc)
            }
        }
    }

    fun createContacto(
        tipo: String,
        nombre: String,
        notas: String,
        onSuccess: () -> Unit,
    ) {
        val token = _uiState.value.token ?: return
        val url = _uiState.value.serverUrl
        viewModelScope.launch {
            try {
                api.createContacto(url, token, tipo, nombre, notas)
                _uiState.update { it.copy(snackbarMessage = "Contacto creado.") }
                loadContactos()
                onSuccess()
            } catch (exc: ApiException) {
                handleApiError(exc)
            }
        }
    }
}
