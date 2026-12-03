package com.zdain.daytrader.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * Maps prices to canvas coordinates (x left→right, y top = highest price).
 * Non-finite values are skipped; a flat series is drawn through the vertical middle.
 */
fun sparklinePoints(values: List<Double>, width: Float, height: Float): List<Offset> {
    val clean = values.filter { it.isFinite() }
    if (clean.size < 2 || width <= 0f || height <= 0f) return emptyList()
    val min = clean.min()
    val span = clean.max() - min
    val stepX = width / (clean.size - 1)
    return clean.mapIndexed { i, v ->
        val y = if (span > 0) height - ((v - min) / span * height).toFloat() else height / 2f
        Offset(i * stepX, y)
    }
}

/** Y position of [value] on the same scale as [sparklinePoints], or null if it is outside the chart's range. */
fun sparklineLevel(values: List<Double>, value: Double?, height: Float): Float? {
    val clean = values.filter { it.isFinite() }
    if (value == null || !value.isFinite() || clean.size < 2) return null
    val min = clean.min()
    val span = clean.max() - min
    if (span <= 0 || value < min || value > clean.max()) return null
    return height - ((value - min) / span * height).toFloat()
}

/** Small price-history chart; [reference] (e.g. entry or buy price) is drawn dashed when within range. */
@Composable
fun Sparkline(
    values: List<Double>,
    color: Color,
    modifier: Modifier = Modifier,
    reference: Double? = null,
    referenceColor: Color = Palette.Muted,
    height: Dp = 44.dp,
) {
    Canvas(modifier.fillMaxWidth().height(height)) {
        val stroke = 2.dp.toPx()
        // Inset vertically so the stroke isn't clipped at the extremes.
        val chartHeight = size.height - stroke
        val points = sparklinePoints(values, size.width, chartHeight).map { it.copy(y = it.y + stroke / 2) }
        if (points.isEmpty()) return@Canvas

        sparklineLevel(values, reference, chartHeight)?.let { y ->
            drawLine(
                color = referenceColor.copy(alpha = 0.7f),
                start = Offset(0f, y + stroke / 2),
                end = Offset(size.width, y + stroke / 2),
                strokeWidth = 1.dp.toPx(),
                pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())),
            )
        }

        val line = Path().apply {
            moveTo(points.first().x, points.first().y)
            points.drop(1).forEach { lineTo(it.x, it.y) }
        }
        val fill = Path().apply {
            addPath(line)
            lineTo(points.last().x, size.height)
            lineTo(points.first().x, size.height)
            close()
        }
        drawPath(fill, Brush.verticalGradient(listOf(color.copy(alpha = 0.25f), Color.Transparent)))
        drawPath(line, color, style = Stroke(width = stroke, cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawCircle(color, radius = stroke * 1.5f, center = points.last())
    }
}
