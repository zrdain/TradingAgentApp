package com.zdain.daytrader.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.zdain.daytrader.UiState
import com.zdain.daytrader.data.AgentEvent
import com.zdain.daytrader.data.AgentState
import com.zdain.daytrader.data.Candidate
import com.zdain.daytrader.data.Position

@Composable
fun DashboardScreen(
    ui: UiState,
    onStart: () -> Unit,
    onStop: (flatten: Boolean) -> Unit,
    onOpenSymbol: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state = ui.state
    var confirmStart by remember { mutableStateOf(false) }
    var confirmStop by remember { mutableStateOf(false) }

    LazyColumn(
        modifier = modifier,
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "status") {
            StatusCard(
                state = state,
                error = ui.connectionError,
                busy = ui.busy,
                onToggle = {
                    when {
                        state?.running == true -> if (state.positions.isEmpty()) onStop(false) else confirmStop = true
                        state?.mode == "live" -> confirmStart = true
                        else -> onStart()
                    }
                },
            )
        }
        if (state != null) {
            item(key = "pnl") { PnlCard(state) }
            item(key = "now") { NowCard(state) }
            if (state.positions.isNotEmpty()) {
                item(key = "positions-header") { SectionTitle("Open positions", state.positions.size) }
                items(state.positions, key = { "pos-${it.symbol}" }) { PositionCard(it) { onOpenSymbol(it.symbol) } }
            }
            if (state.candidates.isNotEmpty()) {
                item(key = "watch-header") { SectionTitle("Approved · waiting for entry", state.candidates.size) }
                items(state.candidates, key = { "cand-${it.symbol}" }) { CandidateCard(it) { onOpenSymbol(it.symbol) } }
            }
            item(key = "feed-header") { SectionTitle("Live activity", null, live = state.running) }
            if (state.feed.isEmpty()) {
                item(key = "feed-empty") {
                    Text(
                        "Nothing yet. Press Start to begin analyzing.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(vertical = 8.dp),
                    )
                }
            }
            items(state.feed, key = { "ev-${it.id}" }) { FeedRow(it, Modifier.animateItem(), onOpenSymbol) }
        }
    }

    if (confirmStart) {
        ConfirmDialog(
            title = "Start LIVE trading?",
            text = "The agent will place REAL orders with real money.",
            confirm = "Start live",
            onConfirm = { confirmStart = false; onStart() },
            onDismiss = { confirmStart = false },
        )
    }
    if (confirmStop && state != null) {
        StopDialog(
            positions = state.positions.size,
            onStop = { flatten -> confirmStop = false; onStop(flatten) },
            onDismiss = { confirmStop = false },
        )
    }
}

@Composable
private fun StatusCard(state: AgentState?, error: String?, busy: Boolean, onToggle: () -> Unit) {
    val running = state?.running == true
    val stopping = state?.stopping == true
    val (label, color) = when {
        state == null -> (if (error != null) "Offline" else "Connecting…") to Palette.Muted
        stopping -> "Stopping…" to Palette.Warn
        running -> "Running" to Palette.Gain
        else -> "Stopped" to Palette.Muted
    }
    SectionCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PulsingDot(color, active = running || stopping || state == null && error == null, size = 12)
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(label, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                val sub = when {
                    running && state?.startedAt != null ->
                        "Up ${duration((state.serverTime - state.startedAt).toLong())}"
                    state?.error != null -> state.error
                    else -> null
                }
                if (sub != null) Text(sub, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (state != null) {
                Pill(state.mode.uppercase(), if (state.mode == "live") Palette.Loss else Palette.Info)
            }
        }
        if (error != null) {
            Spacer(Modifier.height(10.dp))
            Text(error, color = Palette.Warn, fontSize = 13.sp)
        }
        Spacer(Modifier.height(14.dp))
        Button(
            onClick = onToggle,
            enabled = state != null && !busy && !stopping,
            modifier = Modifier.fillMaxWidth().height(52.dp),
            shape = RoundedCornerShape(14.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = if (running) Palette.Loss else MaterialTheme.colorScheme.primary,
                contentColor = if (running) Color.White else MaterialTheme.colorScheme.onPrimary,
            ),
        ) {
            Text(
                when {
                    busy -> "Please wait…"
                    stopping -> "Stopping…"
                    running -> "Stop"
                    else -> "Start"
                },
                fontSize = 17.sp,
                fontWeight = FontWeight.Bold,
            )
        }
    }
}

