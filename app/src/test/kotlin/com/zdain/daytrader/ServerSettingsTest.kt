package com.zdain.daytrader

import com.zdain.daytrader.data.ServerSettings
import com.zdain.daytrader.data.migrateLegacyPort
import org.junit.Assert.assertEquals
import org.junit.Test

class ServerSettingsTest {
    @Test
    fun usesDefaultServerUrl() {
        assertEquals("https://192.168.1.241:8787", ServerSettings().url)
    }

    @Test
    fun retainsConfiguredServerUrl() {
        val url = "https://example.com:9090"
        assertEquals(url, ServerSettings(url = url).url)
    }

    @Test
    fun migratesLegacyPort() {
        assertEquals("https://192.168.1.241:8787", migrateLegacyPort("https://192.168.1.241:9090"))
        assertEquals("https://10.0.2.2:8787/", migrateLegacyPort("https://10.0.2.2:9090/"))
    }

    @Test
    fun leavesOtherUrlsUnchanged() {
        listOf("https://192.168.1.241:8787", "https://example.com", "https://10.0.0.5:9443", "not a url", "")
            .forEach { assertEquals(it, migrateLegacyPort(it)) }
    }
}
