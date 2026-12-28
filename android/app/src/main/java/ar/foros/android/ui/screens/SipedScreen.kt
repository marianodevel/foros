package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ar.foros.android.R
import ar.foros.android.ui.components.EmptyState
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.LoadingState
import ar.foros.android.ui.components.MonoBadge
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.components.formatearFechaCorta
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

@Composable
fun SipedScreen(
    state: AppUiState,
    onLogin: (username: String, password: String) -> Unit,
    onLogout: () -> Unit,
    onSearch: (String) -> Unit,
    onOpenExpediente: (Int) -> Unit,
    onMarcarNovedadesVistas: () -> Unit,
    onSincronizar: (fase: String, label: String) -> Unit,
    onRefresh: () -> Unit,
) {
    val ext = LocalForosColors.current
    val siped = state.siped
    val estado = siped.estado

    if (!estado.conectado || !estado.sesionActiva) {
        var user by rememberSaveable(estado.username) { mutableStateOf(estado.username) }
        var pass by rememberSaveable { mutableStateOf("") }
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, ext.borderDefault),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("Acceso SIPED", style = MaterialTheme.typography.titleLarge)
                            if (estado.conectado && !estado.sesionActiva) {
                                StatusPill(label = "Sesión vencida", palette = ext.pending)
                            }
                        }
                        Text(
                            text = "Ingresá tus credenciales de la intranet SIPED para sincronizar y consultar expedientes.",
                            style = MaterialTheme.typography.bodySmall,
                            color = ext.textMuted,
                        )
                        if (siped.error != null) ErrorBanner(message = siped.error)
                        if (estado.ultimoError.isNotBlank()) ErrorBanner(message = estado.ultimoError)
                        OutlinedTextField(
                            value = user,
                            onValueChange = { user = it },
                            label = { Text("Usuario SIPED") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        OutlinedTextField(
                            value = pass,
                            onValueChange = { pass = it },
                            label = { Text("Contraseña SIPED") },
                            singleLine = true,
                            visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Button(
                            onClick = { onLogin(user, pass) },
                            enabled = !siped.isLoggingIn && user.isNotBlank() && pass.isNotEmpty(),
                            shape = RoundedCornerShape(6.dp),
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                        ) {
                            if (siped.isLoggingIn) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    strokeWidth = 2.dp,
                                    color = MaterialTheme.colorScheme.onPrimary,
                                )
                            } else {
                                Text("Conectar SIPED")
                            }
                        }
                    }
                }
            }
        }
        return
    }

    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    var query by rememberSaveable(siped.query) { mutableStateOf(siped.query) }

    Column(modifier = Modifier.fillMaxSize()) {
        // Barra de estado de sesión
        Surface(
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, ext.borderDefault),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            shape = RoundedCornerShape(8.dp),
        ) {
            Row(
                modifier = Modifier.padding(12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        StatusPill(label = "SIPED activo", palette = ext.done)
                        MonoBadge(text = estado.username)
                    }
                    Text(
                        text = if (estado.ultimoPolling != null) {
                            "Último polling: ${formatearFechaCorta(estado.ultimoPolling)}"
                        } else {
                            "${estado.totalExpedientes} expedientes sincronizados"
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = ext.textMuted,
                    )
                }
                OutlinedButton(onClick = onLogout, shape = RoundedCornerShape(6.dp)) {
                    Text("Salir")
                }
            }
        }

        PrimaryTabRow(selectedTabIndex = selectedTab) {
            Tab(
                selected = selectedTab == 0,
                onClick = { selectedTab = 0 },
                text = { Text("Novedades (${siped.novedades.size})", maxLines = 1, overflow = TextOverflow.Ellipsis) },
            )
            Tab(
                selected = selectedTab == 1,
                onClick = { selectedTab = 1 },
                text = { Text("Expedientes (${siped.expedientes.size})", maxLines = 1, overflow = TextOverflow.Ellipsis) },
            )
            Tab(
                selected = selectedTab == 2,
                onClick = { selectedTab = 2 },
                text = { Text("Sincronizar", maxLines = 1) },
            )
        }

        if (siped.isLoading && siped.expedientes.isEmpty() && siped.novedades.isEmpty()) {
            LoadingState("Cargando SIPED...")
            return
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (siped.error != null) {
                item { ErrorBanner(message = siped.error, onRetry = onRefresh) }
            }

            when (selectedTab) {
                0 -> {
                    if (siped.novedades.isNotEmpty()) {
                        item {
                            OutlinedButton(
                                onClick = onMarcarNovedadesVistas,
                                shape = RoundedCornerShape(6.dp),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text("Marcar todas como vistas")
                            }
                        }
                    }
                    if (siped.novedades.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_check,
                                title = "Sin novedades pendientes",
                                description = "No hay cambios nuevos detectados en SIPED.",
                            )
                        }
                    } else {
                        items(siped.novedades, key = { it.id }) { nov ->
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, ext.borderDefault),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onOpenExpediente(nov.expedienteId) },
                            ) {
                                Column(
                                    modifier = Modifier.padding(12.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        MonoBadge(text = nov.numeroExpediente)
                                        StatusPill(label = nov.tipoDisplay, palette = ext.waiting)
                                    }
                                    Text(nov.caratula, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                    if (nov.detalle.isNotBlank()) {
                                        Text(nov.detalle, style = MaterialTheme.typography.bodySmall, color = ext.textMuted)
                                    }
                                }
                            }
                        }
                    }
                }

                1 -> {
                    item {
                        OutlinedTextField(
                            value = query,
                            onValueChange = {
                                query = it
                                onSearch(it)
                            },
                            placeholder = { Text("Buscar por número, carátula o juzgado...") },
                            leadingIcon = {
                                Icon(
                                    painter = painterResource(R.drawable.ic_search),
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp),
                                )
                            },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    if (siped.expedientes.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_folder,
                                title = "Sin expedientes",
                                description = "Sincronizá la lista maestra desde la pestaña Sincronizar.",
                            )
                        }
                    } else {
                        items(siped.expedientes, key = { it.id }) { exp ->
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, ext.borderDefault),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onOpenExpediente(exp.id) },
                            ) {
                                Column(
                                    modifier = Modifier.padding(12.dp),
                                    verticalArrangement = Arrangement.spacedBy(5.dp),
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        MonoBadge(text = exp.numeroExpediente)
                                        Text(
                                            text = formatearFechaCorta(exp.fechaUltMov),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = ext.textMuted,
                                        )
                                    }
                                    Text(exp.caratula, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                    val meta = listOf(exp.estado, exp.dependencia, "${exp.totalMovimientos} mov.")
                                        .filter { it.isNotBlank() }
                                        .joinToString(" · ")
                                    Text(meta, style = MaterialTheme.typography.bodySmall, color = ext.textMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                }
                            }
                        }
                    }
                }

                2 -> {
                    item {
                        SyncActionCard(
                            title = "1. Expedientes (maestro)",
                            description = "Actualiza la lista maestra de expedientes privados de tu cuenta SIPED.",
                            buttonLabel = "Sincronizar expedientes",
                            onClick = { onSincronizar("fase_1", "Sincronización de expedientes SIPED") },
                        )
                    }
                    item {
                        SyncActionCard(
                            title = "2. Movimientos",
                            description = "Descarga los movimientos nuevos y escritos de tus expedientes.",
                            buttonLabel = "Sincronizar movimientos",
                            onClick = { onSincronizar("fase_2", "Sincronización de movimientos SIPED") },
                        )
                    }
                    item {
                        SyncActionCard(
                            title = "3. Documentos PDF",
                            description = "Descarga los archivos adjuntos pendientes de los movimientos.",
                            buttonLabel = "Sincronizar documentos",
                            onClick = { onSincronizar("fase_3", "Descarga de documentos SIPED") },
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun SipedExpedienteDetailScreen(
    state: AppUiState,
    onRetry: () -> Unit,
) {
    val ext = LocalForosColors.current
    val siped = state.siped
    val exp = siped.selectedExpediente

    if (siped.isLoadingMovimientos) {
        LoadingState("Cargando movimientos...")
        return
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (siped.error != null) {
            item { ErrorBanner(message = siped.error, onRetry = onRetry) }
        }
        if (exp != null) {
            item {
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, ext.borderDefault),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        MonoBadge(text = exp.numeroExpediente)
                        Spacer(Modifier.height(2.dp))
                        Text(exp.caratula, style = MaterialTheme.typography.titleLarge)
                        val meta = listOf(exp.estado, exp.dependencia, exp.secretaria)
                            .filter { it.isNotBlank() }
                            .joinToString(" · ")
                        if (meta.isNotBlank()) {
                            Text(meta, style = MaterialTheme.typography.bodySmall, color = ext.textMuted)
                        }
                    }
                }
            }
        }
        if (siped.movimientos.isEmpty()) {
            item {
                EmptyState(
                    iconRes = R.drawable.ic_folder,
                    title = "Sin movimientos",
                    description = "No hay movimientos sincronizados para este expediente.",
                )
            }
        } else {
            items(siped.movimientos, key = { it.id }) { mov ->
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, ext.borderDefault),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = mov.tipo.ifBlank { "Movimiento" },
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.primary,
                            )
                            Text(
                                text = formatearFechaCorta(mov.fechaPrincipal),
                                style = MaterialTheme.typography.labelSmall,
                                color = ext.textMuted,
                            )
                        }
                        if (mov.descripcion.isNotBlank()) {
                            Text(mov.descripcion, style = MaterialTheme.typography.bodySmall)
                        }
                        val sub = listOf(mov.estado, mov.generadoPor, mov.codigoEscrito)
                            .filter { it.isNotBlank() }
                            .joinToString(" · ")
                        if (sub.isNotBlank()) {
                            Text(sub, style = MaterialTheme.typography.bodySmall, color = ext.textMuted)
                        }
                    }
                }
            }
        }
    }
}

@Composable
internal fun SyncActionCard(
    title: String,
    description: String,
    buttonLabel: String,
    onClick: () -> Unit,
) {
    val ext = LocalForosColors.current
    Surface(
        shape = RoundedCornerShape(8.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, ext.borderDefault),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(description, style = MaterialTheme.typography.bodySmall, color = ext.textMuted)
            Button(
                onClick = onClick,
                shape = RoundedCornerShape(6.dp),
            ) {
                Text(buttonLabel)
            }
        }
    }
}
