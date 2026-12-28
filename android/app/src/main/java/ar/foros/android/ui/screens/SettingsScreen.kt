package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import ar.foros.android.BuildConfig
import ar.foros.android.R
import ar.foros.android.data.model.CatalogosForos
import ar.foros.android.data.model.ThemeMode
import ar.foros.android.data.network.ServerUrlConfig
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SettingsScreen(
    state: AppUiState,
    onSetTheme: (ThemeMode) -> Unit,
    onTestConnection: (String) -> Unit,
    onSaveServerUrl: (String) -> Boolean,
    onLogout: () -> Unit,
) {
    val ext = LocalForosColors.current
    val session = state.session
    var serverInput by rememberSaveable(state.serverUrl) { mutableStateOf(state.serverUrl) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        if (session != null) {
            item {
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, ext.borderDefault),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Text(
                            text = session.usuario.displayName,
                            style = MaterialTheme.typography.titleLarge,
                        )
                        Text(
                            text = session.usuario.username,
                            style = MaterialTheme.typography.labelSmall,
                            color = ext.textMuted,
                        )
                        Text(
                            text = session.estudio.nombre,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                }
            }

            item {
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, ext.borderDefault),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Text(
                            text = "Módulos activos del estudio",
                            style = MaterialTheme.typography.titleMedium,
                        )
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            session.funcionesActivas.sorted().forEach { code ->
                                val label = CatalogosForos.etiquetasFunciones[code] ?: code
                                StatusPill(label = label, palette = ext.done)
                            }
                        }
                    }
                }
            }
        }

        // Apariencia
        item {
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, ext.borderDefault),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(text = "Tema visual", style = MaterialTheme.typography.titleMedium)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ThemeMode.entries.forEach { mode ->
                            FilterChip(
                                selected = state.themeMode == mode,
                                onClick = { onSetTheme(mode) },
                                label = { Text(mode.label) },
                            )
                        }
                    }
                }
            }
        }

        // Servidor API
        item {
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, ext.borderDefault),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(text = "Servidor API", style = MaterialTheme.typography.titleMedium)
                    OutlinedTextField(
                        value = serverInput,
                        onValueChange = { serverInput = it },
                        label = { Text("URL base") },
                        singleLine = true,
                        textStyle = MaterialTheme.typography.bodyMedium.copy(
                            fontFamily = FontFamily.Monospace,
                        ),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    if (BuildConfig.ALLOW_LOCAL_HTTP) {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            AssistChip(
                                onClick = { serverInput = ServerUrlConfig.EMULATOR_URL },
                                label = { Text("Emulador") },
                            )
                            AssistChip(
                                onClick = { serverInput = ServerUrlConfig.LAN_TEMPLATE },
                                label = { Text("Red local") },
                            )
                            AssistChip(
                                onClick = { serverInput = ServerUrlConfig.PROD_TEMPLATE },
                                label = { Text("HTTPS") },
                            )
                        }
                    }
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        OutlinedButton(
                            onClick = { onTestConnection(serverInput) },
                            enabled = !state.healthCheck.isChecking,
                            shape = RoundedCornerShape(6.dp),
                        ) {
                            Text(if (state.healthCheck.isChecking) "Probando..." else "Probar")
                        }
                        Button(
                            onClick = { onSaveServerUrl(serverInput) },
                            shape = RoundedCornerShape(6.dp),
                        ) {
                            Text("Guardar")
                        }
                    }
                    val health = state.healthCheck.status
                    if (health != null && state.healthCheck.error == null) {
                        StatusPill(
                            label = "Conectado · ${health.latencyMs} ms",
                            palette = ext.done,
                        )
                    }
                    state.healthCheck.error?.let { ErrorBanner(message = it) }
                    Text(
                        text = if (ServerUrlConfig.isLocalNetworkUrl(state.serverUrl)) {
                            "Conexión actual: red local (HTTP permitido solo en debug)."
                        } else {
                            "Conexión actual: servidor remoto."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = ext.textMuted,
                    )
                }
            }
        }

        // Cerrar sesión
        item {
            OutlinedButton(
                onClick = onLogout,
                shape = RoundedCornerShape(6.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Icon(
                    painter = painterResource(R.drawable.ic_logout),
                    contentDescription = null,
                    modifier = Modifier.padding(end = 8.dp),
                )
                Text("Cerrar sesión")
            }
        }
    }
}
