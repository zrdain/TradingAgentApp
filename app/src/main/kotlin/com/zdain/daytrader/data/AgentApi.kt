package com.zdain.daytrader.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.URLEncoder
import javax.net.ssl.SSLException
import java.util.concurrent.TimeUnit

class AgentApiException(message: String) : IOException(message)

class AgentApi(private val settings: () -> ServerSettings) {
    private var cachedClient: Pair<String, OkHttpClient>? = null

    /** Rebuilt only when the pinned fingerprint changes. */
    private fun client(fingerprint: String): OkHttpClient {
        val key = normalizeFingerprint(fingerprint)
        cachedClient?.takeIf { it.first == key }?.let { return it.second }
        val builder = OkHttpClient.Builder()
            .connectTimeout(4, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
        if (key.isNotEmpty()) {
            val trust = PinnedTrustManager(key)
            builder.sslSocketFactory(pinnedSslContext(trust).socketFactory, trust)
            // The pin identifies the server, so the (LAN IP based) hostname can't be checked.
            builder.hostnameVerifier { _, _ -> true }
        }
        return builder.build().also { cachedClient = key to it }
    }

    suspend fun state(): AgentState = get("/state")

    suspend fun history(kinds: Set<String>, limit: Int = 300, before: Long? = null): List<AgentEvent> {
        val query = buildList {
            if (kinds.isNotEmpty()) add("kind=${kinds.joinToString(",")}")
            add("limit=$limit")
            if (before != null) add("before=$before")
        }.joinToString("&")
        return get<HistoryResponse>("/history?$query").events
    }

    suspend fun start() = post("/start", "{}")

    suspend fun symbol(symbol: String): SymbolDetail =
        get("/symbol?symbol=${URLEncoder.encode(symbol, Charsets.UTF_8.name())}")

    suspend fun stop(flatten: Boolean) = post("/stop", AgentJson.encodeToString(StopRequest(flatten)))

    private suspend inline fun <reified T> get(path: String): T {
        val body = execute(request(path).get().build())
        return AgentJson.decodeFromString(body)
    }

    private suspend fun post(path: String, json: String) {
        execute(request(path).post(json.toRequestBody("application/json".toMediaType())).build())
    }

    private fun request(path: String): Request.Builder {
        val s = settings()
        if (s.url.isBlank()) throw AgentApiException("Set the server URL in Settings")
        if (!s.url.trim().startsWith("https://", ignoreCase = true)) {
            throw AgentApiException("Server URL must start with https://")
        }
        return Request.Builder()
            .url(s.url.trimEnd('/') + path)
            .header("Authorization", "Bearer ${s.token}")
    }

    private suspend fun execute(request: Request): String = withContext(Dispatchers.IO) {
        try {
            client(settings().fingerprint).newCall(request).execute().use { response ->
                val text = response.body.string()
                when {
                    response.code == 401 -> throw AgentApiException("Wrong access token")
                    response.code == 404 -> throw AgentApiException("Server is out of date: restart server.py")
                    !response.isSuccessful -> throw AgentApiException("Server replied ${response.code}: ${text.take(80)}")
                    else -> text
                }
            }
        } catch (e: AgentApiException) {
            throw e
        } catch (e: IllegalArgumentException) {
            throw AgentApiException("Invalid server URL")
        } catch (e: SSLException) {
            throw AgentApiException("Secure connection failed: check the certificate fingerprint in Settings")
        } catch (e: IOException) {
            throw AgentApiException("Can't reach server (${e.message ?: "network error"})")
        }
    }
}
