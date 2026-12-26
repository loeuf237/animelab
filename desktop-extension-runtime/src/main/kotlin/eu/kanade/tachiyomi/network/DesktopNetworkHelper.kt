package eu.kanade.tachiyomi.network

import android.content.Context
import android.webkit.CookieManager
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response
import java.io.IOException
import java.net.InetAddress
import java.util.concurrent.TimeUnit

class SourceGatewayException(val code: String, val target: String) : IOException(code)

class DesktopCookieJar : CookieJar {
    private val manager = CookieManager.getInstance()

    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        if (cookies.isNotEmpty()) {
            manager.saveCookies(url, cookies)
        }
    }

    override fun loadForRequest(url: HttpUrl): List<Cookie> = manager.getCookieList(url)

    fun remove(url: HttpUrl): Int = manager.removeForHost(url.host)

    fun removeAll() {
        manager.removeAllCookies(null)
    }
}

/**
 * Desktop OkHttp NetworkHelper mirroring the Android extension-runtime contract.
 * Enforces basic SSRF protection against private/link-local hosts (while permitting
 * extension-owned loopback HttpServer ports >= 1024) and surfaces Cloudflare challenges
 * as `SourceGatewayException("verification_required", url)` so AnimeLab's WebView can solve them.
 */
class NetworkHelper(context: Context) {
    val cookieJar = DesktopCookieJar()

    private val defaultUserAgent =
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

    private val safetyAndCfInterceptor = Interceptor { chain ->
        val incoming = chain.request()
        val url = incoming.url
        enforceSafeTarget(url)

        val builder = incoming.newBuilder()
        if (incoming.header("User-Agent") == null) {
            builder.header("User-Agent", defaultUserAgent)
        }
        val response = chain.proceed(builder.build())
        detectCloudflareChallenge(response)
        response
    }

    val client: OkHttpClient = OkHttpClient.Builder()
        .cookieJar(cookieJar)
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .callTimeout(45, TimeUnit.SECONDS)
        .followRedirects(true)
        .followSslRedirects(true)
        .addInterceptor(safetyAndCfInterceptor)
        .build()

    val cloudflareClient: OkHttpClient get() = client

    fun defaultUserAgentProvider(): String = defaultUserAgent

    private fun enforceSafeTarget(url: HttpUrl) {
        val host = url.host.lowercase()
        // Allow extension-owned local NanoHTTPD HttpServer on ephemeral loopback ports
        if ((host == "127.0.0.1" || host == "localhost") && url.port >= 1024) {
            return
        }
        val addrs = runCatching { InetAddress.getAllByName(host) }.getOrNull() ?: return
        for (addr in addrs) {
            if (addr.isLoopbackAddress || addr.isLinkLocalAddress || addr.isSiteLocalAddress || addr.isAnyLocalAddress) {
                throw SourceGatewayException("source_network_error", url.toString())
            }
        }
    }

    private fun detectCloudflareChallenge(response: Response) {
        if (response.code !in setOf(403, 503)) return
        val server = response.header("Server").orEmpty().lowercase()
        val cfMitigated = response.header("cf-mitigated").orEmpty().lowercase()
        if (cfMitigated == "challenge") {
            response.close()
            throw SourceGatewayException("verification_required", response.request.url.toString())
        }
        if ("cloudflare" in server) {
            val preview = runCatching { response.peekBody(4096).string() }.getOrDefault("")
            val low = preview.lowercase()
            if ("just a moment" in low || "cf-browser-verification" in low || "challenge-platform" in low || "_cf_chl_" in low) {
                response.close()
                throw SourceGatewayException("verification_required", response.request.url.toString())
            }
        }
    }
}
