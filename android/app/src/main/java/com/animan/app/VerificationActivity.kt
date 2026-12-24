package com.animan.app

import android.annotation.SuppressLint
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.os.Message
import android.text.TextUtils
import android.util.TypedValue
import android.view.ContextThemeWrapper
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import java.net.InetAddress
import java.net.URI
import java.util.Locale
import kotlin.math.roundToInt

/**
 * Lightweight Anikku-style in-app WebView for browsing extension websites and solving
 * source verification challenges. Source pages never receive a JavaScript bridge or
 * the engine's session token.
 */
class VerificationActivity : AppCompatActivity() {
    var verificationUrl = ""
        private set
    private lateinit var browser: WebView
    private lateinit var backBtn: TextView
    private lateinit var forwardBtn: TextView
    private lateinit var overflowBtn: TextView
    private lateinit var titleView: TextView
    private lateinit var urlView: TextView
    private lateinit var progressBar: ProgressBar
    private var browserStopped = false
    private var autoCloseEnabled = true
    private var targetHost = ""
    private var currentUrl = ""
    private var initialCookies: Map<String, String> = emptyMap()
    private var pendingAutoClose: Runnable? = null

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).roundToInt()

    private fun isFrenchLocale(): Boolean =
        Locale.getDefault().language.lowercase(Locale.ROOT).startsWith("fr")

    companion object {
        private const val MENU_RELOAD = 1
        private const val MENU_SHARE = 2
        private const val MENU_OPEN_BROWSER = 3
        private const val MENU_CLEAR_COOKIES = 4

        internal fun isAllowedUri(uri: Uri?): Boolean {
            if (uri == null) return false
            val scheme = uri.scheme?.lowercase() ?: return false
            if (scheme != "https" && scheme != "http") return false
            if (uri.userInfo != null) return false
            val rawHost = uri.host?.lowercase()?.trim() ?: return false
            val host = rawHost.removePrefix("[").removeSuffix("]").substringBefore('%')
            if (host.isEmpty()) return false
            if (host == "localhost" || host.endsWith(".localhost") || host.endsWith(".local")) return false
            if (host == "0.0.0.0" || host == "::" || host == "::1") return false
            if (
                host.startsWith("127.") ||
                host.startsWith("10.") ||
                host.startsWith("192.168.") ||
                host.startsWith("169.254.")
            ) {
                return false
            }
            if (host.startsWith("172.")) {
                val second = host.removePrefix("172.").substringBefore('.').toIntOrNull()
                if (second != null && second in 16..31) return false
            }
            val isNumericIpv4 = host.all { it.isDigit() || it == '.' }
            val isIpv6Literal = host.contains(':')
            if (isIpv6Literal && (host.startsWith("fc") || host.startsWith("fd") || host.startsWith("fe80"))) {
                return false
            }
            if (isNumericIpv4 || isIpv6Literal) {
                return try {
                    val addr = InetAddress.getByName(host)
                    !(addr.isAnyLocalAddress ||
                        addr.isLoopbackAddress ||
                        addr.isSiteLocalAddress ||
                        addr.isLinkLocalAddress ||
                        addr.isMulticastAddress)
                } catch (_: Exception) {
                    false
                }
            }
            return true
        }
    }

    private fun sameOrSubdomain(candidateUrl: String?): Boolean {
        val candidateHost = try {
            Uri.parse(candidateUrl ?: "").host?.lowercase() ?: ""
        } catch (_: Exception) {
            ""
        }
        if (candidateHost.isEmpty() || targetHost.isEmpty()) return false
        val baseApex = targetHost.split(".").takeLast(2).joinToString(".")
        return candidateHost == targetHost || candidateHost.endsWith(".$baseApex") || candidateHost == baseApex
    }

    private fun parseCookies(raw: String): Map<String, String> {
        if (raw.isBlank()) return emptyMap()
        val out = LinkedHashMap<String, String>()
        for (part in raw.split(";")) {
            val trimmed = part.trim()
            val eq = trimmed.indexOf('=')
            if (eq > 0) {
                out[trimmed.substring(0, eq).trim()] = trimmed.substring(eq + 1).trim()
            }
        }
        return out
    }

    private fun isChallengeTitle(title: String): Boolean {
        val low = title.trim().lowercase()
        if (low.isEmpty()) return true
        return listOf(
            "just a moment",
            "attention required",
            "checking your browser",
            "ddos-guard",
            "un instant",
            "vérification",
            "cloudflare",
            "please wait",
            "access denied",
            "one more step",
        ).any { it in low }
    }

    private fun toolbarIcon(label: String, desc: String, widthDp: Int = 40, onClick: () -> Unit): TextView =
        TextView(this).apply {
            text = label
            contentDescription = desc
            setTextColor(Color.parseColor("#E6E1E5"))
            textSize = 20f
            gravity = Gravity.CENTER
            minWidth = dp(widthDp)
            minHeight = dp(48)
            val ripple = TypedValue()
            if (theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, ripple, true)) {
                setBackgroundResource(ripple.resourceId)
            }
            setPadding(dp(6), dp(6), dp(6), dp(6))
            setOnClickListener { onClick() }
        }

    private fun updateNavButtons() {
        val canBack = ::browser.isInitialized && !browserStopped && browser.canGoBack()
        val canForward = ::browser.isInitialized && !browserStopped && browser.canGoForward()
        backBtn.alpha = if (canBack) 1.0f else 0.32f
        backBtn.isEnabled = canBack
        forwardBtn.alpha = if (canForward) 1.0f else 0.32f
        forwardBtn.isEnabled = canForward
    }

    private fun activeUrl(): String {
        val fromWeb = if (::browser.isInitialized && !browserStopped) browser.url.orEmpty() else ""
        return when {
            fromWeb.startsWith("http://") || fromWeb.startsWith("https://") -> fromWeb
            currentUrl.isNotBlank() -> currentUrl
            else -> verificationUrl
        }
    }

    private fun shareCurrentUrl() {
        val url = activeUrl()
        if (url.isBlank()) return
        val shareIntent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, url)
            val title = titleView.text?.toString()?.trim().orEmpty()
            if (title.isNotEmpty()) putExtra(Intent.EXTRA_SUBJECT, title)
        }
        try {
            startActivity(Intent.createChooser(shareIntent, if (isFrenchLocale()) "Partager" else "Share"))
        } catch (_: Exception) {
        }
    }

    private fun openCurrentInExternalBrowser() {
        val url = activeUrl()
        val uri = try { Uri.parse(url) } catch (_: Exception) { null } ?: return
        if (!isAllowedUri(uri)) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: Exception) {
        }
    }

    private fun clearCurrentSiteCookies() {
        val url = activeUrl()
        val manager = CookieManager.getInstance()
        val targets = linkedSetOf<String>()
        if (url.isNotBlank()) targets.add(url)
        if (verificationUrl.isNotBlank()) targets.add(verificationUrl)
        try {
            val host = Uri.parse(url).host?.lowercase().orEmpty()
            if (host.isNotBlank()) {
                targets.add("https://$host/")
                val apex = host.split(".").takeLast(2).joinToString(".")
                if (apex.contains(".")) targets.add("https://$apex/")
            }
        } catch (_: Exception) {
        }
        for (target in targets) {
            val raw = manager.getCookie(target) ?: continue
            val host = try { Uri.parse(target).host.orEmpty() } catch (_: Exception) { "" }
            for (part in raw.split(";")) {
                val name = part.substringBefore("=").trim()
                if (name.isEmpty()) continue
                manager.setCookie(target, "$name=; Max-Age=0; Path=/")
                if (host.isNotBlank()) {
                    manager.setCookie(target, "$name=; Max-Age=0; Path=/; Domain=$host")
                    manager.setCookie(target, "$name=; Max-Age=0; Path=/; Domain=.$host")
                }
            }
        }
        manager.flush()
        Toast.makeText(
            this,
            if (isFrenchLocale()) "Cookies effacés" else "Cookies cleared",
            Toast.LENGTH_SHORT,
        ).show()
        if (::browser.isInitialized && !browserStopped) {
            browser.reload()
        }
    }

    private fun showOverflowMenu(anchor: View) {
        val fr = isFrenchLocale()
        val themedContext = ContextThemeWrapper(this, androidx.appcompat.R.style.Theme_AppCompat_DayNight)
        val menu = PopupMenu(themedContext, anchor, Gravity.END)
        menu.menu.add(0, MENU_RELOAD, 0, if (fr) "Actualiser" else "Refresh")
        menu.menu.add(0, MENU_SHARE, 1, if (fr) "Partager" else "Share")
        menu.menu.add(0, MENU_OPEN_BROWSER, 2, if (fr) "Ouvrir dans le navigateur" else "Open in browser")
        menu.menu.add(0, MENU_CLEAR_COOKIES, 3, if (fr) "Effacer les cookies" else "Clear cookies")
        menu.setOnMenuItemClickListener { item ->
            when (item.itemId) {
                MENU_RELOAD -> {
                    if (::browser.isInitialized && !browserStopped) browser.reload()
                    true
                }
                MENU_SHARE -> {
                    shareCurrentUrl()
                    true
                }
                MENU_OPEN_BROWSER -> {
                    openCurrentInExternalBrowser()
                    true
                }
                MENU_CLEAR_COOKIES -> {
                    clearCurrentSiteCookies()
                    true
                }
                else -> false
            }
        }
        menu.show()
    }

    private fun finishAfterVerification() {
        if (!browserStopped && !isFinishing && !isDestroyed) {
            CookieManager.getInstance().flush()
            shutdownBrowser()
            finish()
        }
    }

    private fun scheduleAutoCloseCheck(url: String?, title: String?) {
        pendingAutoClose?.let {
            if (::browser.isInitialized) browser.removeCallbacks(it)
        }
        pendingAutoClose = null
        if (!autoCloseEnabled || browserStopped || !sameOrSubdomain(url)) return
        val cleanTitle = (title ?: "").trim()
        if (isChallengeTitle(cleanTitle)) return

        val current = parseCookies(VerificationBridge.cookies(verificationUrl))
        val clearanceNames = setOf("cf_clearance", "ddg_clearance", "__ddg2_", "sucuri_cloudproxy")
        val hasClearance = current.keys.any { it in clearanceNames }
        val changed = current != initialCookies && current.isNotEmpty()

        if (hasClearance || changed) {
            val task = Runnable {
                if (!browserStopped && !isFinishing && !isDestroyed) {
                    val stillTitle = (browser.title ?: "").trim()
                    if (!isChallengeTitle(stillTitle)) {
                        finishAfterVerification()
                    }
                }
            }
            pendingAutoClose = task
            browser.postDelayed(task, 1500L)
            return
        }

        // Site may already pass cleanly in WebView with no challenge shown and no new cookies.
        val probeScript = """
            (function() {
              try {
                if (document.readyState !== 'complete') return false;
                var blocker = document.querySelector(
                  '[id*="cf-chl"], .cf-turnstile, iframe[src*="challenges.cloudflare.com"], iframe[src*="hcaptcha.com"], iframe[src*="recaptcha"], input[type="password"]'
                );
                if (blocker) return false;
                var text = (document.body && document.body.innerText ? document.body.innerText : '').trim();
                return text.length > 40;
              } catch (e) {
                return false;
              }
            })()
        """.trimIndent()
        val task = Runnable {
            if (browserStopped || isFinishing || isDestroyed) return@Runnable
            val stillUrl = browser.url
            val stillTitle = (browser.title ?: "").trim()
            if (!sameOrSubdomain(stillUrl) || isChallengeTitle(stillTitle)) return@Runnable
            browser.evaluateJavascript(probeScript) { raw ->
                if (raw == "true") {
                    finishAfterVerification()
                }
            }
        }
        pendingAutoClose = task
        browser.postDelayed(task, 2400L)
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        verificationUrl = intent.getStringExtra("url") ?: ""
        if (!VerificationBridge.isOpen(verificationUrl)) { finish(); return }
        val parsed = try { URI(verificationUrl) } catch (_: Exception) { finish(); return }
        if (!isAllowedUri(Uri.parse(verificationUrl)) || parsed.host == null) { finish(); return }

        currentUrl = verificationUrl
        targetHost = parsed.host.lowercase()
        autoCloseEnabled = intent.getBooleanExtra(VerificationBridge.EXTRA_AUTO_CLOSE, true)
        initialCookies = parseCookies(VerificationBridge.cookies(verificationUrl))
        VerificationBridge.activity = this

        val barBg = Color.parseColor("#1B1B1F")
        val pageBg = Color.parseColor("#111318")
        @Suppress("DEPRECATION")
        run {
            window.statusBarColor = barBg
            window.navigationBarColor = barBg
        }
        WindowCompat.getInsetsController(window, window.decorView)?.apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(pageBg)
        }

        val toolbar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(barBg)
            minimumHeight = dp(56)
            setPadding(dp(4), dp(4), dp(4), dp(4))
        }

        val closeBtn = toolbarIcon("✕", if (isFrenchLocale()) "Fermer" else "Close", widthDp = 46) {
            CookieManager.getInstance().flush()
            shutdownBrowser()
            finish()
        }

        val infoColumn = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(6), 0, dp(4), 0)
        }
        titleView = TextView(this).apply {
            text = parsed.host
            setTextColor(Color.parseColor("#F1F5F9"))
            textSize = 17.5f
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
        }
        urlView = TextView(this).apply {
            text = verificationUrl
            setTextColor(Color.parseColor("#9CA3AF"))
            textSize = 12.5f
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
        }
        infoColumn.addView(titleView)
        infoColumn.addView(urlView)

        backBtn = toolbarIcon("←", if (isFrenchLocale()) "Précédent" else "Back", widthDp = 40) {
            if (::browser.isInitialized && browser.canGoBack()) browser.goBack()
        }
        forwardBtn = toolbarIcon("→", if (isFrenchLocale()) "Suivant" else "Forward", widthDp = 40) {
            if (::browser.isInitialized && browser.canGoForward()) browser.goForward()
        }
        overflowBtn = toolbarIcon("⋮", if (isFrenchLocale()) "Plus d'options" else "More options", widthDp = 40) {
            showOverflowMenu(overflowBtn)
        }

        toolbar.addView(closeBtn)
        toolbar.addView(infoColumn, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        toolbar.addView(backBtn)
        toolbar.addView(forwardBtn)
        toolbar.addView(overflowBtn)

        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progressTintList = ColorStateList.valueOf(Color.parseColor("#8AB4F8"))
            progressBackgroundTintList = ColorStateList.valueOf(barBg)
            visibility = View.GONE
        }

        browser = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.databaseEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.setSupportMultipleWindows(true)
            settings.javaScriptCanOpenWindowsAutomatically = true
            settings.userAgentString = intent.getStringExtra("user_agent") ?: VerificationBridge.userAgent()
            webChromeClient = object : WebChromeClient() {
                override fun onProgressChanged(view: WebView?, newProgress: Int) {
                    progressBar.progress = newProgress
                    progressBar.visibility = if (newProgress in 1..99) View.VISIBLE else View.GONE
                }

                override fun onReceivedTitle(view: WebView?, title: String?) {
                    if (!title.isNullOrBlank()) titleView.text = title
                }

                override fun onCreateWindow(
                    view: WebView?,
                    isDialog: Boolean,
                    isUserGesture: Boolean,
                    resultMsg: Message?,
                ): Boolean {
                    val ctx = view?.context ?: return false
                    val temp = WebView(ctx)
                    temp.webViewClient = object : WebViewClient() {
                        override fun shouldOverrideUrlLoading(v: WebView, request: WebResourceRequest): Boolean {
                            val popupUri = request.url
                            if (isAllowedUri(popupUri) && ::browser.isInitialized && !browserStopped) {
                                browser.loadUrl(popupUri.toString())
                            }
                            temp.stopLoading()
                            temp.post { temp.destroy() }
                            return true
                        }
                    }
                    val transport = resultMsg?.obj as? WebView.WebViewTransport ?: run {
                        temp.destroy()
                        return false
                    }
                    transport.webView = temp
                    resultMsg.sendToTarget()
                    return true
                }
            }
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    return !isAllowedUri(request.url)
                }

                override fun onPageFinished(view: WebView?, url: String?) {
                    if (browserStopped) return
                    val current = url ?: ""
                    if (current.startsWith("https://") || current.startsWith("http://")) {
                        currentUrl = current
                        VerificationBridge.updateCurrentUrl(current)
                        urlView.text = current
                    }
                    if (!view?.title.isNullOrBlank()) {
                        titleView.text = view?.title
                    }
                    CookieManager.getInstance().flush()
                    updateNavButtons()
                    scheduleAutoCloseCheck(current, view?.title)
                }
            }
        }

        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(browser, true)

        root.addView(toolbar, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        root.addView(progressBar, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(3)))
        root.addView(browser, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))

        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            toolbar.setPadding(dp(4), bars.top + dp(4), dp(4), dp(4))
            v.setPadding(bars.left, 0, bars.right, bars.bottom)
            insets
        }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (::browser.isInitialized && !browserStopped && browser.canGoBack()) {
                    browser.goBack()
                    updateNavButtons()
                } else {
                    CookieManager.getInstance().flush()
                    shutdownBrowser()
                    finish()
                }
            }
        })

        setContentView(root)
        updateNavButtons()
        browser.loadUrl(verificationUrl)
    }

    fun shutdownBrowser() {
        if (::browser.isInitialized && !browserStopped) {
            browserStopped = true
            pendingAutoClose?.let { browser.removeCallbacks(it) }
            pendingAutoClose = null
            browser.stopLoading()
            CookieManager.getInstance().flush()
            (browser.parent as? ViewGroup)?.removeView(browser)
            browser.destroy()
        }
    }

    override fun onDestroy() {
        if (VerificationBridge.activity === this) VerificationBridge.activity = null
        shutdownBrowser()
        if (!isChangingConfigurations) VerificationBridge.didClose(verificationUrl)
        super.onDestroy()
    }
}
