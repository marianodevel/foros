package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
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
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ar.foros.android.R
import ar.foros.android.data.model.CatalogosForos
import ar.foros.android.data.model.CausaTablero
import ar.foros.android.data.model.CeldaTablero
import ar.foros.android.ui.components.EmptyState
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.LoadingState
import ar.foros.android.ui.components.MonoBadge
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.components.formatearFechaCorta
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

/**
 * Índice maestro de causas del tablero (espejo de la columna izquierda web).
 */
@Composable
fun TableroScreen(
    state: AppUiState,
    onSearch: (String) -> Unit,
    onSelectCausa: (Int) -> Unit,
    onRefresh: () -> Unit,
) {
    val ext = LocalForosColors.current
    var query by rememberSaveable(state.tableroQuery) { mutableStateOf(state.tableroQuery) }
    var filtro by rememberSaveable { mutableStateOf("activas") }

    val filtradas = state.tableroCausas.filter { causa ->
        when (filtro) {
            "activas" -> !causa.inactivaTablero
            "pendientes" -> !causa.inactivaTablero && causa.pendientesCount > 0
            "inactivas" -> causa.inactivaTablero
            else -> true
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 16.dp),
    ) {
        Spacer(Modifier.height(12.dp))
        OutlinedTextField(
            value = query,
            onValueChange = {
                query = it
                onSearch(it)
            },
            placeholder = { Text("Buscar causa por número o carátula...") },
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
            listOf(
                "activas" to "Activas",
                "pendientes" to "Con pendientes",
                "inactivas" to "Inactivas",
                "todas" to "Todas",
            ).forEach { (code, label) ->
                FilterChip(
                    selected = filtro == code,
                    onClick = { filtro = code },
                    label = { Text(label) },
                )
            }
        }
        Spacer(Modifier.height(10.dp))

        if (state.isLoadingTablero && state.tableroCausas.isEmpty()) {
            LoadingState("Cargando causas del tablero...")
        } else {
            LazyColumn(
                verticalArrangement = Arrangement.spacedBy(10.dp),
                contentPadding = PaddingValues(bottom = 24.dp),
            ) {
                if (state.generalError != null) {
                    item { ErrorBanner(message = state.generalError, onRetry = onRefresh) }
                }

                if (filtradas.isEmpty()) {
                    item {
                        EmptyState(
                            iconRes = R.drawable.ic_board,
                            title = "Sin causas en esta vista",
                            description = "Cambiá el filtro o la búsqueda para ver otras causas del tablero.",
                        )
                    }
                }

                items(filtradas, key = { it.id }) { causa ->
                    CausaTableroCard(
                        causa = causa,
                        onClick = { onSelectCausa(causa.id) },
                    )
                }
            }
        }
    }
}

