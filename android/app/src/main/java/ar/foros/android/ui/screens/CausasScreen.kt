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
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import ar.foros.android.ui.components.EmptyState
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.LoadingState
import ar.foros.android.ui.components.MonoBadge
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.components.formatearFechaCorta
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

@Composable
fun CausasScreen(
    state: AppUiState,
    onSearch: (String) -> Unit,
    onLoadMore: (Int) -> Unit,
    onOpenCausa: (Int) -> Unit,
    onCreateCausa: (tipo: String, numero: String, caratula: String, estado: String, notas: String, onDone: () -> Unit) -> Unit,
) {
    val ext = LocalForosColors.current
    val session = state.session ?: return
    var query by rememberSaveable(state.causasQuery) { mutableStateOf(state.causasQuery) }
    var showCreate by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = {
            if (session.puedeCrearCausas) {
                FloatingActionButton(
                    onClick = { showCreate = true },
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary,
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_add),
                        contentDescription = "Nueva causa",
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
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                OutlinedTextField(
                    value = query,
                    onValueChange = {
                        query = it
                        onSearch(it)
                    },
                    placeholder = { Text("Buscar por número o carátula...") },
                    leadingIcon = {
                        Icon(
                            painter = painterResource(R.drawable.ic_search),
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                    },
                    singleLine = true,
                    modifier = Modifier.weight(1f),
                )
            }
            Spacer(Modifier.height(12.dp))

            if (state.isLoadingCausas && state.causas.isEmpty()) {
                LoadingState("Cargando causas...")
            } else {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    contentPadding = PaddingValues(bottom = 88.dp),
                ) {
                    if (state.generalError != null) {
                        item {
                            ErrorBanner(
                                message = state.generalError,
                                onRetry = { onSearch(query) },
                            )
                        }
                    }

                    if (state.causas.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_folder,
                                title = "Sin causas para mostrar",
                                description = if (query.isNotBlank()) {
                                    "Probá con otro término de búsqueda."
                                } else {
                                    "No hay causas cargadas en tu estudio."
                                },
                            )
                        }
                    }

                    items(state.causas, key = { it.id }) { causa ->
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = MaterialTheme.colorScheme.surface,
                            border = BorderStroke(1.dp, ext.borderDefault),
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { onOpenCausa(causa.id) },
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
                                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                        MonoBadge(text = causa.numero.ifBlank { "S/N" })
                                        if (causa.sistemaNombre.isNotBlank()) {
                                            MonoBadge(text = causa.sistemaNombre)
                                        }
                                    }
                                    if (causa.fechaUltMov != null) {
                                        Text(
                                            text = formatearFechaCorta(causa.fechaUltMov),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = ext.textMuted,
                                        )
                                    }
                                }
                                Text(
                                    text = causa.caratula.ifBlank { "Sin carátula" },
                                    style = MaterialTheme.typography.titleMedium,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                val meta = listOf(causa.estado, causa.juzgadoNombre, causa.organismoNombre)
                                    .filter { it.isNotBlank() }
                                    .joinToString(" · ")
                                if (meta.isNotBlank()) {
                                    Text(
                                        text = meta,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = ext.textMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }

                    val nextPage = state.causasNextPage
                    if (nextPage != null) {
                        item {
                            OutlinedButton(
                                onClick = { onLoadMore(nextPage) },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(6.dp),
                            ) {
                                Text("Cargar más causas")
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreate) {
        NuevaCausaDialog(
            onDismiss = { showCreate = false },
            onSubmit = { tipo, numero, caratula, estado, notas ->
                onCreateCausa(tipo, numero, caratula, estado, notas) {
                    showCreate = false
                }
            },
        )
    }
}

@Composable
private fun NuevaCausaDialog(
    onDismiss: () -> Unit,
    onSubmit: (tipo: String, numero: String, caratula: String, estado: String, notas: String) -> Unit,
) {
    var tipo by rememberSaveable { mutableStateOf("judicial") }
    var numero by rememberSaveable { mutableStateOf("") }
    var caratula by rememberSaveable { mutableStateOf("") }
    var estado by rememberSaveable { mutableStateOf("") }
    var notas by rememberSaveable { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Nueva causa") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CatalogosForos.tiposCausa.forEach { (code, label) ->
                        FilterChip(
                            selected = tipo == code,
                            onClick = { tipo = code },
                            label = { Text(label) },
                        )
                    }
                }
                OutlinedTextField(
                    value = numero,
                    onValueChange = { numero = it },
                    label = { Text("Número") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = caratula,
                    onValueChange = { caratula = it },
                    label = { Text("Carátula") },
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = estado,
                    onValueChange = { estado = it },
                    label = { Text("Estado") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = notas,
                    onValueChange = { notas = it },
                    label = { Text("Notas") },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        },
        confirmButton = {
            Button(
                onClick = { onSubmit(tipo, numero, caratula, estado, notas) },
                enabled = numero.isNotBlank(),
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
fun CausaDetailScreen(
    state: AppUiState,
    onRetry: () -> Unit,
    onUpdateCeldaColor: (Int, String) -> Unit,
) {
    val ext = LocalForosColors.current
    val detail = state.causaDetail
    val session = state.session

    if (detail.isLoading) {
        LoadingState("Cargando detalle de la causa...")
        return
    }
    if (detail.error != null || detail.causa == null) {
        Column(modifier = Modifier.padding(16.dp)) {
            ErrorBanner(
                message = detail.error ?: "No se encontró la causa.",
                onRetry = onRetry,
            )
        }
        return
    }

    val causa = detail.causa
    val tabs = buildList {
        if (detail.movimientos.isNotEmpty() || causa.sistemaNombre.isNotBlank()) {
            add("movimientos" to "Movimientos (${detail.movimientos.size})")
        }
        if (session?.puedeVerTablero == true) {
            add("pendientes" to "Pendientes (${detail.celdas.size})")
        }
        if (session?.puedeVerAgenda == true) {
            add("eventos" to "Eventos (${detail.eventos.size})")
        }
    }
    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    if (selectedTab >= tabs.size) selectedTab = 0

    Column(modifier = Modifier.fillMaxSize()) {
        // Cabecera resumen
        Surface(
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, ext.borderDefault),
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            shape = RoundedCornerShape(8.dp),
        ) {
            Column(
                modifier = Modifier.padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    MonoBadge(text = causa.numero.ifBlank { "S/N" })
                    MonoBadge(text = causa.tipoDisplay)
                    if (causa.sistemaNombre.isNotBlank()) {
                        MonoBadge(text = causa.sistemaNombre)
                    }
                }
                Text(
                    text = causa.caratula.ifBlank { "Sin carátula" },
                    style = MaterialTheme.typography.titleLarge,
                )
                if (causa.juzgadoNombre.isNotBlank()) {
                    Text(
                        text = "Juzgado: ${causa.juzgadoNombre}",
                        style = MaterialTheme.typography.bodySmall,
                        color = ext.textMuted,
                    )
                }
                if (causa.organismoNombre.isNotBlank()) {
                    Text(
                        text = "Organismo: ${causa.organismoNombre}",
                        style = MaterialTheme.typography.bodySmall,
                        color = ext.textMuted,
                    )
                }
                if (causa.estado.isNotBlank()) {
                    Text(
                        text = "Estado: ${causa.estado}",
                        style = MaterialTheme.typography.bodySmall,
                        color = ext.textMuted,
                    )
                }
                if (causa.notas.isNotBlank()) {
                    Text(
                        text = causa.notas,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }
            }
        }

        if (tabs.isEmpty()) {
            EmptyState(
                iconRes = R.drawable.ic_folder,
                title = "Sin pestañas adicionales",
                description = "No hay movimientos ni módulos complementarios activos para esta causa.",
            )
            return
        }

        PrimaryTabRow(selectedTabIndex = selectedTab) {
            tabs.forEachIndexed { idx, (_, title) ->
                Tab(
                    selected = selectedTab == idx,
                    onClick = { selectedTab = idx },
                    text = {
                        Text(
                            text = title,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            style = MaterialTheme.typography.labelMedium,
                        )
                    },
                )
            }
        }

        val currentKey = tabs[selectedTab].first
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            when (currentKey) {
                "movimientos" -> {
                    if (detail.movimientos.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_folder,
                                title = "Sin movimientos",
                                description = "No hay movimientos sincronizados para esta causa.",
                            )
                        }
                    } else {
                        items(detail.movimientos, key = { it.id }) { mov ->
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
                                        Text(
                                            text = mov.descripcion,
                                            style = MaterialTheme.typography.bodySmall,
                                        )
                                    }
                                    if (mov.generadoPor.isNotBlank() || mov.estado.isNotBlank()) {
                                        Text(
                                            text = listOf(mov.estado, mov.generadoPor)
                                                .filter { it.isNotBlank() }
                                                .joinToString(" · "),
                                            style = MaterialTheme.typography.bodySmall,
                                            color = ext.textMuted,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }

                "pendientes" -> {
                    if (detail.celdas.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_board,
                                title = "Sin pendientes",
                                description = "Esta causa todavía no tiene celdas en el tablero.",
                            )
                        }
                    } else {
                        items(detail.celdas, key = { it.id }) { celda ->
                            val palette = ext.forColorCode(celda.color)
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = palette.background,
                                border = BorderStroke(1.dp, palette.border),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Column(
                                    modifier = Modifier.padding(12.dp),
                                    verticalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        StatusPill(label = celda.colorLabel, palette = palette)
                                        Text(
                                            text = formatearFechaCorta(celda.fecha),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = palette.content,
                                        )
                                    }
                                    Text(
                                        text = celda.titulo,
                                        style = MaterialTheme.typography.titleMedium,
                                        color = palette.content,
                                    )
                                    if (session?.puedeEditarTablero == true) {
                                        TextButton(
                                            onClick = {
                                                val next = if (celda.color == "verde") "rojo" else "verde"
                                                onUpdateCeldaColor(celda.id, next)
                                            },
                                        ) {
                                            Text(
                                                if (celda.color == "verde") "Marcar pendiente" else "Marcar completado",
                                                color = palette.content,
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                "eventos" -> {
                    if (detail.eventos.isEmpty()) {
                        item {
                            EmptyState(
                                iconRes = R.drawable.ic_calendar,
                                title = "Sin eventos",
                                description = "No hay eventos de agenda vinculados a esta causa.",
                            )
                        }
                    } else {
                        items(detail.eventos, key = { it.id }) { ev ->
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, ext.borderDefault),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(12.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(ev.titulo, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                                        Text(
                                            text = "${ev.tipoDisplay} · ${ev.estadoDisplay}",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = ext.textMuted,
                                        )
                                    }
                                    MonoBadge(text = formatearFechaCorta(ev.inicio))
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
