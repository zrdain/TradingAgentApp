package com.zdain.daytrader.data

import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

fun normalizeFingerprint(value: String): String =
    value.filter { it.isLetterOrDigit() }.uppercase()

fun fingerprintOf(cert: X509Certificate): String =
    MessageDigest.getInstance("SHA-256").digest(cert.encoded).joinToString("") { "%02X".format(it) }

/** Trusts exactly one server certificate, identified by its SHA-256 fingerprint. */
class PinnedTrustManager(pinned: String) : X509TrustManager {
    private val expected = normalizeFingerprint(pinned).toByteArray()

    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val leaf = chain?.firstOrNull() ?: throw CertificateException("No server certificate")
        val actual = fingerprintOf(leaf).toByteArray()
        if (!MessageDigest.isEqual(expected, actual)) {
            throw CertificateException("Server certificate does not match the pinned fingerprint")
        }
    }

    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("Client certificates are not supported")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

fun pinnedSslContext(trustManager: PinnedTrustManager): SSLContext =
    SSLContext.getInstance("TLS").apply { init(null, arrayOf(trustManager), null) }
