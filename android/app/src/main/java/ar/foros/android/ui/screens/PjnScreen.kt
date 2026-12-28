package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.material3.FilterChip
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
fun PjnScreen(
    state: AppUiState,
    onLogin: (cuit: String, password: String) -> Unit,
    onLogout: () -> Unit,
    onSearch: (query: String, soloFavoritos: Boolean) -> Unit,
    onOpenExpediente: (Int) -> Unit,
    onMarcarNovedadesVistas: () -> Unit,
    onSincronizar: (tipo: String, label: String, expedienteId: Int?) -> Unit,
    onRefresh: () -> Unit,
) {
    val ext = LocalForosColors.current
    val pjn = state.pjn
    val estado = pjn.estado

    if (!estado.conectado || !estado.sesionActiva) {
        var cuit by rememberSaveable(estado.cuit) { mutableStateOf(estado.cuit) }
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
                            Text("Acceso PJN (SCW)", style = MaterialTheme.typography.titleLarge)
                            if (estado.conectado && !estado.sesionActiva) {
                                StatusPill(label = "Sesión vencida", palette = ext.pending)
                            }
                        }
                        Text(
                            text = "Ingresá tu CUIT y contraseña del portal del Poder Judicial de la Nación.",
                            style = MaterialTheme.typography.bodySmall,
                            color = ext.textMuted,
                        )
                        if (pjn.error != null) ErrorBanner(message = pjn.error)
                        if (estado.ultimoError.isNotBlank()) ErrorBanner(message = estado.ultimoError)
                        OutlinedTextField(
                            value = cuit,
                            onValueChange = { cuit = it },
                            label = { Text("CUIT") },
                            placeholder = { Text("20123456789") },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        OutlinedTextField(
                            value = pass,
                            onValueChange = { pass = it },
                            label = { Text("Contraseña PJN") },
                            singleLine = true,
                            visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Button(
                            onClick = { onLogin(cuit, pass) },
                            enabled = !pjn.isLoggingIn && cuit.isNotBlank() && pass.isNotEmpty(),
                            shape = RoundedCornerShape(6.dp),
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                        ) {
                            if (pjn.isLoggingIn) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    strokeWidth = 2.dp,
                                    color = MaterialTheme.colorScheme.onPrimary,
                                )
                            } else {
                                Text("Conectar PJN")
                            }
                        }
                    }
                }
            }
        }
        return
    }

    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    var query by rememberSaveable(pjn.query) { mutableStateOf(pjn.query) }

    Column(modifier = Modifier.fillMaxSize()) {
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
                        StatusPill(label = "PJN activo", palette = ext.done)
                        MonoBadge(text = estado.cuit)
                    }
                    Text(
                        text = estado.nombreUsuario.ifBlank {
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
                text = { Text("Novedades (${pjn.novedades.size})", maxLines = 1, overflow = TextOverflow.Ellipsis) },
            )
            Tab(
                selected = selectedTab == 1,
                onClick = { selectedTab = 1 },
                text = { Text("Expedientes (${pjn.expedientes.size})", maxLines = 1, overflow = TextOverflow.Ellipsis) },
            )
            Tab(
                selected = selectedTab == 2,
                onClick = { selectedTab = 2 },
                text = { Text("Sincronizar", maxLines = 1) },
            )
        }

        if (pjn.isLoading && pjn.expedientes.isEmpty() && pjn.novedades.isEmpty()) {
            LoadingState("Cargando PJN...")
            return
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (pjn.error != null) {
                item { ErrorBanner(message = pjn.error, onRetry = onRefresh) }
            }

            when (selectedTab) {
                0 -> {
                    if (pjn.novedades.isNotEmpty()) {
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
                    if (pjn.novedades.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_check,
                                title = "Sin novedades pendientes",
                                description = "No hay actuaciones nuevas detectadas en PJN.",
                            )
                        }
                    } else {
                        items(pjn.novedades, key = { it.id }) { nov ->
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
                                        MonoBadge(text = nov.clave)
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
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(
                                value = query,
                                onValueChange = {
                                    query = it
                                    onSearch(it, pjn.soloFavoritos)
                                },
                                placeholder = { Text("Buscar por clave o carátula...") },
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
                            FilterChip(
                                selected = pjn.soloFavoritos,
                                onClick = { onSearch(query, !pjn.soloFavoritos) },
                                label = { Text("Solo favoritos") },
                            )
                        }
                    }
                    if (pjn.expedientes.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_folder,
                                title = "Sin expedientes PJN",
                                description = "Sincronizá tus expedientes desde la pestaña Sincronizar.",
                            )
                        }
                    } else {
                        items(pjn.expedientes, key = { it.id }) { exp ->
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
                                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                            MonoBadge(text = exp.clave)
                                            if (exp.esFavorito) {
                                                StatusPill(label = "Favorito", palette = ext.waiting)
                                            }
                                        }
                                        Text(
                                            text = formatearFechaCorta(exp.fechaUltActuacion),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = ext.textMuted,
                                        )
                                    }
                                    Text(exp.caratula, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                    val meta = listOf(exp.situacion, exp.oficinaDescripcion, "${exp.totalActuaciones} act.")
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
                            title = "1. Expedientes",
                            description = "Sincroniza tus expedientes relacionados y favoritos del SCW.",
                            buttonLabel = "Sincronizar expedientes",
                            onClick = { onSincronizar("expedientes", "Sincronización de expedientes PJN", null) },
                        )
                    }
                    item {
                        SyncActionCard(
                            title = "2. Actuaciones",
                            description = "Actualiza las actuaciones de todos tus expedientes PJN.",
                            buttonLabel = "Sincronizar actuaciones",
                            onClick = { onSincronizar("actuaciones", "Sincronización de actuaciones PJN", null) },
                        )
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PjnExpedienteDetailScreen(
    expedienteId: Int,
    state: AppUiState,
    onRetry: () -> Unit,
    onSincronizar: (tipo: String, label: String, expedienteId: Int) -> Unit,
) {
    val ext = LocalForosColors.current
    val pjn = state.pjn
    val exp = pjn.selectedExpediente

    if (pjn.isLoadingActuaciones) {
        LoadingState("Cargando actuaciones...")
        return
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (pjn.error != null) {
            item { ErrorBanner(message = pjn.error, onRetry = onRetry) }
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
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        MonoBadge(text = exp.clave)
                        Text(exp.caratula, style = MaterialTheme.typography.titleLarge)
                        val meta = listOf(exp.situacion, exp.oficinaDescripcion, exp.camaraDescripcion)
                            .filter { it.isNotBlank() }
                            .joinToString(" · ")
                        if (meta.isNotBlank()) {
                            Text(meta, style = MaterialTheme.typography.bodySmall, color = ext.textMuted)
                        }
                        Spacer(Modifier.height(2.dp))
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = { onSincronizar("expediente", "Actuaciones de ${exp.clave}", expedienteId) },
                                shape = RoundedCornerShape(6.dp),
                            ) {
                                Text("Sincronizar actuaciones")
                            }
                            OutlinedButton(
                                onClick = { onSincronizar("pdfs", "PDFs de ${exp.clave}", expedienteId) },
                                shape = RoundedCornerShape(6.dp),
                            ) {
                                Text("Descargar PDFs")
                            }
                        }
                    }
                }
            }
        }
        if (pjn.actuaciones.isEmpty()) {
            item {
                EmptyState(
                    iconRes = R.drawable.ic_folder,
                    title = "Sin actuaciones",
                    description = "No hay actuaciones sincronizadas para este expediente.",
                )
            }
        } else {
            items(pjn.actuaciones, key = { it.id }) { act ->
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
                                text = act.tipo.ifBlank { "Actuación" },
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.primary,
                            )
                            Text(
                                text = formatearFechaCorta(act.fechaActuacion),
                                style = MaterialTheme.typography.labelSmall,
                                color = ext.textMuted,
                            )
                        }
                        if (act.detalle.isNotBlank()) {
                            Text(act.detalle, style = MaterialTheme.typography.bodySmall)
                        }
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            val sub = listOf(act.oficina, act.fojasTexto)
                                .filter { it.isNotBlank() }
                                .joinToString(" · ")
                            if (sub.isNotBlank()) {
                                Text(sub, style = MaterialTheme.typography.bodySmall, color = ext.textMuted)
                            }
                            if (act.tieneDocumento) {
                                StatusPill(
                                    label = if (act.pdfCacheado) "PDF listo" else "Con PDF",
                                    palette = if (act.pdfCacheado) ext.done else ext.waiting,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
