package com.zdain.daytrader.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

val AgentJson = Json {
    ignoreUnknownKeys = true
    coerceInputValues = true
    explicitNulls = false
}

@Serializable
data class PhaseInfo(
    val phase: String = "idle",
    val message: String = "",
    val since: Double = 0.0,
)

@Serializable
data class CurrentWork(
    val symbol: String = "",
    val step: String = "",
)

@Serializable
data class Position(
    val symbol: String,
    val asset: String = "stock",
    val shares: Double = 0.0,
    val entry: Double = 0.0,
    val target: Double = 0.0,
    val stop: Double = 0.0,
    val price: Double = 0.0,
    val unrealized: Double = 0.0,
    @SerialName("unrealized_pct") val unrealizedPct: Double = 0.0,
    val chart: List<Double> = emptyList(),
    /** Change since the last price before midnight ET; null until the server has loaded it. */
    @SerialName("day_change_pct") val dayChangePct: Double? = null,
)

@Serializable
data class Candidate(
    val symbol: String,
    val asset: String = "stock",
    val low: Double = 0.0,
    val high: Double = 0.0,
    @SerialName("gain_pct") val gainPct: Double = 0.0,
    val price: Double? = null,
    val held: Boolean = false,
    val chart: List<Double> = emptyList(),
    /** Change since the last price before midnight ET; null until the server has loaded it. */
    @SerialName("day_change_pct") val dayChangePct: Double? = null,
)

@Serializable
data class AgentEvent(
    val id: Long,
    val ts: Double,
    val kind: String,
    val asset: String = "system",
    val symbol: String? = null,
    val message: String = "",
    val stage: String? = null,
    val price: Double? = null,
    val low: Double? = null,
    val high: Double? = null,
    @SerialName("gain_pct") val gainPct: Double? = null,
    val frequency: Double? = null,
    @SerialName("avg_swing") val avgSwing: Double? = null,
    @SerialName("avg_volume") val avgVolume: Double? = null,
    @SerialName("sentiment_score") val sentimentScore: Double? = null,
    @SerialName("sentiment_label") val sentimentLabel: String? = null,
    val shares: Double? = null,
    val dollars: Double? = null,
    val target: Double? = null,
    val stop: Double? = null,
    val entry: Double? = null,
    val pnl: Double? = null,
    @SerialName("pnl_pct") val pnlPct: Double? = null,
    val reason: String? = null,
) {
    val isTrade get() = kind == "buy" || kind == "sell"
}

@Serializable
data class AgentState(
    val running: Boolean = false,
    val stopping: Boolean = false,
    val mode: String = "paper",
    @SerialName("started_at") val startedAt: Double? = null,
    @SerialName("server_time") val serverTime: Double = 0.0,
    val error: String? = null,
    val phases: Map<String, PhaseInfo> = emptyMap(),
    val current: Map<String, CurrentWork> = emptyMap(),
    val pnl: Map<String, Double> = emptyMap(),
    val trades: Map<String, Int> = emptyMap(),
    val positions: List<Position> = emptyList(),
    val candidates: List<Candidate> = emptyList(),
    val feed: List<AgentEvent> = emptyList(),
) {
    val realizedPnl get() = pnl.values.sum()
    val unrealizedPnl get() = positions.sumOf { it.unrealized }
    val tradeCount get() = trades.values.sum()
}

@Serializable
data class HistoryResponse(val events: List<AgentEvent> = emptyList())

@Serializable
data class Quote(
    @SerialName("last_price") val lastPrice: Double? = null,
    val open: Double? = null,
    @SerialName("day_high") val dayHigh: Double? = null,
    @SerialName("day_low") val dayLow: Double? = null,
    @SerialName("previous_close") val previousClose: Double? = null,
    val volume: Double? = null,
    @SerialName("avg_volume_10d") val avgVolume10d: Double? = null,
    @SerialName("avg_volume_3m") val avgVolume3m: Double? = null,
    @SerialName("year_high") val yearHigh: Double? = null,
    @SerialName("year_low") val yearLow: Double? = null,
    @SerialName("year_change_pct") val yearChangePct: Double? = null,
    @SerialName("market_cap") val marketCap: Double? = null,
    @SerialName("avg_50d") val avg50d: Double? = null,
    @SerialName("avg_200d") val avg200d: Double? = null,
)

@Serializable
data class SymbolDetail(
    val symbol: String,
    val asset: String = "stock",
    val price: Double? = null,
    @SerialName("day_change_pct") val dayChangePct: Double? = null,
    /** Last price before midnight ET; the day change is measured from it. */
    @SerialName("day_reference") val dayReference: Double? = null,
    val chart: List<Double> = emptyList(),
    val quote: Quote = Quote(),
    val position: Position? = null,
    val candidate: Candidate? = null,
    val events: List<AgentEvent> = emptyList(),
)

@Serializable
data class StopRequest(val flatten: Boolean)
