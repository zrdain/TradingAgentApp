package com.zdain.daytrader.data

import android.content.Context
import java.net.URI
import java.net.URISyntaxException

data class ServerSettings(
    val url: String = DEFAULT_URL,
    val token: String = "",
    /** SHA-256 of the server certificate; required for the server's self-signed certificate. */
    val fingerprint: String = "",
) {
    companion object {
        const val DEFAULT_URL = "https://192.168.1.241:8787"
    }
}

private const val LEGACY_PORT = 9090
private const val SERVER_PORT = 8787

/** Rewrites a saved URL that still targets the old server port to the current one; other URLs are unchanged. */
internal fun migrateLegacyPort(url: String): String {
    val uri = try {
        URI(url.trim())
    } catch (e: URISyntaxException) {
        return url
    }
    if (uri.port != LEGACY_PORT || uri.host == null) return url
    return try {
        URI(uri.scheme, uri.userInfo, uri.host, SERVER_PORT, uri.path, uri.query, uri.fragment).toString()
    } catch (e: URISyntaxException) {
        url
    }
}

class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("server", Context.MODE_PRIVATE)

    fun load(): ServerSettings {
        val stored = prefs.getString("url", null)
        val url = stored?.let(::migrateLegacyPort) ?: ServerSettings.DEFAULT_URL
        if (stored != null && url != stored) prefs.edit().putString("url", url).apply()
        return ServerSettings(
            url = url,
            token = prefs.getString("token", "").orEmpty(),
            fingerprint = prefs.getString("fingerprint", "").orEmpty(),
        )
    }

    fun save(settings: ServerSettings) {
        prefs.edit().putString("url", settings.url.trim()).putString("token", settings.token.trim())
            .putString("fingerprint", settings.fingerprint.trim()).apply()
    }
}
