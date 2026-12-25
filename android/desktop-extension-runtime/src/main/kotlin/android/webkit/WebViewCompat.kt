@file:Suppress("unused", "UNUSED_PARAMETER")

package android.webkit

import android.content.Context
import android.net.Uri
import android.view.View
import okhttp3.Cookie
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import java.io.InputStream
import java.util.concurrent.ConcurrentHashMap

@Target(AnnotationTarget.FUNCTION)
@Retention(AnnotationRetention.RUNTIME)
annotation class JavascriptInterface

fun interface ValueCallback<T> {
    fun onReceiveValue(value: T)
}

interface WebResourceRequest {
    val url: Uri
    val isForMainFrame: Boolean
    val isRedirect: Boolean
    val method: String
    val requestHeaders: Map<String, String>
}

open class WebResourceResponse(
    var mimeType: String?,
    var encoding: String?,
    var statusCode: Int = 200,
    var reasonPhrase: String = "OK",
    var responseHeaders: Map<String, String> = emptyMap(),
    var data: InputStream? = null,
) {
    constructor(mimeType: String?, encoding: String?, data: InputStream?) :
        this(mimeType, encoding, 200, "OK", emptyMap(), data)
}

open class WebResourceError {
    open val errorCode: Int = -1
    open val description: CharSequence = ""
}

open class WebSettings {
    var javaScriptEnabled: Boolean = true
    var domStorageEnabled: Boolean = true
    var databaseEnabled: Boolean = true
    var useWideViewPort: Boolean = true
    var loadWithOverviewMode: Boolean = true
    var userAgentString: String =
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    var mediaPlaybackRequiresUserGesture: Boolean = false
    var blockNetworkImage: Boolean = false
    var blockNetworkLoads: Boolean = false
    var cacheMode: Int = -1
    var mixedContentMode: Int = 0
}

open class WebViewClient {
    open fun onPageStarted(view: WebView?, url: String?, favicon: android.graphics.Bitmap?) = Unit
    open fun onPageFinished(view: WebView?, url: String?) = Unit
    open fun shouldInterceptRequest(view: WebView?, request: WebResourceRequest?): WebResourceResponse? = null
    open fun shouldInterceptRequest(view: WebView?, url: String?): WebResourceResponse? = null
    open fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean = false
    open fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean = false
    open fun onReceivedError(view: WebView?, request: WebResourceRequest?, error: WebResourceError?) = Unit
}

open class WebView(context: Context = Context()) : View(context) {
    val settings: WebSettings = WebSettings()
    var webViewClient: WebViewClient = WebViewClient()
    private var currentUrl: String? = null

    open fun getUrl(): String? = currentUrl
    open fun loadUrl(url: String) {
        currentUrl = url
        webViewClient.onPageFinished(this, url)
    }
    open fun loadUrl(url: String, additionalHttpHeaders: Map<String, String>) = loadUrl(url)
    open fun loadData(data: String, mimeType: String?, encoding: String?) {
        webViewClient.onPageFinished(this, currentUrl ?: "about:blank")
    }
    open fun loadDataWithBaseURL(baseUrl: String?, data: String, mimeType: String?, encoding: String?, historyUrl: String?) {
        currentUrl = baseUrl
        webViewClient.onPageFinished(this, baseUrl)
    }
    open fun evaluateJavascript(script: String, resultCallback: ValueCallback<String>?) {
        val out = runCatching {
            app.cash.quickjs.QuickJs.create().use { qjs -> qjs.evaluate(script)?.toString() ?: "null" }
        }.getOrElse { "null" }
        resultCallback?.onReceiveValue(out)
    }
    open fun addJavascriptInterface(obj: Any, name: String) = Unit
    open fun stopLoading() = Unit
    open fun clearCache(includeDiskFiles: Boolean) = Unit
    open fun clearHistory() = Unit
    open fun destroy() = Unit
}

open class CookieManager private constructor() {
    private val store = ConcurrentHashMap<String, ConcurrentHashMap<String, Cookie>>()

    open fun setAcceptCookie(accept: Boolean) = Unit
    open fun setAcceptThirdPartyCookies(webview: WebView?, accept: Boolean) = Unit
    open fun flush() = Unit

    open fun setCookie(url: String, value: String) {
        val httpUrl = normalizeUrl(url) ?: return
        val cookie = Cookie.parse(httpUrl, value) ?: return
        val domainKey = cookie.domain.lowercase()
        val bucket = store.computeIfAbsent(domainKey) { ConcurrentHashMap() }
        if (cookie.expiresAt < System.currentTimeMillis()) {
            bucket.remove(cookie.name)
        } else {
            bucket[cookie.name] = cookie
        }
    }

    open fun getCookie(url: String): String {
        val httpUrl = normalizeUrl(url) ?: return ""
        val now = System.currentTimeMillis()
        val matched = ArrayList<Cookie>()
        for (bucket in store.values) {
            for (cookie in bucket.values) {
                if (cookie.expiresAt < now) continue
                if (cookie.matches(httpUrl)) matched.add(cookie)
            }
        }
        return matched.joinToString("; ") { "${it.name}=${it.value}" }
    }

    internal fun getCookieList(httpUrl: okhttp3.HttpUrl): List<Cookie> {
        val now = System.currentTimeMillis()
        val matched = ArrayList<Cookie>()
        for (bucket in store.values) {
            for (cookie in bucket.values) {
                if (cookie.expiresAt < now) continue
                if (cookie.matches(httpUrl)) matched.add(cookie)
            }
        }
        return matched
    }

    internal fun saveCookies(httpUrl: okhttp3.HttpUrl, cookies: List<Cookie>) {
        val now = System.currentTimeMillis()
        for (cookie in cookies) {
            val domainKey = cookie.domain.lowercase()
            val bucket = store.computeIfAbsent(domainKey) { ConcurrentHashMap() }
            if (cookie.expiresAt < now) {
                bucket.remove(cookie.name)
            } else {
                bucket[cookie.name] = cookie
            }
        }
    }

    internal fun removeForHost(host: String): Int {
        val target = host.trim().lowercase().removePrefix(".")
        if (target.isEmpty()) return 0
        var removed = 0
        val keys = store.keys.filter { k ->
            val clean = k.removePrefix(".")
            clean == target || clean.endsWith(".$target") || target.endsWith(".$clean")
        }
        for (k in keys) {
            removed += store.remove(k)?.size ?: 0
        }
        return removed
    }

    open fun removeAllCookies(callback: ValueCallback<Boolean>?) {
        store.clear()
        callback?.onReceiveValue(true)
    }

    private fun normalizeUrl(raw: String): okhttp3.HttpUrl? {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return null
        val withScheme = if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) trimmed else "https://$trimmed/"
        return withScheme.toHttpUrlOrNull()
    }

    companion object {
        private val instance = CookieManager()
        @JvmStatic fun getInstance(): CookieManager = instance
    }
}
