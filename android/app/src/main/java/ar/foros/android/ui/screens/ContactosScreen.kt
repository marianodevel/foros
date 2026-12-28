package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import ar.foros.android.R
import ar.foros.android.data.model.CatalogosForos
import ar.foros.android.ui.components.EmptyState
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.LoadingState
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

@Composable
fun ContactosScreen(
    state: AppUiState,
    onFilter: (query: String, tipo: String) -> Unit,
    onCreateContacto: (tipo: String, nombre: String, notas: String, onDone: () -> Unit) -> Unit,
) {
    val ext = LocalForosColors.current
    val session = state.session ?: return
    var query by rememberSaveable(state.contactosQuery) { mutableStateOf(state.contactosQuery) }
    var showCreate by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = {
            if (session.puedeCrearContactos) {
                FloatingActionButton(
                    onClick = { showCreate = true },
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary,
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_add),
                        contentDescription = "Nuevo contacto",
                    )
                }
            }
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .padding(horizontal = 16.dp),
        ) {
            Spacer(Modifier.height(12.dp))
            OutlinedTextField(
                value = query,
                onValueChange = {
                    query = it
                    onFilter(it, state.contactosFilterTipo)
                },
                placeholder = { Text("Buscar por nombre...") },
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
            Spacer(Modifier.height(8.dp))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                FilterChip(
                    selected = state.contactosFilterTipo.isBlank(),
                    onClick = { onFilter(query, "") },
                    label = { Text("Todos") },
                )
                CatalogosForos.tiposContacto.forEach { (code, label) ->
                    FilterChip(
                        selected = state.contactosFilterTipo == code,
                        onClick = { onFilter(query, code) },
                        label = { Text(label) },
                    )
                }
            }
            Spacer(Modifier.height(10.dp))

            if (state.isLoadingContactos && state.contactos.isEmpty()) {
                LoadingState("Cargando contactos...")
            } else {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    contentPadding = PaddingValues(bottom = 88.dp),
                ) {
                    if (state.generalError != null) {
                        item {
                            ErrorBanner(
                                message = state.generalError,
                                onRetry = { onFilter(query, state.contactosFilterTipo) },
                            )
                        }
                    }

                    if (state.contactos.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_contacts,
                                title = "Sin contactos",
                                description = "No se encontraron contactos con el filtro actual.",
                            )
                        }
                    }

                    items(state.contactos, key = { it.id }) { contacto ->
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
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = contacto.nombre,
                                        style = MaterialTheme.typography.titleMedium,
                                        modifier = Modifier.weight(1f),
                                    )
                                    StatusPill(
                                        label = contacto.tipoDisplay,
                                        palette = if (contacto.activo) ext.waiting else ext.archived,
                                    )
                                }
                                if (contacto.notas.isNotBlank()) {
                                    Text(
                                        text = contacto.notas,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = ext.textMuted,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreate) {
        NuevoContactoDialog(
            onDismiss = { showCreate = false },
            onSubmit = { tipo, nombre, notas ->
                onCreateContacto(tipo, nombre, notas) { showCreate = false }
            },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun NuevoContactoDialog(
    onDismiss: () -> Unit,
    onSubmit: (tipo: String, nombre: String, notas: String) -> Unit,
) {
    var tipo by rememberSaveable { mutableStateOf("cliente") }
    var nombre by rememberSaveable { mutableStateOf("") }
    var notas by rememberSaveable { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Nuevo contacto") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CatalogosForos.tiposContacto.forEach { (code, label) ->
                        FilterChip(
                            selected = tipo == code,
                            onClick = { tipo = code },
                            label = { Text(label) },
                        )
                    }
                }
                OutlinedTextField(
                    value = nombre,
                    onValueChange = { nombre = it },
                    label = { Text("Nombre o razón social") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = notas,
                    onValueChange = { notas = it },
                    label = { Text("Notas (opcional)") },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        },
        confirmButton = {
            Button(
                onClick = { onSubmit(tipo, nombre, notas) },
                enabled = nombre.isNotBlank(),
            ) {
                Text("Guardar")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar") }
        },
    )
}
