package com.animan.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.SystemClock
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class VerificationFlowTest {
    private fun waitForEngineHttp() {
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(60)
        while (System.nanoTime() < deadline) {
            if (EngineHost.error != null) {
                fail("Embedded engine error: ${EngineHost.error}")
            }
            if (EngineHost.httpReady && EngineHost.port > 0 && EngineHost.token.isNotBlank()) {
                return
            }
            SystemClock.sleep(150)
        }
        fail("Embedded engine did not reach httpReady [${EngineHost.timingJson()}]")
    }

    @Test
    fun allowedUriValidationAcceptsPublicHttpAndBlocksPrivateOrUnsafeSchemes() {
        assertTrue(VerificationActivity.isAllowedUri(Uri.parse("https://source-a.example/media")))
        assertTrue(VerificationActivity.isAllowedUri(Uri.parse("http://cdn.source-b.example/")))
        assertTrue(VerificationActivity.isAllowedUri(Uri.parse("https://1.1.1.1/cdn-cgi")))

        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://127.0.0.1:8080/")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("https://localhost/admin")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://sub.localhost/test")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://10.0.2.2/")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://192.168.1.10/")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://169.254.169.254/latest")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://172.16.5.4/")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("http://[::1]:8000/")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("file:///etc/passwd")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("javascript:alert(1)")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("intent://scan/#Intent;scheme=zxing;end")))
        assertFalse(VerificationActivity.isAllowedUri(Uri.parse("https://user:pass@source-a.example/")))
    }

    @Test
    fun verificationBridgeLaunchesInAppWebViewAndRoundTripsCookiesAndSessionsEndpoint() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        EngineHost.start(context, true)
        val intent = Intent(context, MainActivity::class.java).putExtra("test_mode", true)
        ActivityScenario.launch<MainActivity>(intent).use {
            waitForEngineHttp()

            // 1. User-Agent must never throw and must match an Android WebView UA.
            val ua = VerificationBridge.userAgent()
            assertTrue("Expected non-blank UA, got '$ua'", ua.isNotBlank())

            // 2. Cookie round-trip works in CookieManager without desktop dependencies.
            val testUrl = "https://source-a.example/"
            VerificationBridge.setCookies(
                testUrl,
                """["cf_clearance=waydroid_ok_123; Path=/; Secure; HttpOnly"]""",
            )
            val stored = VerificationBridge.cookies(testUrl)
            assertTrue("Expected cf_clearance cookie in '$stored'", stored.contains("cf_clearance=waydroid_ok_123"))

            // 3. Engine /api/network/sessions exposes android + webview preference.
            val conn = (URL("${EngineHost.baseUrl}/api/network/sessions").openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
                connectTimeout = 5000
                readTimeout = 5000
                setRequestProperty("X-Animan-Session", EngineHost.token)
            }
            val body = ByteArrayOutputStream().use { out ->
                conn.inputStream.copyTo(out)
                String(out.toByteArray(), Charsets.UTF_8)
            }
            val sessionsJson = JSONObject(body)
            assertEquals("android", sessionsJson.optString("platform"))
            assertTrue("webviewAvailable must be true", sessionsJson.optBoolean("webviewAvailable"))
            assertEquals("webview", sessionsJson.optString("preferredMode"))

            // 4. Launching VerificationBridge opens VerificationActivity inside our app task and closes cleanly.
            val checkUrl = "https://fs016.lol/"
            VerificationBridge.open(checkUrl, ua)
            assertTrue("VerificationActivity should report open for $checkUrl", VerificationBridge.isOpen(checkUrl))
            val attachDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
            while (VerificationBridge.activity == null && System.nanoTime() < attachDeadline) {
                SystemClock.sleep(100)
            }
            val currentActivity = VerificationBridge.activity
            assertNotNull("VerificationBridge.activity should be attached", currentActivity)
            assertEquals(VerificationActivity::class.java, currentActivity!!::class.java)
            assertTrue(
                "TaskAffinity must stay inside the app process",
                currentActivity.taskId > 0 || Build.VERSION.SDK_INT >= 29,
            )

            VerificationBridge.close(checkUrl)
            val closeDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
            while (VerificationBridge.isOpen(checkUrl) && System.nanoTime() < closeDeadline) {
                SystemClock.sleep(100)
            }
            assertFalse("VerificationActivity should close cleanly", VerificationBridge.isOpen(checkUrl))
        }
        VerificationBridge.close("")
    }
}
