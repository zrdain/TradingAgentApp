package com.zdain.daytrader

import com.zdain.daytrader.data.PinnedTrustManager
import com.zdain.daytrader.data.fingerprintOf
import com.zdain.daytrader.data.normalizeFingerprint
import java.io.ByteArrayInputStream
import java.security.cert.CertificateException
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class PinnedTrustManagerTest {
    private val cert: X509Certificate = CertificateFactory.getInstance("X.509")
        .generateCertificate(ByteArrayInputStream(CERT_PEM.toByteArray())) as X509Certificate

    @Test
    fun computesSha256Fingerprint() {
        assertEquals(FINGERPRINT, fingerprintOf(cert))
    }

    @Test
    fun acceptsMatchingFingerprintInAnyFormat() {
        val colons = FINGERPRINT.chunked(2).joinToString(":").lowercase()
        PinnedTrustManager(colons).checkServerTrusted(arrayOf(cert), "RSA")
        assertEquals(FINGERPRINT, normalizeFingerprint(colons))
    }

    @Test
    fun rejectsDifferentFingerprint() {
        val other = "00" + FINGERPRINT.drop(2)
        assertThrows(CertificateException::class.java) {
            PinnedTrustManager(other).checkServerTrusted(arrayOf(cert), "RSA")
        }
    }

    @Test
    fun rejectsEmptyChain() {
        assertThrows(CertificateException::class.java) {
            PinnedTrustManager(FINGERPRINT).checkServerTrusted(emptyArray(), "RSA")
        }
    }

    private companion object {
        const val FINGERPRINT = "A04A1FE06AD7E5E7170B5A1A5683FA6182EB3744C6FB0D1893F52A624011EBD4"
        val CERT_PEM = """
-----BEGIN CERTIFICATE-----
MIIDJDCCAgygAwIBAgIUWAui7UVWcNv3HAvkODln/uImzx4wDQYJKoZIhvcNAQEL
BQAwHjEcMBoGA1UEAwwTcm9iaW5ob29kLWRheS1hZ2VudDAeFw0yNjEyMDIxOTI2
MTBaFw0yOTAzMDYxOTI2MTBaMB4xHDAaBgNVBAMME3JvYmluaG9vZC1kYXktYWdl
bnQwggEiMA0GCSqGSIb3DQEBAQUAA4IBDwAwggEKAoIBAQCbxyCawk/NAHaVJf0G
P4eEXMCRuKeUl1GQTcJHmFEJkJEcbebCalvun2SaVcMAj8SVip2aahD9tqgxMIIK
IOZHeqDMUHfIMVJTZ/3QdD8i2XIVHRkRrjWpD2j3s1hznhEZJBzgM6HLPbem8KJ2
5OddF+YDj235NmSvMlUJxleTVtZy5rIwd6NJs/AMnHQZbE1a+eOQA11viwRU1vFF
YbO1v3gmyLsuWyYS3x6GSoUhQpziRioIMzp+XRNLF5U0P6ZDM1QZ9vDcLpywKPql
qsQXck13+0XlhYaMwLwWkNlEl8/Bb9bC0uqbfhinIfkxhL6QlJfYmLj98sDsnxTK
2smnAgMBAAGjWjBYMB0GA1UdDgQWBBTPzgRec2CGKeVDhMMEloWVeh2OkDAPBgNV
HRMBAf8EBTADAQH/MCYGA1UdEQQfMB2CCWxvY2FsaG9zdIcEfwAAAYcECgACAocE
wKgB8TANBgkqhkiG9w0BAQsFAAOCAQEAWEj/dp3/lUKFf6H3NcP85czPMuI3YhvD
vSqO6e3ealT+xIaze2knw0h08T4wPHM1rot2uYNc4LdvL5gZU8DORVCo/9FlDNV+
smpd2dEpomrBOU5a+g6EtsBy6GbszaF3eWU/8fPdu98tl9+4G4wYbnkihVnwxKpJ
SQJeLW+gxO+SqQ8fuaOlUJc38TDAbkDy6FfyvWs2zvg2UXLJ5Ew4+NkNWR0cV2uy
QrIeBLbLMD5SCaU+J57k5wHyHDlHI0/r0a63T+/3EwoOA3poIAGN3hQcoPZn8W1a
fznaa1RyPmT0bvJolYUjigkmaRSToJtG2TbJQQpDGharxIw+U/99rQ==
-----END CERTIFICATE-----
""".trimIndent()
    }
}
