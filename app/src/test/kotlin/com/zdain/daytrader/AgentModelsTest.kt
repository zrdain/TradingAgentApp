package com.zdain.daytrader

import com.zdain.daytrader.data.AgentJson
import com.zdain.daytrader.data.AgentState
import com.zdain.daytrader.data.HistoryResponse
import com.zdain.daytrader.ui.money
import com.zdain.daytrader.ui.percent
import com.zdain.daytrader.ui.signedMoney
import com.zdain.daytrader.ui.summarizeSells
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AgentModelsTest {
    @Test
    fun parsesServerState() {
        val json = """
            {"running": true, "stopping": false, "mode": "paper", "started_at": 100.0, "server_time": 160.0,
             "error": null, "extra": 1,
             "phases": {"stock": {"phase": "screening", "message": "Screening the universe", "since": 1.0}},
             "current": {"stock": {"symbol": "MARA", "step": "Scoring news sentiment"}},
             "pnl": {"stock": 12.5, "crypto": -2.0}, "trades": {"stock": 2, "crypto": 1},
             "positions": [{"symbol": "MARA", "asset": "stock", "shares": 10.0, "entry": 6.0, "target": 6.5,
                            "stop": 5.8, "price": 6.2, "unrealized": 2.0, "unrealized_pct": 0.033}],
             "candidates": [{"symbol": "RIOT", "asset": "stock", "low": 19.2, "high": 20.6, "gain_pct": 0.07,
                             "price": null, "held": false}],
             "feed": [{"id": 3, "ts": 1.0, "kind": "denied", "asset": "stock", "symbol": "GME", "message": "no"}]}
        """
        val state = AgentJson.decodeFromString<AgentState>(json)
        assertTrue(state.running)
        assertEquals("MARA", state.current.getValue("stock").symbol)
        assertEquals(10.5, state.realizedPnl, 1e-9)
        assertEquals(2.0, state.unrealizedPnl, 1e-9)
        assertEquals(3, state.tradeCount)
        assertNull(state.candidates.single().price)
        assertEquals("denied", state.feed.single().kind)
    }

    @Test
    fun summarizesSellHistory() {
        val events = AgentJson.decodeFromString<HistoryResponse>(
            """{"events": [
                {"id": 1, "ts": 1.0, "kind": "sell", "pnl": 5.0},
                {"id": 2, "ts": 2.0, "kind": "sell", "pnl": -2.0},
                {"id": 3, "ts": 3.0, "kind": "buy"},
                {"id": 4, "ts": 4.0, "kind": "sell", "pnl": 1.0}]}""",
        ).events
        val summary = summarizeSells(events)
        assertEquals(3, summary.count)
        assertEquals(2, summary.wins)
        assertEquals(4.0, summary.totalPnl, 1e-9)
        assertEquals(2.0 / 3.0, summary.winRate, 1e-9)
    }

    @Test
    fun formatsValues() {
        assertEquals("$1,234.50", money(1234.5))
        assertEquals("-$2.00", money(-2.0))
        assertEquals("+$3.10", signedMoney(3.1))
        assertEquals("-$3.10", signedMoney(-3.1))
        assertEquals("7.2%", percent(0.072))
        assertEquals("+3.40%", percent(0.034, signed = true, digits = 2))
        assertEquals("—", money(null))
    }
}
