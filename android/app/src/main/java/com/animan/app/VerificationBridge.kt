package com.animan.app

import android.content.Intent
import android.os.Looper
import android.webkit.CookieManager
import android.webkit.WebSettings
import org.json.JSONArray
import java.net.URI
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

object VerificationBridge {
    const val EXTRA_AUTO_CLOSE = "auto_close"
    const val EXTRA_REQUIRES_AUTH = "requires_auth"
    const val EXTRA_AUTH_COOKIES = "auth_cookies"

    private const val LAUNCH_TIMEOUT_SECONDS = 10L
    @Volatile private var cachedUserAgent: String? = null

    private fun <T> runOnMainSync(timeoutError: String, block: () -> T): T {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            return block()
        }
        val ready = CountDownLatch(1)
        val result = AtomicReference<T?>(null)
        val failure = AtomicReference<Throwable?>(null)
        EngineHost.main.post {
            try {
                result.set(block())
            } catch (err: Throwable) {
                failure.set(err)
            } finally {
                ready.countDown()
            }
        }
        check(ready.await(LAUNCH_TIMEOUT_SECONDS, TimeUnit.SECONDS)) { timeoutError }
        failure.get()?.let { throw it }
        @Suppress("UNCHECKED_CAST")
        return result.get() as T
    }

    @JvmStatic fun userAgent(): String {
        cachedUserAgent?.let { return it }
        return try {
            val resolved = runOnMainSync("WebView did not provide its user agent") {
                val raw = WebSettings.getDefaultUserAgent(EngineHost.context)
                raw.replace("; wv)", ")").replace("Version/4.0 ", "")
            }
            if (resolved.isNotBlank() && resolved.contains("Android", ignoreCase = true)) {
                val mobileUa = if (resolved.contains("Mobile", ignoreCase = true)) {
                    resolved
                } else {
                    resolved.replace("Safari/", "Mobile Safari/")
                }
                cachedUserAgent = mobileUa
                mobileUa
            } else {
                fallbackUserAgent()
            }
        } catch (err: Throwable) {
            android.util.Log.w("VerificationBridge", "Falling back to default Android UA", err)
            fallbackUserAgent()
        }
    }

    private fun fallbackUserAgent(): String {
        val release = android.os.Build.VERSION.RELEASE ?: "10"
        return "Mozilla/5.0 (Linux; Android $release; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    }

    @Volatile var activity: VerificationActivity? = null
    @Volatile private var openedUrl: String? = null
    private val currentUrlRef = AtomicReference("")

    @JvmStatic fun updateCurrentUrl(url: String) {
        if (url.isNotBlank()) currentUrlRef.set(url)
    }

    @JvmStatic fun open(url: String, userAgent: String) {
        open(url, userAgent, true, false, "")
    }

    @JvmStatic fun open(url: String, userAgent: String, autoClose: Boolean) {
        open(url, userAgent, autoClose, false, "")
    }

    @JvmStatic fun open(
        url: String,
        userAgent: String,
        autoClose: Boolean,
        requiresAuth: Boolean,
        authCookiesCsv: String,
    ) {
        openedUrl = url
        currentUrlRef.set(url)
        EngineHost.main.post {
            try {
                val foreground = EngineHost.foregroundActivity()
                val intent = Intent(foreground ?: EngineHost.context, VerificationActivity::class.java)
                    .putExtra("url", url)
                    .putExtra("user_agent", userAgent)
                    .putExtra(EXTRA_AUTO_CLOSE, autoClose)
                    .putExtra(EXTRA_REQUIRES_AUTH, requiresAuth)
                    .putExtra(EXTRA_AUTH_COOKIES, authCookiesCsv)
                if (foreground != null) {
                    foreground.startActivity(intent)
                } else {
                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    EngineHost.context.startActivity(intent)
                }
            } catch (err: Exception) {
                android.util.Log.e("VerificationBridge", "Failed to open VerificationActivity for $url", err)
                didClose(url)
            }
        }
    }

    @JvmStatic fun isOpen(url: String): Boolean = openedUrl == url

    fun didClose(url: String) {
        if (openedUrl == url) openedUrl = null
    }

    private fun apexDomain(targetUrl: String): String? =
        try {
            val host = URI(targetUrl).host?.lowercase() ?: ""
            val labels = host.split(".").filter { it.isNotBlank() }
            if (labels.size >= 2) labels.takeLast(2).joinToString(".") else null
        } catch (_: Exception) {
            null
        }

    private fun sameApex(urlA: String, urlB: String): Boolean {
        val apexA = apexDomain(urlA) ?: return false
        val apexB = apexDomain(urlB) ?: return false
        return apexA == apexB
    }

    @JvmStatic fun cookies(url: String): String {
        val current = currentUrlRef.get()
        return runOnMainSync("CookieManager did not respond") {
            val manager = CookieManager.getInstance()
            val urls = linkedSetOf<String>()
            val apex = apexDomain(url)
            if (apex != null) {
                urls.add("https://$apex/")
                urls.add("https://www.$apex/")
                urls.add("https://m.$apex/")
            }
            if (current.isNotBlank() && sameApex(url, current)) urls.add(current)
            urls.add(url)
            val merged = LinkedHashMap<String, String>()
            for (candidate in urls) {
                val raw = manager.getCookie(candidate) ?: continue
                for (segment in raw.split(";")) {
                    val trimmed = segment.trim()
                    if (trimmed.isEmpty()) continue
                    val name = trimmed.substringBefore("=").trim()
                    if (name.isNotEmpty()) merged[name] = trimmed
                }
            }
            merged.values.joinToString("; ")
        }
    }

    /** Applied before source navigation; callbacks finish before Python continues. */
    @JvmStatic fun setCookies(url: String, headersJson: String) {
        val ready = CountDownLatch(1)
        val failure = AtomicReference<Exception?>(null)
        EngineHost.main.post {
            try {
                val headers = JSONArray(headersJson)
                val manager = CookieManager.getInstance()
                manager.setAcceptCookie(true)
                var remaining = headers.length()
                if (remaining == 0) ready.countDown()
                for (index in 0 until headers.length()) {
                    val header = headers.getString(index)
                    manager.setCookie(url, header) { accepted ->
                        if (!accepted) {
                            android.util.Log.w("VerificationBridge", "WebView skipped unsupported cookie on $url")
                        }
                        remaining -= 1
                        if (remaining == 0) {
                            manager.flush()
                            ready.countDown()
                        }
                    }
                }
            } catch (error: Exception) {
                failure.set(error)
                ready.countDown()
            }
        }
        check(ready.await(5, TimeUnit.SECONDS)) { "CookieManager did not finish updating cookies" }
        failure.get()?.let { throw it }
    }

    @JvmStatic fun close(url: String) {
        runOnMainSync("Verification browser did not stop") {
            activity?.let {
                if (it.verificationUrl == url) {
                    it.shutdownBrowser()
                    it.finish()
                }
            }
            didClose(url)
        }
    }
}
