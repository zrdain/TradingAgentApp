package com.zdain.daytrader

import com.zdain.daytrader.data.AgentJson
import com.zdain.daytrader.data.SymbolDetail
import com.zdain.daytrader.ui.changeFromOpen
import com.zdain.daytrader.ui.keyStats
import com.zdain.daytrader.ui.openPrice
import com.zdain.daytrader.ui.rangePosition
import com.zdain.daytrader.ui.todayStats
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

class DetailScreenTest {
    private val stock = AgentJson.decodeFromString<SymbolDetail>(
        """{"symbol": "AAPL", "asset": "stock", "price": 110.0, "day_change_pct": 0.1, "day_reference": 100.0,
            "chart": [100.0, 110.0],
            "quote": {"open": 101.0, "day_high": 112.0, "day_low": 99.5, "previous_close": 100.0,
                      "volume": 14285567, "avg_volume_3m": 43932849, "avg_volume_10d": 47074070,
                      "year_high": 360.83, "year_low": 243.42, "year_change_pct": 0.2359,
                      "market_cap": 5115328064000, "avg_50d": 344.08, "avg_200d": 305.76},
            "position": {"symbol": "AAPL", "shares": 2, "entry": 105, "price": 110},
            "candidate": null,
            "events": [{"id": 1, "ts": 1.0, "kind": "approved", "symbol": "AAPL"}],
            "unknown": 1}""",
    )

    @Test
    fun parsesDetail() {
        assertEquals(2.0, stock.position!!.shares, 0.0)
        assertNull(stock.candidate)
        assertEquals("approved", stock.events.single().kind)
    }

    @Test
    fun todayStatsUseMidnightReference() {
        val stats = todayStats(stock).toMap()
        assertEquals("+$10.00 (+10.00%)", stats["Change"])
        assertEquals("$100.00", stats["Prev close"])
        assertEquals("14.29M", stats["Volume"])
    }

    @Test
    fun openShowsPercentChangeFromOpen() {
        // price 110 vs open 101
        assertEquals("$101.00 (+8.91%)", todayStats(stock).toMap()["Open"])
        val down = stock.copy(price = 99.99)
        assertEquals("$101.00 (-1.00%)", todayStats(down).toMap()["Open"])
        val noOpen = stock.copy(quote = stock.quote.copy(open = null))
        assertEquals("—", todayStats(noOpen).toMap()["Open"])
    }

    @Test
    fun changeFromOpenRejectsInvalidValues() {
        assertEquals(0.1, changeFromOpen(110.0, 100.0)!!, 1e-12)
        assertNull(changeFromOpen(null, 100.0))
        assertNull(changeFromOpen(110.0, 0.0))
        assertNull(changeFromOpen(Double.NaN, 100.0))
    }

    @Test
    fun cryptoOpenIsMidnightEtPrice() {
        val crypto = stock.copy(symbol = "BTC-USD", asset = "crypto")
        assertEquals(100.0, openPrice(crypto)!!, 0.0)
        val stats = todayStats(crypto).toMap()
        assertEquals("$100.00 (+10.00%)", stats["Open (12 AM ET)"])
        assertFalse(stats.containsKey("Prev close"))
        assertFalse(stats.containsKey("Open"))
    }

    @Test
    fun keyStatsOmitMissingMarketCap() {
        assertEquals("$5.12T", keyStats(stock).toMap()["Market cap"])
        val noCap = stock.copy(quote = stock.quote.copy(marketCap = null))
        assertFalse(keyStats(noCap).toMap().containsKey("Market cap"))
    }

    @Test
    fun missingDetailShowsDashes() {
        val empty = SymbolDetail(symbol = "X")
        assertEquals("—", todayStats(empty).toMap()["Change"])
        assertEquals("—", keyStats(empty).toMap()["52-wk high"])
    }

    @Test
    fun rangePositionIsClamped() {
        assertEquals(0.5f, rangePosition(10.0, 20.0, 15.0)!!, 1e-6f)
        assertEquals(1f, rangePosition(10.0, 20.0, 25.0)!!, 1e-6f)
        assertNull(rangePosition(20.0, 10.0, 15.0))
        assertNull(rangePosition(null, 10.0, 15.0))
    }
}
