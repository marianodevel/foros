package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import ar.foros.android.BuildConfig
import ar.foros.android.R
import ar.foros.android.data.network.ServerUrlConfig
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LoginScreen(
    state: AppUiState,
    onLogin: (serverUrl: String, username: String, password: String) -> Unit,
    onTestConnection: (serverUrl: String) -> Unit,
) {
    val ext = LocalForosColors.current
    var serverUrl by rememberSaveable(state.serverUrl) { mutableStateOf(state.serverUrl) }
    var username by rememberSaveable(state.savedUsername) { mutableStateOf(state.savedUsername) }
    var password by rememberSaveable { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .safeDrawingPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        // Encabezado de marca
        Surface(
            shape = RoundedCornerShape(10.dp),
            color = ext.navbarBackground,
            border = BorderStroke(1.dp, ext.navbarBorder),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 18.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Image(
                    painter = painterResource(R.drawable.ic_logo_foros),
                    contentDescription = "forOS",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.height(32.dp),
                )
                Text(
                    text = "Gestión de estudios jurídicos",
                    style = MaterialTheme.typography.bodySmall,
                    color = ext.navbarContent.copy(alpha = 0.8f),
                )
            }
        }

        // Formulario de acceso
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
                Text(
                    text = "Iniciar sesión",
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                )

                if (state.loginError != null) {
                    ErrorBanner(message = state.loginError)
                }

                OutlinedTextField(
                    value = username,
                    onValueChange = { username = it },
                    label = { Text("Usuario") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(
                        imeAction = ImeAction.Next,
                        keyboardType = KeyboardType.Text,
                    ),
                )

                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text("Contraseña") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(
                        imeAction = ImeAction.Done,
                        keyboardType = KeyboardType.Password,
                    ),
                )

                Button(
                    onClick = { onLogin(serverUrl, username, password) },
                    enabled = !state.isLoggingIn,
                    shape = RoundedCornerShape(6.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp),
                ) {
                    if (state.isLoggingIn) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.onPrimary,
                        )
                    } else {
                        Text("Ingresar", fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }

        // Configuración del servidor (red local o producción desplegada)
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
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_server),
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                        tint = MaterialTheme.colorScheme.primary,
                    )
                    Text(
                        text = "Servidor API",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }

                Text(
                    text = if (BuildConfig.ALLOW_LOCAL_HTTP) {
                        "Para pruebas usá la IP local de tu PC (HTTP) o el emulador. Al desplegar, ingresá la URL HTTPS."
                    } else {
                        "Ingresá la dirección HTTPS del servidor forOS desplegado."
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = ext.textMuted,
                )

                OutlinedTextField(
                    value = serverUrl,
                    onValueChange = { serverUrl = it },
                    label = { Text("URL del servidor") },
                    placeholder = { Text(ServerUrlConfig.EMULATOR_URL) },
                    singleLine = true,
                    textStyle = MaterialTheme.typography.bodyMedium.copy(
                        fontFamily = FontFamily.Monospace,
                    ),
                    modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Uri,
                        imeAction = ImeAction.Done,
                    ),
                )

                if (BuildConfig.ALLOW_LOCAL_HTTP) {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        AssistChip(
                            onClick = { serverUrl = ServerUrlConfig.EMULATOR_URL },
                            label = { Text("Emulador") },
                        )
                        AssistChip(
                            onClick = { serverUrl = ServerUrlConfig.LAN_TEMPLATE },
                            label = { Text("Red local") },
                        )
                        AssistChip(
                            onClick = { serverUrl = ServerUrlConfig.PROD_TEMPLATE },
                            label = { Text("HTTPS") },
                        )
                    }
                }

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    OutlinedButton(
                        onClick = { onTestConnection(serverUrl) },
                        enabled = !state.healthCheck.isChecking,
                        shape = RoundedCornerShape(6.dp),
                    ) {
                        Text(if (state.healthCheck.isChecking) "Probando..." else "Probar conexión")
                    }
                    val health = state.healthCheck.status
                    if (health != null && state.healthCheck.error == null) {
                        StatusPill(
                            label = "OK · ${health.latencyMs} ms",
                            palette = ext.done,
                        )
                    }
                }

                state.healthCheck.error?.let { err ->
                    ErrorBanner(message = err)
                }

                Spacer(Modifier.height(2.dp))
                Box(modifier = Modifier.fillMaxWidth()) {
                    val esLocal = ServerUrlConfig.isLocalNetworkUrl(serverUrl)
                    Text(
                        text = if (esLocal) "Modo detectado: red local" else "Modo detectado: servidor remoto",
                        style = MaterialTheme.typography.bodySmall,
                        color = ext.textMuted,
                    )
                }
            }
        }
    }
}
