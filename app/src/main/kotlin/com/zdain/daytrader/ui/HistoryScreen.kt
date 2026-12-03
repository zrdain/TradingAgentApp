package com.zdain.daytrader.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.zdain.daytrader.HistoryFilter
import com.zdain.daytrader.UiState
import com.zdain.daytrader.data.AgentEvent
import java.util.Locale

data class SellSummary(val count: Int, val wins: Int, val totalPnl: Double) {
    val winRate get() = if (count == 0) 0.0 else wins.toDouble() / count
}

fun summarizeSells(events: List<AgentEvent>): SellSummary {
    val sells = events.filter { it.kind == "sell" }
    return SellSummary(
        count = sells.size,
        wins = sells.count { (it.pnl ?: 0.0) > 0 },
        totalPnl = sells.sumOf { it.pnl ?: 0.0 },
    )
}

@Composable
fun HistoryScreen(
    ui: UiState,
    onFilter: (HistoryFilter) -> Unit,
    onLoadMore: () -> Unit,
    onOpenSymbol: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val summary = summarizeSells(ui.history)
    LazyColumn(
        modifier = modifier,
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item(key = "filters") {
            Row(
                Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                HistoryFilter.entries.forEach { filter ->
                    FilterChip(
                        selected = ui.filter == filter,
                        onClick = { onFilter(filter) },
                        label = { Text(filter.label) },
                    )
                }
            }
        }
        if (summary.count > 0 && (ui.filter == HistoryFilter.All || ui.filter == HistoryFilter.Sold)) {
            item(key = "summary") {
                SectionCard {
                    Text("Realized P&L", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(
                        signedMoney(summary.totalPnl),
                        fontSize = 28.sp,
                        fontWeight = FontWeight.Bold,
                        color = pnlColor(summary.totalPnl),
                    )
                    Spacer(Modifier.height(8.dp))
                    StatRow {
                        LabeledValue("Closed trades", summary.count.toString())
                        LabeledValue("Win rate", percent(summary.winRate, digits = 0))
                        LabeledValue("Wins / losses", "${summary.wins} / ${summary.count - summary.wins}")
                    }
                }
            }
        }
        if (ui.history.isEmpty() && !ui.historyLoading) {
            item(key = "empty") {
                Box(Modifier.fillMaxWidth().padding(top = 48.dp), contentAlignment = Alignment.Center) {
                    Text(ui.filter.emptyText, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        if (ui.filter == HistoryFilter.Screening) {
            items(ui.history, key = { "s-${it.id}" }) { ScreeningCard(it, Modifier.animateItem(), onOpenSymbol) }
        } else {
            items(ui.history, key = { "h-${it.id}" }) { HistoryCard(it, Modifier.animateItem(), onOpenSymbol) }
        }
        item(key = "footer") {
            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                when {
                    ui.historyLoading -> CircularProgressIndicator(Modifier.padding(8.dp))
                    ui.historyHasMore -> TextButton(onClick = onLoadMore) { Text("Load more") }
                }
            }
        }
    }
}

@Composable
private fun HistoryCard(e: AgentEvent, modifier: Modifier = Modifier, onOpenSymbol: (String) -> Unit) {
    val color = eventColor(e)
    SectionCard(modifier, onClick = e.symbol?.let { { onOpenSymbol(it) } }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            GlyphBadge(eventGlyph(e.kind), color)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(e.symbol.orEmpty(), fontWeight = FontWeight.Bold, fontSize = 17.sp)
                    Spacer(Modifier.width(8.dp))
                    Pill(eventLabel(e.kind).uppercase(), color)
                }
                Text(dateTime(e.ts), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            when (e.kind) {
                "sell" -> Column(horizontalAlignment = Alignment.End) {
                    Text(signedMoney(e.pnl), fontWeight = FontWeight.Bold, fontSize = 17.sp, color = color)
                    Text(percent(e.pnlPct, signed = true, digits = 2), fontSize = 12.sp, color = color)
                }
                "buy" -> Text(money(e.dollars), fontWeight = FontWeight.Bold, fontSize = 17.sp)
            }
        }
        Spacer(Modifier.height(10.dp))
        when (e.kind) {
            "buy" -> {
                StatRow {
                    LabeledValue("Price", money(e.price))
                    LabeledValue("Shares", quantity(e.shares))
                    LabeledValue("Target", money(e.target), color = Palette.Gain)
                    LabeledValue("Stop", money(e.stop), color = Palette.Loss)
                }
            }
            "sell" -> {
                StatRow {
                    LabeledValue("Entry", money(e.entry))
                    LabeledValue("Exit", money(e.price))
                    LabeledValue("Shares", quantity(e.shares))
                    LabeledValue("Proceeds", money(e.dollars))
                }
                e.reason?.let { Text(it, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp)) }
            }
            else -> {
                Text(e.message, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                val stats = buildList {
                    e.price?.let { add("Price" to money(it)) }
                    e.low?.let { add("Buy ≤" to money(it)) }
                    e.high?.let { add("Sell ≥" to money(it)) }
                    e.gainPct?.let { add("Gain" to percent(it)) }
                    e.frequency?.let { add("Swing days" to percent(it, digits = 0)) }
                    e.sentimentLabel?.let { add("Sentiment" to "$it (${"%.2f".format(e.sentimentScore ?: 0.0)})") }
                }
                stats.chunked(4).forEach { row ->
                    Spacer(Modifier.height(10.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                        row.forEach { (label, value) -> LabeledValue(label, value) }
                    }
                }
            }
        }
    }
}

/** Label/value details shown for an approved screening result; missing values are shown as "—". */
fun screeningDetails(e: AgentEvent): List<Pair<String, String>> = listOf(
    "Price" to money(e.price),
    "Buy ≤" to money(e.low),
    "Sell ≥" to money(e.high),
    "Expected gain" to percent(e.gainPct),
    "Swing days" to percent(e.frequency, digits = 0),
    "Avg swing" to percent(e.avgSwing),
    "Avg volume" to compactNumber(e.avgVolume),
    "Sentiment" to (e.sentimentLabel?.let { label ->
        e.sentimentScore?.let { String.format(Locale.US, "%s (%.2f)", label, it) } ?: label
    } ?: "—"),
)

@Composable
private fun ScreeningCard(e: AgentEvent, modifier: Modifier = Modifier, onOpenSymbol: (String) -> Unit) {
    SectionCard(modifier, onClick = e.symbol?.let { { onOpenSymbol(it) } }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            GlyphBadge(eventGlyph(e.kind), Palette.Gain)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(e.symbol.orEmpty(), fontWeight = FontWeight.Bold, fontSize = 17.sp)
                    Spacer(Modifier.width(8.dp))
                    Pill(if (e.asset == "crypto") "CRYPTO" else "STOCK", Palette.Info)
                }
                Text(dateTime(e.ts), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Pill("APPROVED", Palette.Gain)
        }
        screeningDetails(e).chunked(4).forEach { row ->
            Spacer(Modifier.height(10.dp))
            Row(Modifier.fillMaxWidth()) {
                row.forEach { (label, value) ->
                    LabeledValue(
                        label,
                        value,
                        modifier = Modifier.weight(1f),
                        color = if (label == "Expected gain") Palette.Gain else Color.Unspecified,
                    )
                }
            }
        }
    }
}
