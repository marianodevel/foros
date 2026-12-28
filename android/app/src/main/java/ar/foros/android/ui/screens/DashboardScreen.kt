package ar.foros.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ar.foros.android.R
import ar.foros.android.ui.components.EmptyState
import ar.foros.android.ui.components.ErrorBanner
import ar.foros.android.ui.components.MonoBadge
import ar.foros.android.ui.components.StatusPill
import ar.foros.android.ui.components.formatearFechaCorta
import ar.foros.android.ui.theme.LocalForosColors
import ar.foros.android.ui.viewmodel.AppUiState

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DashboardScreen(
    state: AppUiState,
    onOpenCausa: (Int) -> Unit,
    onNavigateTab: (String) -> Unit,
    onRetry: () -> Unit,
) {
    val ext = LocalForosColors.current
    val session = state.session ?: return
    val pendientes = state.tableroCeldas.filter { it.color == "rojo" }.take(5)
    val proximasActividades = buildList {
        state.eventos.filter { it.estado == "pendiente" }.take(4).forEach {
            add(Triple(it.titulo, "${it.tipoDisplay} · ${it.causaNumero}", formatearFechaCorta(it.inicio)))
        }
        state.citas.filter { it.estado == "pendiente" }.take(3).forEach {
            add(Triple(it.titulo, "Cita${if (it.lugar.isNotBlank()) " · ${it.lugar}" else ""}", formatearFechaCorta(it.inicio)))
        }
    }.take(5)
    val recientes = state.causas.take(5)

    val hayModulos = session.puedeVerTablero || session.puedeVerAgenda || session.puedeVerCausas

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        if (state.generalError != null) {
            item {
                ErrorBanner(message = state.generalError, onRetry = onRetry)
            }
        }

        item {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = session.estudio.nombre,
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Text(
                    text = "Hola, ${session.usuario.displayName}",
                    style = MaterialTheme.typography.bodySmall,
                    color = ext.textMuted,
                )
            }
        }

        if (session.puedeVerSiped || session.puedeVerPjn) {
            item {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (session.puedeVerSiped) {
                        val est = state.siped.estado
                        val label = when {
                            est.conectado && est.sesionActiva && est.novedadesSinVer > 0 ->
                                "SIPED activo · ${est.novedadesSinVer}"
                            est.conectado && est.sesionActiva -> "SIPED activo"
                            est.conectado -> "SIPED vencido"
                            else -> "Conectar SIPED"
                        }
                        val palette = when {
                            est.conectado && est.sesionActiva -> ext.done
                            est.conectado -> ext.pending
                            else -> ext.waiting
                        }
                        StatusPill(
                            label = label,
                            palette = palette,
                            modifier = Modifier.clickable { onNavigateTab("siped") },
                        )
                    }
                    if (session.puedeVerPjn) {
                        val est = state.pjn.estado
                        val label = when {
                            est.conectado && est.sesionActiva && est.novedadesSinVer > 0 ->
                                "PJN activo · ${est.novedadesSinVer}"
                            est.conectado && est.sesionActiva -> "PJN activo"
                            est.conectado -> "PJN vencido"
                            else -> "Conectar PJN"
                        }
                        val palette = when {
                            est.conectado && est.sesionActiva -> ext.done
                            est.conectado -> ext.pending
                            else -> ext.waiting
                        }
                        StatusPill(
                            label = label,
                            palette = palette,
                            modifier = Modifier.clickable { onNavigateTab("pjn") },
                        )
                    }
                }
            }
        }

        if (!hayModulos) {
            item {
                EmptyState(
                    iconRes = R.drawable.ic_settings,
                    title = "Sin módulos operativos activos",
                    description = "Tu estudio no tiene módulos habilitados para esta cuenta.",
                )
            }
        }

        if (session.puedeVerTablero) {
            item {
                SectionHeader(
                    title = "Pendientes del tablero",
                    actionLabel = "Ver tablero",
                    onAction = { onNavigateTab("tablero") },
                )
            }
            if (pendientes.isEmpty()) {
                item {
                    SimpleCard(text = "No hay pendientes urgentes en el tablero.")
                }
            } else {
                items(pendientes, key = { "pend-${it.id}" }) { celda ->
                    val palette = ext.forColorCode(celda.color)
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = palette.background,
                        border = BorderStroke(1.dp, palette.border),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onOpenCausa(celda.causaId) },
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
                            Text(
                                text = "${celda.causaNumero} · ${celda.causaCaratula}",
                                style = MaterialTheme.typography.bodySmall,
                                color = palette.content.copy(alpha = 0.85f),
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }
                }
            }
        }

        if (session.puedeVerAgenda) {
            item {
                SectionHeader(
                    title = "Agenda próxima",
                    actionLabel = "Ver agenda",
                    onAction = { onNavigateTab("agenda") },
                )
            }
            if (proximasActividades.isEmpty()) {
                item {
                    SimpleCard(text = "Sin eventos ni citas pendientes.")
                }
            } else {
                items(proximasActividades) { (titulo, subtitulo, fecha) ->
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
                                Text(
                                    text = titulo,
                                    style = MaterialTheme.typography.bodyMedium,
                                    fontWeight = FontWeight.Medium,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    text = subtitulo,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = ext.textMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            MonoBadge(text = fecha)
                        }
                    }
                }
            }
        }

        if (session.puedeVerCausas) {
            item {
                SectionHeader(
                    title = "Causas recientes (${state.causasCount})",
                    actionLabel = "Ver todas",
                    onAction = { onNavigateTab("causas") },
                )
            }
            if (recientes.isEmpty()) {
                item {
                    SimpleCard(text = "Todavía no hay causas visibles.")
                }
            } else {
                items(recientes, key = { "causa-${it.id}" }) { causa ->
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = MaterialTheme.colorScheme.surface,
                        border = BorderStroke(1.dp, ext.borderDefault),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onOpenCausa(causa.id) },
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
                                MonoBadge(text = causa.numero.ifBlank { "S/N" })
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
                                style = MaterialTheme.typography.bodyMedium,
                                fontWeight = FontWeight.Medium,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                            val meta = listOf(causa.estado, causa.juzgadoNombre)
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
            }
        }
    }
}

@Composable
private fun SectionHeader(
    title: String,
    actionLabel: String,
    onAction: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 6.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = title,
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onBackground,
        )
        TextButton(onClick = onAction) {
            Text(actionLabel)
        }
    }
}

@Composable
private fun SimpleCard(text: String) {
    val ext = LocalForosColors.current
    Surface(
        shape = RoundedCornerShape(8.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, ext.borderDefault),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(14.dp),
            style = MaterialTheme.typography.bodySmall,
            color = ext.textMuted,
        )
    }
}