@Composable
private fun PnlCard(state: AgentState) {
    val total = state.realizedPnl + state.unrealizedPnl
    SectionCard {
        Text("Today's P&L", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(signedMoney(total), fontSize = 32.sp, fontWeight = FontWeight.Bold, color = pnlColor(total))
        Spacer(Modifier.height(10.dp))
        StatRow {
            LabeledValue("Realized", signedMoney(state.realizedPnl), color = pnlColor(state.realizedPnl))
            LabeledValue("Unrealized", signedMoney(state.unrealizedPnl), color = pnlColor(state.unrealizedPnl))
            LabeledValue("Buys today", state.tradeCount.toString())
        }
    }
}

private fun assetTitle(asset: String) = if (asset == "crypto") "Crypto" else "Stocks"

private fun phaseColor(phase: String) = when (phase) {
    "screening" -> Palette.Info
    "trading" -> Palette.Gain
    "starting" -> Palette.Info
    "closed", "idle", "stopped" -> Palette.Muted
    else -> Palette.Muted
}

private fun phaseLabel(phase: String) = when (phase) {
    "screening" -> "ANALYZING"
    "trading" -> "TRADING"
    "starting" -> "STARTING"
    "closed" -> "MARKET CLOSED"
    "idle" -> "IDLE"
    "stopped" -> "STOPPED"
    else -> phase.uppercase()
}

@Composable
private fun NowCard(state: AgentState) {
    SectionCard {
        Text("Right now", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        val assets = listOf("stock", "crypto").filter { it in state.phases }
        if (assets.isEmpty()) {
            Text(
                if (state.running) "Starting up…" else "Agent is stopped",
                modifier = Modifier.padding(top = 6.dp),
                fontWeight = FontWeight.SemiBold,
            )
        }
        assets.forEachIndexed { index, asset ->
            if (index > 0) Spacer(Modifier.height(14.dp))
            val phase = state.phases.getValue(asset)
            val work = state.current[asset]
            val color = phaseColor(phase.phase)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(assetTitle(asset), fontWeight = FontWeight.SemiBold, fontSize = 16.sp, modifier = Modifier.weight(1f))
                Pill(phaseLabel(phase.phase), color)
            }
            Text(phase.message, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            AnimatedVisibility(visible = work != null) {
                Column(Modifier.padding(top = 8.dp)) {
                    Text(
                        "${work?.symbol.orEmpty()} · ${work?.step.orEmpty()}",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Medium,
                        color = Palette.Info,
                    )
                    Spacer(Modifier.height(6.dp))
                    LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.Info)
                }
            }
        }
    }
}

@Composable
private fun SectionTitle(text: String, count: Int?, live: Boolean = false) {
    Row(Modifier.padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, fontSize = 16.sp, fontWeight = FontWeight.Bold)
        if (count != null) {
            Spacer(Modifier.width(8.dp))
            Pill(count.toString(), Palette.Muted)
        }
        if (live) {
            Spacer(Modifier.width(8.dp))
            PulsingDot(Palette.Gain, active = true, size = 8)
        }
    }
}

