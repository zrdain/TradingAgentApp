package com.zdain.daytrader.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.zdain.daytrader.data.Candidate
import com.zdain.daytrader.data.Position
import com.zdain.daytrader.data.SymbolDetail

/** Fallback values from the Live screen so the details screen isn't empty while loading. */
data class DetailFallback(val position: Position?, val candidate: Candidate?)

/** The day's opening price: the regular-session open for stocks, the 12:00 AM ET price for crypto. */
fun openPrice(d: SymbolDetail): Double? =
    if (d.asset == "crypto") d.dayReference ?: d.quote.open else d.quote.open

/** Fractional change from [open] to [price], or null when either is missing/invalid. */
fun changeFromOpen(price: Double?, open: Double?): Double? {
    if (price == null || open == null || !price.isFinite() || !open.isFinite() || open <= 0) return null
    return (price - open) / open
}

/** Label/value rows for the "Today" section; the reference is the last price before midnight ET. */
fun todayStats(d: SymbolDetail): List<Pair<String, String>> {
    val q = d.quote
    val change = d.price?.let { p -> d.dayReference?.let { p - it } }
    val open = openPrice(d)
    val openValue = changeFromOpen(d.price, open)
        ?.let { "${money(open)} (${percent(it, signed = true, digits = 2)})" }
        ?: money(open)
    return buildList {
        add("Change" to (change?.let { "${signedMoney(it)} (${percent(d.dayChangePct, signed = true, digits = 2)})" } ?: "—"))
        if (d.asset == "crypto") {
            // For crypto the midnight ET price is the open, so it isn't listed twice.
            add("Open (12 AM ET)" to openValue)
        } else {
            add("Prev close" to money(d.dayReference ?: q.previousClose))
            add("Open" to openValue)
        }
        add("Volume" to compactNumber(q.volume))
        add("Day high" to money(q.dayHigh))
        add("Day low" to money(q.dayLow))
    }
}

fun keyStats(d: SymbolDetail): List<Pair<String, String>> {
    val q = d.quote
    return buildList {
        add("52-wk high" to money(q.yearHigh))
        add("52-wk low" to money(q.yearLow))
        add("1-yr change" to percent(q.yearChangePct, signed = true))
        add("Avg vol (3M)" to compactNumber(q.avgVolume3m))
        add("Avg vol (10D)" to compactNumber(q.avgVolume10d))
        q.marketCap?.let { add("Market cap" to "$" + compactNumber(it)) }
        add("50-day avg" to money(q.avg50d))
        add("200-day avg" to money(q.avg200d))
    }
}

/** Where [price] sits between [low] and [high] as 0..1, or null when the range is unknown. */
fun rangePosition(low: Double?, high: Double?, price: Double?): Float? {
    if (low == null || high == null || price == null || high <= low) return null
    return ((price - low) / (high - low)).toFloat().coerceIn(0f, 1f)
}