@Composable
private fun CausaTableroCard(
    causa: CausaTablero,
    onClick: () -> Unit,
) {
    val ext = LocalForosColors.current
    val proximoPendiente = causa.celdas.firstOrNull { it.color == "rojo" }
    val bgColor = if (causa.inactivaTablero) ext.archived.background else MaterialTheme.colorScheme.surface
    val borderColor = if (causa.inactivaTablero) ext.archived.border else ext.borderDefault

    Surface(
        shape = RoundedCornerShape(8.dp),
        color = bgColor,
        border = BorderStroke(1.dp, borderColor),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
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
                MonoBadge(text = causa.numero.ifBlank { "#${causa.id}" })
                when {
                    causa.inactivaTablero -> StatusPill(label = "Inactiva", palette = ext.archived)
                    causa.pendientesCount > 0 -> StatusPill(
                        label = "${causa.pendientesCount} pendiente${if (causa.pendientesCount == 1) "" else "s"}",
                        palette = ext.pending,
                    )
                    else -> StatusPill(label = "Al día", palette = ext.done)
                }
            }
            Text(
                text = causa.caratula.ifBlank { "Sin carátula" },
                style = MaterialTheme.typography.titleMedium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (causa.juzgadoNombre.isNotBlank()) {
                Text(
                    text = causa.juzgadoNombre,
                    style = MaterialTheme.typography.bodySmall,
                    color = ext.textMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            if (proximoPendiente != null && !causa.inactivaTablero) {
                Text(
                    text = "Próximo: ${proximoPendiente.titulo}",
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = FontWeight.Medium,
                    color = ext.pending.content,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            } else {
                Text(
                    text = "${causa.totalCeldas} celda${if (causa.totalCeldas == 1) "" else "s"} en tablero",
                    style = MaterialTheme.typography.bodySmall,
                    color = ext.textMuted,
                )
            }
        }
    }
}

/**
 * Panel de detalle de una causa dentro del tablero (celdas, edición, importar agenda, inactiva).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TableroCausaDetailScreen(
    causaId: Int,
    state: AppUiState,
    onOpenCausaDetalle: (Int) -> Unit,
    onCreateCelda: (causaId: Int, titulo: String, descripcion: String, fecha: String?, color: String, onDone: () -> Unit) -> Unit,
    onUpdateCelda: (celdaId: Int, titulo: String, descripcion: String, fecha: String?, color: String, onDone: () -> Unit) -> Unit,
    onUpdateColor: (Int, String) -> Unit,
    onDeleteCelda: (Int) -> Unit,
    onToggleInactiva: (Int) -> Unit,
    onImportarEventos: (Int) -> Unit,
) {
    val ext = LocalForosColors.current
    val session = state.session ?: return
    val causa = state.tableroCausas.firstOrNull { it.id == causaId }
    var colorFilter by rememberSaveable { mutableStateOf("") }
    var showCreate by rememberSaveable { mutableStateOf(false) }
    var editingCeldaId by rememberSaveable { mutableStateOf<Int?>(null) }
    var deletingCeldaId by rememberSaveable { mutableStateOf<Int?>(null) }

    if (causa == null) {
        if (state.isLoadingTablero) {
            LoadingState("Cargando causa...")
        } else {
            EmptyState(
                iconRes = R.drawable.ic_board,
                title = "Causa no encontrada",
                description = "Actualizá el tablero para volver a cargar esta causa.",
            )
        }
        return
    }

    val celdasFiltradas = if (colorFilter.isBlank()) {
        causa.celdas
    } else {
        causa.celdas.filter { it.color == colorFilter }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = {
            if (session.puedeEditarTablero) {
                FloatingActionButton(
                    onClick = { showCreate = true },
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary,
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_add),
                        contentDescription = "Agregar pendiente",
                    )
                }
            }
        },
    ) { innerPadding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
            contentPadding = PaddingValues(16.dp, 14.dp, 16.dp, 88.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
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
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            MonoBadge(text = causa.numero.ifBlank { "#${causa.id}" })
                            if (causa.inactivaTablero) {
                                StatusPill(label = "Inactiva", palette = ext.archived)
                            } else if (causa.pendientesCount > 0) {
                                StatusPill(label = "${causa.pendientesCount} pend.", palette = ext.pending)
                            }
                        }
                        Text(
                            text = causa.caratula.ifBlank { "Sin carátula" },
                            style = MaterialTheme.typography.titleLarge,
                        )
                        if (causa.juzgadoNombre.isNotBlank()) {
                            Text(
                                text = causa.juzgadoNombre,
                                style = MaterialTheme.typography.bodySmall,
                                color = ext.textMuted,
                            )
                        }
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            OutlinedButton(
                                onClick = { onOpenCausaDetalle(causa.id) },
                                shape = RoundedCornerShape(6.dp),
                            ) {
                                Text("Ver causa")
                            }
                            if (session.puedeEditarTablero && session.puedeVerAgenda) {
                                OutlinedButton(
                                    onClick = { onImportarEventos(causa.id) },
                                    shape = RoundedCornerShape(6.dp),
                                ) {
                                    Text("Importar agenda")
                                }
                            }
                            if (session.puedeEditarTablero) {
                                OutlinedButton(
                                    onClick = { onToggleInactiva(causa.id) },
                                    shape = RoundedCornerShape(6.dp),
                                ) {
                                    Text(if (causa.inactivaTablero) "Reactivar" else "Marcar inactiva")
                                }
                            }
                        }
                    }
                }
            }

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    FilterChip(
                        selected = colorFilter.isBlank(),
                        onClick = { colorFilter = "" },
                        label = { Text("Todos (${causa.celdas.size})") },
                    )
                    CatalogosForos.coloresTablero.forEach { (code, label) ->
                        FilterChip(
                            selected = colorFilter == code,
                            onClick = { colorFilter = code },
                            label = { Text(label) },
                        )
                    }
                }
            }

            if (celdasFiltradas.isEmpty()) {
                item {
                    EmptyState(
                        iconRes = R.drawable.ic_board,
                        title = "Sin celdas en esta causa",
                        description = if (session.puedeEditarTablero) {
                            "Usá el botón + para agregar un pendiente."
                        } else {
                            "No hay celdas registradas para el filtro actual."
                        },
                    )
                }
            }

            items(celdasFiltradas, key = { it.id }) { celda ->
                CeldaTableroCard(
                    celda = celda,
                    canEdit = session.puedeEditarTablero,
                    onEdit = { editingCeldaId = celda.id },
                    onChangeColor = { newColor -> onUpdateColor(celda.id, newColor) },
                    onRequestDelete = { deletingCeldaId = celda.id },
                )
            }
        }
    }

    if (showCreate) {
        CeldaFormDialog(
            title = "Agregar pendiente",
            confirmLabel = "Agregar",
            initialTitulo = "",
            initialDescripcion = "",
            initialFecha = "",
            initialColor = "rojo",
            onDismiss = { showCreate = false },
            onSubmit = { t, d, f, c ->
                onCreateCelda(causa.id, t, d, f, c) { showCreate = false }
            },
        )
    }

    val editing = editingCeldaId?.let { id -> causa.celdas.firstOrNull { it.id == id } }
    if (editing != null) {
        CeldaFormDialog(
            title = "Editar pendiente",
            confirmLabel = "Guardar",
            initialTitulo = editing.titulo,
            initialDescripcion = editing.descripcion,
            initialFecha = editing.fecha.orEmpty(),
            initialColor = editing.color,
            onDismiss = { editingCeldaId = null },
            onSubmit = { t, d, f, c ->
                onUpdateCelda(editing.id, t, d, f, c) { editingCeldaId = null }
            },
        )
    }

    val deleteId = deletingCeldaId
    if (deleteId != null) {
        AlertDialog(
            onDismissRequest = { deletingCeldaId = null },
            title = { Text("Eliminar pendiente") },
            text = { Text("¿Confirmás que querés eliminar esta celda del tablero?") },
            confirmButton = {
                Button(
                    onClick = {
                        onDeleteCelda(deleteId)
                        deletingCeldaId = null
                    },
                ) { Text("Eliminar") }
            },
            dismissButton = {
                TextButton(onClick = { deletingCeldaId = null }) { Text("Cancelar") }
            },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CeldaTableroCard(
    celda: CeldaTablero,
    canEdit: Boolean,
    onEdit: () -> Unit,
    onChangeColor: (String) -> Unit,
    onRequestDelete: () -> Unit,
) {
    val palette = LocalForosColors.current.forColorCode(celda.color)
    Surface(
        shape = RoundedCornerShape(8.dp),
        color = palette.background,
        border = BorderStroke(1.dp, palette.border),
        modifier = Modifier
            .fillMaxWidth()
            .let { if (canEdit) it.clickable(onClick = onEdit) else it },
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
                StatusPill(label = celda.colorLabel, palette = palette)
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Text(
                        text = formatearFechaCorta(celda.fecha),
                        style = MaterialTheme.typography.labelSmall,
                        color = palette.content,
                    )
                    if (canEdit) {
                        IconButton(
                            onClick = onRequestDelete,
                            modifier = Modifier.size(30.dp),
                        ) {
                            Icon(
                                painter = painterResource(R.drawable.ic_delete),
                                contentDescription = "Eliminar celda",
                                modifier = Modifier.size(16.dp),
                                tint = palette.content,
                            )
                        }
                    }
                }
            }
            Text(
                text = celda.titulo,
                style = MaterialTheme.typography.titleMedium,
                color = palette.content,
            )
            if (celda.descripcion.isNotBlank() && celda.descripcion != celda.titulo) {
                Text(
                    text = celda.descripcion,
                    style = MaterialTheme.typography.bodySmall,
                    color = palette.content.copy(alpha = 0.88f),
                )
            }
            if (canEdit) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CatalogosForos.coloresTablero
                        .filter { it.first != celda.color }
                        .forEach { (code, label) ->
                            AssistChip(
                                onClick = { onChangeColor(code) },
                                label = { Text(label, style = MaterialTheme.typography.labelMedium) },
                            )
                        }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CeldaFormDialog(
    title: String,
    confirmLabel: String,
    initialTitulo: String,
    initialDescripcion: String,
    initialFecha: String,
    initialColor: String,
    onDismiss: () -> Unit,
    onSubmit: (titulo: String, descripcion: String, fecha: String?, color: String) -> Unit,
) {
    var titulo by rememberSaveable { mutableStateOf(initialTitulo) }
    var descripcion by rememberSaveable { mutableStateOf(initialDescripcion) }
    var fecha by rememberSaveable { mutableStateOf(initialFecha) }
    var color by rememberSaveable { mutableStateOf(initialColor) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = titulo,
                    onValueChange = { titulo = it },
                    label = { Text("Descripción breve") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = descripcion,
                    onValueChange = { descripcion = it },
                    label = { Text("Detalle (opcional)") },
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = fecha,
                    onValueChange = { fecha = it },
                    label = { Text("Fecha (YYYY-MM-DD, opcional)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CatalogosForos.coloresTablero.forEach { (code, label) ->
                        FilterChip(
                            selected = color == code,
                            onClick = { color = code },
                            label = { Text(label) },
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSubmit(titulo, descripcion, fecha.ifBlank { null }, color) },
                enabled = titulo.isNotBlank(),
            ) { Text(confirmLabel) }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar") }
        },
    )
}
