package com.zdain.daytrader

import com.zdain.daytrader.data.AgentJson
import com.zdain.daytrader.data.AgentEvent
import com.zdain.daytrader.ui.compactNumber
import com.zdain.daytrader.ui.screeningDetails
import org.junit.Assert.assertEquals
import org.junit.Test

class ScreeningHistoryTest {
    @Test
    fun screeningFilterRequestsOnlyApprovedEvents() {
        assertEquals(setOf("approved"), HistoryFilter.Screening.kinds)
        assertEquals("Screening history", HistoryFilter.Screening.label)
    }

    @Test
    fun showsAllScreeningDetails() {
        val event = AgentJson.decodeFromString<AgentEvent>(
            """{"id": 7, "ts": 1.0, "kind": "approved", "asset": "stock", "symbol": "MARA",
                "price": 6.2, "low": 6.0, "high": 6.5, "gain_pct": 0.083, "frequency": 0.6,
                "avg_swing": 0.071, "avg_volume": 52300000, "sentiment_score": 0.42,
                "sentiment_label": "positive", "stage": "predict"}""",
        )
        assertEquals(
            listOf(
                "Price" to "$6.20", "Buy ≤" to "$6.00", "Sell ≥" to "$6.50", "Expected gain" to "8.3%",
                "Swing days" to "60%", "Avg swing" to "7.1%", "Avg volume" to "52.30M",
                "Sentiment" to "positive (0.42)",
            ),
            screeningDetails(event),
        )
    }

    @Test
    fun missingDetailsShowDash() {
        val details = screeningDetails(AgentEvent(id = 1, ts = 0.0, kind = "approved")).toMap()
        assertEquals("—", details["Avg volume"])
        assertEquals("—", details["Sentiment"])
        assertEquals("—", details["Price"])
    }

    @Test
    fun formatsCompactNumbers() {
        assertEquals("950", compactNumber(950.0))
        assertEquals("1.50K", compactNumber(1500.0))
        assertEquals("2.00B", compactNumber(2e9))
        assertEquals("—", compactNumber(null))
        assertEquals("—", compactNumber(Double.NaN))
    }
}