@Composable
fun DetailScreen(
    symbol: String,
    detail: SymbolDetail?,
    error: String?,
    fallback: DetailFallback,
    modifier: Modifier = Modifier,
) {
    val d = detail?.takeIf { it.symbol == symbol }
    val position = d?.position ?: fallback.position
    val candidate = d?.candidate ?: fallback.candidate
    val price = d?.price ?: position?.price ?: candidate?.price
    val change = d?.dayChangePct ?: position?.dayChangePct ?: candidate?.dayChangePct
    val chart = d?.chart?.takeIf { it.size >= 2 } ?: position?.chart ?: candidate?.chart.orEmpty()
    val asset = d?.asset ?: position?.asset ?: candidate?.asset ?: if (symbol.endsWith("-USD")) "crypto" else "stock"

    LazyColumn(
        modifier = modifier,
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "header") {
            SectionCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(symbol, fontSize = 26.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    Pill(if (asset == "crypto") "CRYPTO" else "STOCK", Palette.Info)
                }
                Row(verticalAlignment = Alignment.Bottom) {
                    Text(money(price), fontSize = 32.sp, fontWeight = FontWeight.Bold)
                    if (change != null) {
                        Spacer(Modifier.width(10.dp))
                        Text(
                            percent(change, signed = true, digits = 2),
                            fontSize = 17.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = pnlColor(change),
                            modifier = Modifier.padding(bottom = 5.dp),
                        )
                    }
                }
                Text("Today (since midnight ET)", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                // Crypto's open is the midnight ET price, so its change from open equals the change above.
                val fromOpen = d?.takeIf { it.asset != "crypto" }?.let { changeFromOpen(price, openPrice(it)) }
                if (fromOpen != null) {
                    Text(
                        "${percent(fromOpen, signed = true, digits = 2)} since open",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = pnlColor(fromOpen),
                    )
                }
                if (chart.size >= 2) {
                    Spacer(Modifier.height(12.dp))
                    Sparkline(
                        chart,
                        color = if ((change ?: (chart.last() - chart.first())) < 0) Palette.Loss else Palette.Gain,
                        reference = position?.entry ?: candidate?.low,
                        height = 160.dp,
                    )
                    val refLabel = when {
                        position != null -> "Dashed line: your entry ${money(position.entry)}"
                        candidate != null -> "Dashed line: buy price ${money(candidate.low)}"
                        else -> null
                    }
                    if (refLabel != null) {
                        Text(refLabel, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                } else if (d == null && error == null) {
                    Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator()
                    }
                }
                if (error != null) {
                    Spacer(Modifier.height(8.dp))
                    Text(error, color = Palette.Warn, fontSize = 13.sp)
                }
            }
        }
        if (position != null) item(key = "position") { PositionSection(position) }
        if (candidate != null) item(key = "prediction") { PredictionSection(candidate, price) }
        if (d != null) {
            item(key = "today") {
                SectionCard {
                    SectionHeader("Today")
                    StatGrid(todayStats(d))
                    RangeBar("Day range", d.quote.dayLow, d.quote.dayHigh, price)
                }
            }
            item(key = "stats") {
                SectionCard {
                    SectionHeader("Key stats")
                    StatGrid(keyStats(d))
                    RangeBar("52-week range", d.quote.yearLow, d.quote.yearHigh, price)
                }
            }
            item(key = "activity-header") {
                Text("Agent activity", fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 6.dp))
            }
            if (d.events.isEmpty()) {
                item(key = "activity-empty") {
                    Text("The agent hasn't recorded anything for $symbol yet.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            items(d.events, key = { "dev-${it.id}" }) { e ->
                Column {
                    FeedRow(e)
                    Text(dateTime(e.ts), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(start = 42.dp))
                    HorizontalDivider(Modifier.padding(top = 10.dp), color = MaterialTheme.colorScheme.outline.copy(alpha = 0.4f))
                }
            }
        }
    }
}

@Composable
private fun SectionHeader(text: String) {
    Text(text, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun StatGrid(stats: List<Pair<String, String>>, colors: Map<String, Color> = emptyMap()) {
    stats.chunked(2).forEach { row ->
        Spacer(Modifier.height(10.dp))
        Row(Modifier.fillMaxWidth()) {
            row.forEach { (label, value) ->
                LabeledValue(label, value, Modifier.weight(1f), color = colors[label] ?: Color.Unspecified)
            }
            if (row.size == 1) Spacer(Modifier.weight(1f))
        }
    }
}

@Composable
private fun RangeBar(label: String, low: Double?, high: Double?, price: Double?) {
    val fraction = rangePosition(low, high, price) ?: return
    Spacer(Modifier.height(14.dp))
    Text(label, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    Spacer(Modifier.height(6.dp))
    LinearProgressIndicator(
        progress = { fraction },
        modifier = Modifier.fillMaxWidth(),
        color = Palette.Info,
    )
    Spacer(Modifier.height(4.dp))
    StatRow {
        Text(money(low), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(money(high), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun PositionSection(p: Position) {
    SectionCard {
        SectionHeader("Your position")
        Text(signedMoney(p.unrealized), fontSize = 24.sp, fontWeight = FontWeight.Bold, color = pnlColor(p.unrealized))
        Text(percent(p.unrealizedPct, signed = true, digits = 2), fontSize = 13.sp, color = pnlColor(p.unrealized))
        StatGrid(
            listOf(
                "Shares" to quantity(p.shares),
                "Market value" to money(p.shares * p.price),
                "Entry" to money(p.entry),
                "Cost" to money(p.shares * p.entry),
                "Target" to money(p.target),
                "Stop" to money(p.stop),
            ),
            colors = mapOf("Target" to Palette.Gain, "Stop" to Palette.Loss),
        )
    }
}

@Composable
private fun PredictionSection(c: Candidate, price: Double?) {
    SectionCard {
        SectionHeader("Agent prediction")
        val status = when {
            c.held -> "Holding a position"
            price == null -> "Waiting for a price"
            price <= c.low * 1.002 -> "In the buy zone"
            else -> "${percent((price - c.low) / c.low)} above the buy price"
        }
        Text(status, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.padding(top = 2.dp))
        StatGrid(
            listOf(
                "Buy ≤" to money(c.low),
                "Sell ≥" to money(c.high),
                "Expected gain" to percent(c.gainPct),
                "Now" to money(price),
            ),
            colors = mapOf("Expected gain" to Palette.Gain),
        )
    }
}