@Composable
private fun PositionCard(p: Position, onClick: () -> Unit) {
    val span = (p.target - p.stop).takeIf { it > 0 } ?: 1.0
    val progress = ((p.price - p.stop) / span).toFloat().coerceIn(0f, 1f)
    SectionCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            GlyphBadge("▲", Palette.Gain)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                SymbolWithDayChange(p.symbol, p.dayChangePct)
                Text(
                    "${quantity(p.shares)} @ ${money(p.entry)}",
                    fontSize = 12.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(signedMoney(p.unrealized), fontWeight = FontWeight.Bold, color = pnlColor(p.unrealized))
                Text(percent(p.unrealizedPct, signed = true, digits = 2), fontSize = 12.sp, color = pnlColor(p.unrealized))
            }
        }
        PriceChart(p.chart, p.dayChangePct, reference = p.entry)
        Spacer(Modifier.height(12.dp))
        LinearProgressIndicator(
            progress = { progress },
            modifier = Modifier.fillMaxWidth(),
            color = if (p.price >= p.entry) Palette.Gain else Palette.Loss,
        )
        Spacer(Modifier.height(4.dp))
        StatRow {
            Text("Stop ${money(p.stop)}", fontSize = 11.sp, color = Palette.Loss)
            Text("Now ${money(p.price)}", fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
            Text("Target ${money(p.target)}", fontSize = 11.sp, color = Palette.Gain)
        }
    }
}

@Composable
private fun SymbolWithDayChange(symbol: String, dayChangePct: Double?) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(symbol, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        if (dayChangePct != null) {
            Spacer(Modifier.width(8.dp))
            Text(
                percent(dayChangePct, signed = true, digits = 2),
                fontSize = 13.sp,
                fontWeight = FontWeight.SemiBold,
                color = pnlColor(dayChangePct),
            )
        }
    }
}

/** Today's (since midnight ET) price history; hidden until the server has loaded it. */
@Composable
private fun PriceChart(chart: List<Double>, dayChangePct: Double?, reference: Double) {
    if (chart.size < 2) return
    val trend = dayChangePct ?: (chart.last() - chart.first())
    Spacer(Modifier.height(10.dp))
    Sparkline(chart, color = if (trend < 0) Palette.Loss else Palette.Gain, reference = reference)
}

@Composable
private fun CandidateCard(c: Candidate, onClick: () -> Unit) {
    val price = c.price
    val status = when {
        c.held -> "HELD" to Palette.Gain
        price == null -> "WAITING" to Palette.Muted
        price <= c.low * 1.002 -> "IN BUY ZONE" to Palette.Gain
        else -> "${percent((price - c.low) / c.low)} above buy" to Palette.Info
    }
    SectionCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            GlyphBadge("✓", Palette.Gain)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                SymbolWithDayChange(c.symbol, c.dayChangePct)
                Text(
                    "Expected gain ${percent(c.gainPct)}",
                    fontSize = 12.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Pill(status.first, status.second)
        }
        PriceChart(c.chart, c.dayChangePct, reference = c.low)
        Spacer(Modifier.height(10.dp))
        StatRow {
            LabeledValue("Buy ≤", money(c.low))
            LabeledValue("Price", money(price))
            LabeledValue("Sell ≥", money(c.high))
        }
    }
}

@Composable
fun FeedRow(event: AgentEvent, modifier: Modifier = Modifier, onOpenSymbol: ((String) -> Unit)? = null) {
    val color = eventColor(event)
    val symbol = event.symbol
    val clickable = if (symbol != null && onOpenSymbol != null) {
        Modifier.clickable { onOpenSymbol(symbol) }
    } else {
        Modifier
    }
    Row(modifier.fillMaxWidth().then(clickable), verticalAlignment = Alignment.Top) {
        GlyphBadge(eventGlyph(event.kind), color, size = 30)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (event.symbol != null) {
                    Text(event.symbol, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    Spacer(Modifier.width(6.dp))
                }
                Text(eventLabel(event.kind), fontSize = 12.sp, color = color, fontWeight = FontWeight.SemiBold)
            }
            Text(event.message, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Text(clockTime(event.ts), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
