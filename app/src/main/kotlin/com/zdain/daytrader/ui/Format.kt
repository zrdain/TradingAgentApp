package com.zdain.daytrader.ui

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs

private val timeFmt = DateTimeFormatter.ofPattern("h:mm:ss a", Locale.US)
private val dateTimeFmt = DateTimeFormatter.ofPattern("MMM d, h:mm a", Locale.US)

fun money(value: Double?): String {
    if (value == null) return "—"
    val digits = when {
        value == 0.0 || abs(value) >= 1.0 -> 2
        abs(value) >= 0.01 -> 4
        else -> 8
    }
    return String.format(Locale.US, "%s$%,.${digits}f", if (value < 0) "-" else "", abs(value))
}

fun signedMoney(value: Double?): String {
    if (value == null) return "—"
    return (if (value >= 0) "+" else "-") + money(abs(value))
}

/** [fraction] is a ratio, e.g. 0.034 -> "3.4%". */
fun percent(fraction: Double?, signed: Boolean = false, digits: Int = 1): String {
    if (fraction == null) return "—"
    return String.format(Locale.US, if (signed) "%+.${digits}f%%" else "%.${digits}f%%", fraction * 100)
}

/** Short volume, e.g. 5_230_000.0 -> "5.23M". */
fun compactNumber(value: Double?): String {
    if (value == null || !value.isFinite()) return "—"
    val a = abs(value)
    val (scaled, suffix) = when {
        a >= 1e12 -> value / 1e12 to "T"
        a >= 1e9 -> value / 1e9 to "B"
        a >= 1e6 -> value / 1e6 to "M"
        a >= 1e3 -> value / 1e3 to "K"
        else -> value to ""
    }
    return String.format(Locale.US, if (suffix.isEmpty()) "%.0f" else "%.2f%s", scaled, suffix)
}

fun quantity(value: Double?): String {
    if (value == null) return "—"
    return if (value >= 100) String.format(Locale.US, "%,.2f", value) else String.format(Locale.US, "%.4f", value)
}

fun clockTime(epochSeconds: Double, zone: ZoneId = ZoneId.systemDefault()): String =
    timeFmt.format(Instant.ofEpochMilli((epochSeconds * 1000).toLong()).atZone(zone))

fun dateTime(epochSeconds: Double, zone: ZoneId = ZoneId.systemDefault()): String =
    dateTimeFmt.format(Instant.ofEpochMilli((epochSeconds * 1000).toLong()).atZone(zone))

fun dayOf(epochSeconds: Double, zone: ZoneId = ZoneId.systemDefault()): LocalDate =
    Instant.ofEpochMilli((epochSeconds * 1000).toLong()).atZone(zone).toLocalDate()

fun duration(seconds: Long): String {
    val s = seconds.coerceAtLeast(0)
    return when {
        s >= 3600 -> "${s / 3600}h ${s % 3600 / 60}m"
        s >= 60 -> "${s / 60}m ${s % 60}s"
        else -> "${s}s"
    }
}
