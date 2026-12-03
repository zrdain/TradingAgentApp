package com.zdain.daytrader

import com.zdain.daytrader.data.AgentJson
import com.zdain.daytrader.data.AgentState
import com.zdain.daytrader.ui.sparklineLevel
import com.zdain.daytrader.ui.sparklinePoints
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SparklineTest {
    @Test
    fun scalesPricesToCanvas() {
        val points = sparklinePoints(listOf(10.0, 20.0, 15.0), width = 100f, height = 50f)
        assertEquals(listOf(0f, 50f, 100f), points.map { it.x })
        assertEquals(listOf(50f, 0f, 25f), points.map { it.y })
    }

    @Test
    fun flatSeriesIsCentered() {
        assertEquals(listOf(5f, 5f), sparklinePoints(listOf(3.0, 3.0), 10f, 10f).map { it.y })
    }

    @Test
    fun needsAtLeastTwoFinitePoints() {
        assertTrue(sparklinePoints(listOf(1.0), 10f, 10f).isEmpty())
        assertTrue(sparklinePoints(listOf(1.0, Double.NaN), 10f, 10f).isEmpty())
        assertTrue(sparklinePoints(listOf(1.0, 2.0), 0f, 10f).isEmpty())
    }

    @Test
    fun referenceLevelOnlyWithinRange() {
        val values = listOf(10.0, 20.0)
        assertEquals(25f, sparklineLevel(values, 15.0, 50f))
        assertNull(sparklineLevel(values, 25.0, 50f))
        assertNull(sparklineLevel(values, null, 50f))
    }

    @Test
    fun parsesChartAndDayChange() {
        val state = AgentJson.decodeFromString<AgentState>(
            """{"positions": [{"symbol": "MARA", "chart": [1.0, 2.0], "day_change_pct": -0.012}],
                "candidates": [{"symbol": "BTC-USD", "day_change_pct": null}]}""",
        )
        assertEquals(listOf(1.0, 2.0), state.positions.single().chart)
        assertEquals(-0.012, state.positions.single().dayChangePct!!, 1e-12)
        assertTrue(state.candidates.single().chart.isEmpty())
        assertNull(state.candidates.single().dayChangePct)
    }
}
