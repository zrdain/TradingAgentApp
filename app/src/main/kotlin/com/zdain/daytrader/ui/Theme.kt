package com.zdain.daytrader.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

object Palette {
    val Gain = Color(0xFF2ECC71)
    val Loss = Color(0xFFFF5C5C)
    val Info = Color(0xFF5AA9FF)
    val Warn = Color(0xFFFFB84D)
    val Muted = Color(0xFF8A93A3)
}

private val Dark = darkColorScheme(
    primary = Palette.Gain,
    onPrimary = Color(0xFF06210F),
    background = Color(0xFF0E1116),
    onBackground = Color(0xFFE8ECF2),
    surface = Color(0xFF161B22),
    onSurface = Color(0xFFE8ECF2),
    surfaceVariant = Color(0xFF1F2630),
    onSurfaceVariant = Palette.Muted,
    error = Palette.Loss,
    outline = Color(0xFF2B3340),
)

@Composable
fun DayTraderTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = Dark, content = content)
}

fun pnlColor(value: Double?): Color = when {
    value == null || value == 0.0 -> Palette.Muted
    value > 0 -> Palette.Gain
    else -> Palette.Loss
}
