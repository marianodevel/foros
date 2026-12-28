package ar.foros.android.ui

import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import ar.foros.android.R
import ar.foros.android.ui.components.LoadingState
import ar.foros.android.ui.screens.AgendaScreen
import ar.foros.android.ui.screens.CausaDetailScreen
import ar.foros.android.ui.screens.CausasScreen
import ar.foros.android.ui.screens.ContactosScreen
import ar.foros.android.ui.screens.DashboardScreen
import ar.foros.android.ui.screens.LoginScreen
import ar.foros.android.ui.screens.PjnExpedienteDetailScreen
import ar.foros.android.ui.screens.PjnScreen
import ar.foros.android.ui.screens.SettingsScreen
import ar.foros.android.ui.screens.SipedExpedienteDetailScreen
import ar.foros.android.ui.screens.SipedScreen
import ar.foros.android.ui.screens.TableroCausaDetailScreen
import ar.foros.android.ui.screens.TableroScreen
import ar.foros.android.ui.theme.ForosTheme
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.ForosAppViewModel

private data class NavDestination(
    val route: String,
    val label: String,
    @param:DrawableRes val iconRes: Int,
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ForosApp(vm: ForosAppViewModel = viewModel()) {
    val state by vm.uiState.collectAsState()
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(state.snackbarMessage) {
        val msg = state.snackbarMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        vm.consumeSnackbar()
    }

    ForosTheme(themeMode = state.themeMode) {
        when {
            state.isBootstrapping -> LoadingState("Conectando con forOS...")
            !state.isAuthenticated -> LoginScreen(
                state = state,
                onLogin = vm::login,
                onTestConnection = vm::testConnection,
            )
            else -> {
                val session = state.session!!
                val ext = LocalForosColors.current
                val navController = rememberNavController()
                val backStack by navController.currentBackStackEntryAsState()
                val currentRoute = backStack?.destination?.route ?: "resumen"

                val destinations = buildList {
                    add(NavDestination("resumen", "Resumen", R.drawable.ic_home))
                    if (session.puedeVerCausas) {
                        add(NavDestination("causas", "Causas", R.drawable.ic_folder))
                    }
                    if (session.puedeVerTablero) {
                        add(NavDestination("tablero", "Tablero", R.drawable.ic_board))
                    }
                    if (session.puedeVerAgenda) {
                        add(NavDestination("agenda", "Agenda", R.drawable.ic_calendar))
                    }
                    if (session.puedeVerContactos) {
                        add(NavDestination("contactos", "Contactos", R.drawable.ic_contacts))
                    }
                }

                val isCausaDetail = currentRoute.startsWith("causa/")
                val isTableroDetail = currentRoute.startsWith("tablero/")
                val isSipedRoute = currentRoute == "siped" || currentRoute.startsWith("siped/")
                val isPjnRoute = currentRoute == "pjn" || currentRoute.startsWith("pjn/")
                val isSubScreen = isCausaDetail || isTableroDetail || isSipedRoute || isPjnRoute || currentRoute == "ajustes"
                val topTitle = when {
                    isCausaDetail -> state.causaDetail.causa?.numero?.ifBlank { "Causa" } ?: "Causa"
                    isTableroDetail -> "Tablero · Causa"
                    currentRoute.startsWith("siped/expediente/") ->
                        state.siped.selectedExpediente?.numeroExpediente ?: "SIPED"
                    currentRoute == "siped" -> "SIPED"
                    currentRoute.startsWith("pjn/expediente/") ->
                        state.pjn.selectedExpediente?.clave ?: "PJN"
                    currentRoute == "pjn" -> "PJN"
                    currentRoute == "ajustes" -> "Ajustes"
                    else -> destinations.firstOrNull { it.route == currentRoute }?.label ?: "forOS"
                }

                fun navigateTopLevel(route: String) {
                    navController.navigate(route) {
                        popUpTo("resumen") { saveState = true }
                        launchSingleTop = true
                        restoreState = true
                    }
                }

                Scaffold(
                    containerColor = MaterialTheme.colorScheme.background,
                    snackbarHost = { SnackbarHost(snackbarHostState) },
                    topBar = {
                        TopAppBar(
                            colors = TopAppBarDefaults.topAppBarColors(
                                containerColor = ext.navbarBackground,
                                titleContentColor = ext.navbarContent,
                                actionIconContentColor = ext.navbarContent,
                                navigationIconContentColor = ext.navbarContent,
                            ),
                            navigationIcon = {
                                if (isSubScreen) {
                                    IconButton(onClick = { navController.popBackStack() }) {
                                        Icon(
                                            painter = painterResource(R.drawable.ic_arrow_back),
                                            contentDescription = "Volver",
                                        )
                                    }
                                }
                            },
                            title = {
                                if (!isSubScreen && currentRoute == "resumen") {
                                    Image(
                                        painter = painterResource(R.drawable.ic_logo_foros),
                                        contentDescription = "forOS",
                                        contentScale = ContentScale.Fit,
                                        modifier = Modifier.height(24.dp),
                                    )
                                } else {
                                    Text(
                                        text = topTitle,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            },
                            actions = {
                                if (!isSubScreen && session.puedeVerSiped) {
                                    TextButton(onClick = { navController.navigate("siped") }) {
                                        Text("SIPED", color = ext.navbarContent)
                                    }
                                }
                                if (!isSubScreen && session.puedeVerPjn) {
                                    TextButton(onClick = { navController.navigate("pjn") }) {
                                        Text("PJN", color = ext.navbarContent)
                                    }
                                }
                                IconButton(
                                    onClick = {
                                        when {
                                            isCausaDetail ->
                                                state.causaDetail.causa?.id?.let(vm::loadCausaDetail)
                                            currentRoute == "siped" -> vm.loadSiped()
                                            currentRoute == "pjn" -> vm.loadPjn()
                                            else -> vm.refreshSessionAndData()
                                        }
                                    },
                                ) {
                                    Icon(
                                        painter = painterResource(R.drawable.ic_refresh),
                                        contentDescription = "Actualizar",
                                        modifier = Modifier.size(20.dp),
                                    )
                                }
                                if (currentRoute != "ajustes") {
                                    IconButton(onClick = { navController.navigate("ajustes") }) {
                                        Icon(
                                            painter = painterResource(R.drawable.ic_settings),
                                            contentDescription = "Ajustes",
                                            modifier = Modifier.size(20.dp),
                                        )
                                    }
                                }
                            },
                        )
                    },
                    bottomBar = {
                        if (!isSubScreen) {
                            NavigationBar {
                                destinations.forEach { dest ->
                                    NavigationBarItem(
                                        selected = currentRoute == dest.route,
                                        onClick = { navigateTopLevel(dest.route) },
                                        icon = {
                                            Icon(
                                                painter = painterResource(dest.iconRes),
                                                contentDescription = dest.label,
                                                modifier = Modifier.size(22.dp),
                                            )
                                        },
                                        label = {
                                            Text(
                                                text = dest.label,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis,
                                            )
                                        },
                                    )
                                }
                            }
                        }
                    },
                ) { innerPadding ->
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(innerPadding),
                    ) {
                        NavHost(
                            navController = navController,
                            startDestination = "resumen",
                        ) {
                            composable("resumen") {
                                DashboardScreen(
                                    state = state,
                                    onOpenCausa = { id ->
                                        vm.loadCausaDetail(id)
                                        navController.navigate("causa/$id")
                                    },
                                    onNavigateTab = ::navigateTopLevel,
                                    onRetry = vm::refreshSessionAndData,
                                )
                            }
                            composable("causas") {
                                CausasScreen(
                                    state = state,
                                    onSearch = { q -> vm.loadCausas(q, page = 1) },
                                    onLoadMore = { page -> vm.loadCausas(state.causasQuery, page = page) },
                                    onOpenCausa = { id ->
                                        vm.loadCausaDetail(id)
                                        navController.navigate("causa/$id")
                                    },
                                    onCreateCausa = vm::createCausa,
                                )
                            }
                            composable(
                                route = "causa/{causaId}",
                                arguments = listOf(navArgument("causaId") { type = NavType.IntType }),
                            ) { entry ->
                                val causaId = entry.arguments?.getInt("causaId") ?: 0
                                CausaDetailScreen(
                                    state = state,
                                    onRetry = { vm.loadCausaDetail(causaId) },
                                    onUpdateCeldaColor = vm::updateCeldaColor,
                                )
                            }
                            composable("tablero") {
                                TableroScreen(
                                    state = state,
                                    onSearch = vm::loadTableroCausas,
                                    onSelectCausa = { id -> navController.navigate("tablero/$id") },
                                    onRefresh = { vm.loadTableroCausas() },
                                )
                            }
                            composable(
                                route = "tablero/{causaId}",
                                arguments = listOf(navArgument("causaId") { type = NavType.IntType }),
                            ) { entry ->
                                val causaId = entry.arguments?.getInt("causaId") ?: 0
                                TableroCausaDetailScreen(
                                    causaId = causaId,
                                    state = state,
                                    onOpenCausaDetalle = { id ->
                                        vm.loadCausaDetail(id)
                                        navController.navigate("causa/$id")
                                    },
                                    onCreateCelda = vm::createCeldaTablero,
                                    onUpdateCelda = vm::updateCeldaTablero,
                                    onUpdateColor = vm::updateCeldaColor,
                                    onDeleteCelda = vm::deleteCelda,
                                    onToggleInactiva = vm::toggleCausaInactiva,
                                    onImportarEventos = vm::importarEventosTablero,
                                )
                            }
                            composable("siped") {
                                SipedScreen(
                                    state = state,
                                    onLogin = vm::loginSiped,
                                    onLogout = vm::logoutSiped,
                                    onSearch = { q -> vm.loadSiped(q) },
                                    onOpenExpediente = { id ->
                                        vm.openSipedExpediente(id)
                                        navController.navigate("siped/expediente/$id")
                                    },
                                    onMarcarNovedadesVistas = vm::marcarNovedadesSipedVistas,
                                    onSincronizar = vm::sincronizarSiped,
                                    onRefresh = { vm.loadSiped() },
                                )
                            }
                            composable(
                                route = "siped/expediente/{expId}",
                                arguments = listOf(navArgument("expId") { type = NavType.IntType }),
                            ) { entry ->
                                val expId = entry.arguments?.getInt("expId") ?: 0
                                SipedExpedienteDetailScreen(
                                    state = state,
                                    onRetry = { vm.openSipedExpediente(expId) },
                                )
                            }
                            composable("pjn") {
                                PjnScreen(
                                    state = state,
                                    onLogin = vm::loginPjn,
                                    onLogout = vm::logoutPjn,
                                    onSearch = { q, fav -> vm.loadPjn(q, fav) },
                                    onOpenExpediente = { id ->
                                        vm.openPjnExpediente(id)
                                        navController.navigate("pjn/expediente/$id")
                                    },
                                    onMarcarNovedadesVistas = vm::marcarNovedadesPjnVistas,
                                    onSincronizar = vm::sincronizarPjn,
                                    onRefresh = { vm.loadPjn() },
                                )
                            }
                            composable(
                                route = "pjn/expediente/{expId}",
                                arguments = listOf(navArgument("expId") { type = NavType.IntType }),
                            ) { entry ->
                                val expId = entry.arguments?.getInt("expId") ?: 0
                                PjnExpedienteDetailScreen(
                                    expedienteId = expId,
                                    state = state,
                                    onRetry = { vm.openPjnExpediente(expId) },
                                    onSincronizar = vm::sincronizarPjn,
                                )
                            }
                            composable("agenda") {
                                AgendaScreen(
                                    state = state,
                                    onRefresh = vm::loadAgenda,
                                    onOpenCausa = { id ->
                                        vm.loadCausaDetail(id)
                                        navController.navigate("causa/$id")
                                    },
                                    onUpdateEventoEstado = vm::updateEventoEstado,
                                    onUpdateCitaEstado = vm::updateCitaEstado,
                                    onCreateEvento = { causaId, tipo, titulo, inicioIso, notas, onDone ->
                                        vm.createEvento(causaId, tipo, titulo, inicioIso, false, notas, onDone)
                                    },
                                    onCreateCita = { titulo, inicioIso, lugar, notas, onDone ->
                                        vm.createCita(titulo, inicioIso, lugar, false, notas, onDone)
                                    },
                                )
                            }
                            composable("contactos") {
                                ContactosScreen(
                                    state = state,
                                    onFilter = vm::loadContactos,
                                    onCreateContacto = vm::createContacto,
                                )
                            }
                            composable("ajustes") {
                                SettingsScreen(
                                    state = state,
                                    onSetTheme = vm::setThemeMode,
                                    onTestConnection = vm::testConnection,
                                    onSaveServerUrl = vm::updateServerUrl,
                                    onLogout = vm::logout,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
