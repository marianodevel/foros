package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ar.foros.android.R
import ar.foros.android.data.model.CatalogosForos
import ar.foros.android.data.model.Causa
import ar.foros.android.ui.components.EmptyState
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.LoadingState
import ar.foros.android.ui.components.MonoBadge
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.components.formatearFechaCorta
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState
import java.time.LocalDate

@Composable
fun AgendaScreen(
    state: AppUiState,
    onRefresh: () -> Unit,
    onOpenCausa: (Int) -> Unit,
    onUpdateEventoEstado: (Int, String) -> Unit,
    onUpdateCitaEstado: (Int, String) -> Unit,
    onCreateEvento: (causaId: Int, tipo: String, titulo: String, inicioIso: String, notas: String, onDone: () -> Unit) -> Unit,
    onCreateCita: (titulo: String, inicioIso: String, lugar: String, notas: String, onDone: () -> Unit) -> Unit,
) {
    val ext = LocalForosColors.current
    val session = state.session ?: return
    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    var showCreate by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = {
            if (session.puedeCrearAgenda && (selectedTab == 1 || state.causas.isNotEmpty())) {
                FloatingActionButton(
                    onClick = { showCreate = true },
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary,
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_add),
                        contentDescription = if (selectedTab == 0) "Nuevo evento" else "Nueva cita",
                    )
                }
            }
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
        ) {
            PrimaryTabRow(selectedTabIndex = selectedTab) {
                Tab(
                    selected = selectedTab == 0,
                    onClick = { selectedTab = 0 },
                    text = { Text("Eventos (${state.eventos.size})") },
                )
                Tab(
                    selected = selectedTab == 1,
                    onClick = { selectedTab = 1 },
                    text = { Text("Citas (${state.citas.size})") },
                )
            }

            if (state.isLoadingAgenda && state.eventos.isEmpty() && state.citas.isEmpty()) {
                LoadingState("Cargando agenda...")
            } else {
                LazyColumn(
                    contentPadding = PaddingValues(16.dp, 12.dp, 16.dp, 88.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    if (state.generalError != null) {
                        item { ErrorBanner(message = state.generalError, onRetry = onRefresh) }
                    }

                    if (selectedTab == 0) {
                        if (state.eventos.isEmpty()) {
                            item {
                                EmptyState(
                                    iconRes = R.drawable.ic_calendar,
                                    title = "Sin eventos",
                                    description = "No hay audiencias, vencimientos ni tareas registradas.",
                                )
                            }
                        } else {
                            items(state.eventos, key = { "ev-${it.id}" }) { ev ->
                                val palette = when (ev.estado) {
                                    "cumplido" -> ext.done
                                    "cancelado" -> ext.archived
                                    else -> ext.waiting
                                }
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, ext.borderDefault),
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable { onOpenCausa(ev.causaId) },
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
                                            StatusPill(label = ev.estadoDisplay, palette = palette)
                                            MonoBadge(text = formatearFechaCorta(ev.inicio))
                                        }
                                        Text(
                                            text = ev.titulo,
                                            style = MaterialTheme.typography.titleMedium,
                                        )
                                        Text(
                                            text = "${ev.tipoDisplay} · ${ev.causaNumero} · ${ev.causaCaratula}",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = ext.textMuted,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                        )
                                        if (session.tienePermiso("agenda.editar")) {
                                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                                CatalogosForos.estadosActividad
                                                    .filter { it.first != ev.estado }
                                                    .forEach { (code, label) ->
                                                        AssistChip(
                                                            onClick = { onUpdateEventoEstado(ev.id, code) },
                                                            label = { Text(label) },
                                                        )
                                                    }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    } else {
                        if (state.citas.isEmpty()) {
                            item {
                                EmptyState(
                                    iconRes = R.drawable.ic_calendar,
                                    title = "Sin citas",
                                    description = "No hay citas programadas en tu estudio.",
                                )
                            }
                        } else {
                            items(state.citas, key = { "cita-${it.id}" }) { cita ->
                                val palette = when (cita.estado) {
                                    "cumplido" -> ext.done
                                    "cancelado" -> ext.archived
                                    else -> ext.waiting
                                }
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
                                            StatusPill(label = cita.estadoDisplay, palette = palette)
                                            MonoBadge(text = formatearFechaCorta(cita.inicio))
                                        }
                                        Text(
                                            text = cita.titulo,
                                            style = MaterialTheme.typography.titleMedium,
                                            fontWeight = FontWeight.SemiBold,
                                        )
                                        val meta = listOf(cita.contactoNombre, cita.lugar)
                                            .filter { it.isNotBlank() }
                                            .joinToString(" · ")
                                        if (meta.isNotBlank()) {
                                            Text(
                                                text = meta,
                                                style = MaterialTheme.typography.bodySmall,
                                                color = ext.textMuted,
                                            )
                                        }
                                        if (session.tienePermiso("agenda.editar")) {
                                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                                CatalogosForos.estadosActividad
                                                    .filter { it.first != cita.estado }
                                                    .forEach { (code, label) ->
                                                        AssistChip(
                                                            onClick = { onUpdateCitaEstado(cita.id, code) },
                                                            label = { Text(label) },
                                                        )
                                                    }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreate) {
        if (selectedTab == 0 && state.causas.isNotEmpty()) {
            NuevoEventoDialog(
                causas = state.causas,
                onDismiss = { showCreate = false },
                onSubmit = { causaId, tipo, titulo, inicioIso, notas ->
                    onCreateEvento(causaId, tipo, titulo, inicioIso, notas) { showCreate = false }
                },
            )
        } else {
            NuevaCitaDialog(
                onDismiss = { showCreate = false },
                onSubmit = { titulo, inicioIso, lugar, notas ->
                    onCreateCita(titulo, inicioIso, lugar, notas) { showCreate = false }
                },
            )
        }
    }
}

@Composable
private fun NuevoEventoDialog(
    causas: List<Causa>,
    onDismiss: () -> Unit,
    onSubmit: (causaId: Int, tipo: String, titulo: String, inicioIso: String, notas: String) -> Unit,
) {
    var causaId by rememberSaveable { mutableIntStateOf(causas.first().id) }
    var tipo by rememberSaveable { mutableStateOf("vencimiento") }
    var titulo by rememberSaveable { mutableStateOf("") }
    var fecha by rememberSaveable { mutableStateOf(LocalDate.now().toString()) }
    var hora by rememberSaveable { mutableStateOf("09:00") }
    var notas by rememberSaveable { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Nuevo evento") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    causas.take(12).forEach { causa ->
                        FilterChip(
                            selected = causaId == causa.id,
                            onClick = { causaId = causa.id },
                            label = { Text(causa.numero.ifBlank { "#${causa.id}" }) },
                        )
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CatalogosForos.tiposEvento.forEach { (code, label) ->
                        FilterChip(
                            selected = tipo == code,
                            onClick = { tipo = code },
                            label = { Text(label) },
                        )
                    }
                }
                OutlinedTextField(
                    value = titulo,
                    onValueChange = { titulo = it },
                    label = { Text("Título") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = fecha,
                        onValueChange = { fecha = it },
                        label = { Text("Fecha (YYYY-MM-DD)") },
                        singleLine = true,
                        modifier = Modifier.weight(1.2f),
                    )
                    OutlinedTextField(
                        value = hora,
                        onValueChange = { hora = it },
                        label = { Text("Hora") },
                        singleLine = true,
                        modifier = Modifier.weight(0.8f),
                    )
                }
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
                onClick = {
                    val horaSeg = if (hora.length == 5) "$hora:00" else "09:00:00"
                    onSubmit(causaId, tipo, titulo, "${fecha.trim()}T$horaSeg-03:00", notas)
                },
                enabled = titulo.isNotBlank() && fecha.isNotBlank(),
            ) {
                Text("Guardar")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar") }
        },
    )
}

@Composable
private fun NuevaCitaDialog(
    onDismiss: () -> Unit,
    onSubmit: (titulo: String, inicioIso: String, lugar: String, notas: String) -> Unit,
) {
    var titulo by rememberSaveable { mutableStateOf("") }
    var fecha by rememberSaveable { mutableStateOf(LocalDate.now().toString()) }
    var hora by rememberSaveable { mutableStateOf("10:00") }
    var lugar by rememberSaveable { mutableStateOf("") }
    var notas by rememberSaveable { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Nueva cita") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = titulo,
                    onValueChange = { titulo = it },
                    label = { Text("Motivo o título") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = fecha,
                        onValueChange = { fecha = it },
                        label = { Text("Fecha (YYYY-MM-DD)") },
                        singleLine = true,
                        modifier = Modifier.weight(1.2f),
                    )
                    OutlinedTextField(
                        value = hora,
                        onValueChange = { hora = it },
                        label = { Text("Hora") },
                        singleLine = true,
                        modifier = Modifier.weight(0.8f),
                    )
                }
                OutlinedTextField(
                    value = lugar,
                    onValueChange = { lugar = it },
                    label = { Text("Lugar (opcional)") },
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
                onClick = {
                    val horaSeg = if (hora.length == 5) "$hora:00" else "10:00:00"
                    onSubmit(titulo, "${fecha.trim()}T$horaSeg-03:00", lugar, notas)
                },
                enabled = titulo.isNotBlank() && fecha.isNotBlank(),
            ) {
                Text("Guardar")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar") }
        },
    )
}
