@file:Suppress("DEPRECATION")

package com.animan.extensions

import android.app.Application
import android.app.Service
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Binder
import android.os.IBinder
import android.util.Log
import dalvik.system.PathClassLoader
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import eu.kanade.tachiyomi.animesource.*
import eu.kanade.tachiyomi.animesource.model.*
import eu.kanade.tachiyomi.animesource.online.AnimeHttpSource
import eu.kanade.tachiyomi.network.JavaScriptEngine
import eu.kanade.tachiyomi.network.NetworkHelper
import eu.kanade.tachiyomi.network.SourceGatewayException
import kotlinx.coroutines.*
import kotlinx.serialization.json.Json
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.*

/** Separate crash/lifecycle process. Same UID: this is NOT a security sandbox. */
class ExtensionRuntimeService : Service() {
    companion object { private var profileInitialized=false }
    private data class Loaded(val identity: String, val pkg: String, val sources: List<AnimeSource>)
    private val loaded = ConcurrentHashMap<String, Loaded>()
    private val httpServers = ConcurrentHashMap<String, HttpServer>()
    private val jobs = ConcurrentHashMap<String, Job>()
    private val errors = ConcurrentHashMap<String, String>()
    private val trust by lazy { getSharedPreferences("extension_trust", MODE_PRIVATE) }
    private val codec = ExtensionCodec
    private lateinit var networkHelper: NetworkHelper

    @Suppress("OPT_IN_USAGE")
    override fun onCreate() {
        super.onCreate()
        // The UI and this process must never contend for WebView's default
        // profile lock. Native cookie APIs use this worker-owned profile.
        synchronized(ExtensionRuntimeService::class.java) {
            if(!profileInitialized) {
                android.webkit.WebView.setDataDirectorySuffix("extension-runtime")
                profileInitialized=true
            }
        }
        val app = application
        okhttp3.OkHttp.initialize(app)
        networkHelper = NetworkHelper(app)
        Injekt.importModule(object : InjektModule {
            override fun InjektRegistrar.registerInjectables() {
                addSingleton<Application>(app)
                addSingleton<android.content.Context>(app)
                addSingleton(networkHelper)
                addSingleton(JavaScriptEngine(app))
                addSingleton(Json { ignoreUnknownKeys = true; isLenient = true; explicitNulls = false })
            }
        })
    }

    private fun ownCaller() { require(Binder.getCallingUid() == applicationInfo.uid) { "Unauthorized caller" } }
    private val binder = object : IExtensionRuntime.Stub() {
        override fun attachGateway(gateway: IExtensionHttp) { ownCaller(); NetworkHelper.gateway = gateway }
        override fun discover(): String { ownCaller(); return guarded { discoverPackages() } }
        override fun invoke(payload: String): String {
            ownCaller()
            require(payload.length <= 256_000)
            return guarded {
                val request = JSONObject(payload)
                val id = request.getString("operationId")
                require(id.length in 1..128)
                runBlocking {
                    withTimeout(ExtensionOperationPolicy.workerTimeoutMillis(request.optString("operation"))) {
                        jobs[id] = currentCoroutineContext().job
                        try { withContext(Dispatchers.IO) { execute(request) } }
                        finally { jobs.remove(id) }
                    }
                }
            }
        }
        override fun cancel(operation: String) { ownCaller(); jobs[operation]?.cancel() }
        override fun terminate() {
            ownCaller()
            // Only this explicitly bound worker process. Never the Python/UI owner.
            android.os.Process.killProcess(android.os.Process.myPid())
        }
    }
    override fun onBind(intent: Intent): IBinder = binder

    override fun onDestroy() {
        httpServers.values.forEach { runCatching { it.stop() } }
        httpServers.clear()
        super.onDestroy()
    }

    private fun stopPackageHttpServers(pkg: String) {
        val prefix = "$pkg:"
        httpServers.keys.filter { it.startsWith(prefix) }.forEach { key ->
            httpServers.remove(key)?.let { runCatching { it.stop() } }
        }
    }

    private fun ensureHttpServerStarted(pkg: String, source: AnimeSource): HttpServer? {
        val httpSource = source as? AnimeHttpSource ?: return null
        val key = "$pkg:${source.id}"
        httpServers[key]?.let { existing ->
            if (!existing.wasStarted()) runCatching { existing.start() }
            return existing
        }
        return runCatching {
            val server = httpSource.createHttpServer() ?: return null
            if (!server.wasStarted()) {
                server.start()
            }
            val existing = httpServers.putIfAbsent(key, server)
            if (existing != null) {
                runCatching { server.stop() }
                existing
            } else {
                server
            }
        }.getOrNull()
    }

    private fun rewriteHttpServerPlaceholder(video: Video, server: HttpServer?): Video {
        if (server == null || server.listeningPort <= 0) return video
        val replacement = server.url
        fun fix(u: String): String =
            if (u.startsWith(HttpServer.PLACEHOLDER_URL)) replacement + u.removePrefix(HttpServer.PLACEHOLDER_URL) else u
        val fixedUrl = fix(video.videoUrl)
        val fixedSubs = video.subtitleTracks.map { t ->
            val fu = fix(t.url)
            if (fu == t.url) t else Track(fu, t.lang)
        }
        val fixedAudio = video.audioTracks.map { t ->
            val fu = fix(t.url)
            if (fu == t.url) t else Track(fu, t.lang)
        }
        return if (fixedUrl == video.videoUrl && fixedSubs == video.subtitleTracks && fixedAudio == video.audioTracks) {
            video
        } else {
            video.copy(videoUrl = fixedUrl, subtitleTracks = fixedSubs, audioTracks = fixedAudio)
        }
    }

    private fun compactForIpc(payload: Any): String {
        val full = JSONObject().put("ok", true).put("result", payload).toString()
        if (full.toByteArray().size <= 700_000) return full
        if (payload is JSONObject) {
            val episodes = payload.optJSONArray("episodes")
            if (episodes != null && episodes.length() > 80) {
                for (i in 0 until episodes.length()) {
                    val ep = episodes.optJSONObject(i) ?: continue
                    ep.remove("summary")
                    if (i >= 120) ep.remove("preview_url")
                }
                val compacted = JSONObject().put("ok", true).put("result", payload).toString()
                if (compacted.toByteArray().size <= 700_000) return compacted
            }
        }
        require(full.toByteArray().size <= 700_000) { "Result exceeds IPC budget; request a smaller page" }
        return full
    }

    private fun guarded(work: () -> Any): String = try {
        compactForIpc(work())
    } catch (error: Throwable) {
        val networkError = generateSequence(error) { it.cause }.take(12).filterIsInstance<SourceGatewayException>().firstOrNull()
        if (networkError != null) {
            val code = networkError.code.takeIf { it in setOf("verification_required","rate_limited","source_network_error",
                "network_dns","network_tls","network_timeout","network_error") } ?: "source_network_error"
            JSONObject().put("ok",false).put("code",code)
                .apply { if (code=="verification_required") put("url",networkError.target) }.toString()
        } else {
        val code = ExtensionOperationPolicy.failureCode(error)
        Log.w("ExtensionRuntime", "Operation failed ($code): ${error.javaClass.simpleName}: ${error.message}", error)
        // Remote exceptions can contain URLs/credentials; export only a stable code/type.
        JSONObject().put("ok", false).put("code", code).put("type", error.javaClass.simpleName).toString()
        }
    }

    private fun packageInfo(pkg: String): PackageInfo = packageManager.getPackageInfo(pkg,
        PackageManager.GET_META_DATA or PackageManager.GET_CONFIGURATIONS or PackageManager.GET_SIGNING_CERTIFICATES)

    private fun fingerprints(info: PackageInfo): List<String> {
        return APKSignatures.history(info)
    }

    private fun api(info: PackageInfo): Int {
        val metadata = info.applicationInfo!!.metaData
        val declared = metadata?.getInt("aniyomix.extensionLib", 0) ?: 0
        if (declared != 0) return declared
        val prefix = info.versionName.orEmpty().substringBeforeLast('.', "")
        val value = prefix.toDoubleOrNull() ?: return -1
        return if (value in 1.2..1.7) (value*10 + .01).toInt() else value.toInt()
    }

    private fun identity(info: PackageInfo): String = "${info.packageName}:${info.longVersionCode}:${APKSignatures.current(info)}"
    private fun loadIdentity(info: PackageInfo): String = "${identity(info)}:${info.lastUpdateTime}:${info.applicationInfo!!.sourceDir}"
    private fun isExtension(info: PackageInfo): Boolean = info.reqFeatures.orEmpty().any { it.name == "tachiyomi.animeextension" }

    private fun discoverPackages(): JSONArray {
        val installed = packageManager.getInstalledPackages(PackageManager.GET_CONFIGURATIONS)
            .filter(::isExtension)
            .mapNotNull { pkg ->
                try { packageInfo(pkg.packageName) }
                catch (_: Throwable) { null }
            }
        val present = installed.map { it.packageName }.toSet()
        loaded.keys.filterNot { it in present }.forEach { loaded.remove(it) }
        return JSONArray(installed.mapNotNull { info ->
            try {
                val appInfo = info.applicationInfo ?: return@mapNotNull null
                val metadata = appInfo.metaData
                val currentSigner = APKSignatures.current(info)
                val key = "${info.packageName}:${info.longVersionCode}:$currentSigner"
                val trusted = trust.getBoolean(key, false)
                val apiLevel = api(info)
                val compatible = apiLevel in 12..17
                val result = JSONObject().put("pkg", info.packageName)
                    .put("name", metadata?.getString("aniyomix.name") ?: packageManager.getApplicationLabel(appInfo).toString())
                    .put("version", info.versionName).put("versionCode", info.longVersionCode.toString())
                    .put("lastUpdateTime", info.lastUpdateTime.toString())
                    .put("api", apiLevel).put("signatures", JSONArray(fingerprints(info)))
                    .put("signer", currentSigner).put("trusted", trusted).put("is_installed", true)
                    .put("location", "shared").put("runtime", "android-apk").put("compatible", compatible)
                if (trusted && compatible) {
                    try {
                        result.put("sources", JSONArray(load(info).sources.map { source -> describe(source) }))
                        result.put("state", "loaded")
                        errors.remove(info.packageName)
                    } catch (error: Throwable) {
                        loaded.remove(info.packageName)
                        errors[info.packageName] = error.javaClass.simpleName
                        Log.w("ExtensionRuntime", "Load failed (${info.packageName}): ${error.javaClass.simpleName}: ${error.message}", error)
                        result.put("state", "load_failed").put("error", error.javaClass.simpleName)
                    }
                } else {
                    loaded.remove(info.packageName)
                    result.put("sources", JSONArray()).put("state", if (compatible) "untrusted" else "incompatible")
                }
                result
            } catch (error: Throwable) {
                loaded.remove(info.packageName)
                Log.w("ExtensionRuntime", "Discovery skipped (${info.packageName}): ${error.javaClass.simpleName}: ${error.message}", error)
                null
            }
        })
    }

    private fun describe(source: AnimeSource): JSONObject = JSONObject().put("id", source.id.toString())
        .put("name", source.name).put("lang", source.lang)
        .put("baseUrl", (source as? AnimeHttpSource)?.baseUrl ?: "")
        .put("supportsLatest", (source as? AnimeCatalogueSource)?.supportsLatest ?: false)
        .put("configurable", source is ConfigurableAnimeSource)
        .put("supportsRelatedAnime", source.supportsRelatedAnime)

    @Synchronized private fun load(info: PackageInfo): Loaded {
        val key = identity(info)
        if (!trust.getBoolean(key, false)) throw SecurityException("Approve this package/version/signer first")
        require(api(info) in 12..17) { "Unsupported extension API" }
        val loadKey=loadIdentity(info)
        loaded[info.packageName]?.takeIf { it.identity == loadKey }?.let { return it }
        val application = requireNotNull(info.applicationInfo)
        val names = requireNotNull(application.metaData?.getString("tachiyomi.animeextension.class"))
        val loader = object : PathClassLoader(application.sourceDir, application.nativeLibraryDir, javaClass.classLoader) {
            override fun loadClass(name: String, resolve: Boolean): Class<*> {
                val shared = listOf("java.", "javax.", "android.", "androidx.", "kotlin.", "kotlinx.", "rx.", "okhttp3.", "okio.",
                    "app.cash.quickjs.", "org.jsoup.", "uy.kohesive.injekt.", "fi.iki.elonen.",
                    "eu.kanade.tachiyomi.animesource.", "eu.kanade.tachiyomi.network.",
                    "eu.kanade.tachiyomi.util.", "tachiyomi.core.", "mihon.core.")
                if (shared.any(name::startsWith)) return super.loadClass(name, resolve)
                return synchronized(this) {
                    findLoadedClass(name) ?: try { findClass(name) } catch (_: ClassNotFoundException) { super.loadClass(name, resolve) }
                }
            }
        }
        val sources = names.split(';').filter { it.isNotBlank() }.flatMap { entry ->
            val name = entry.trim().let { if (it.startsWith('.')) info.packageName + it else it }
            when (val instance = Class.forName(name, true, loader).getDeclaredConstructor().newInstance()) {
                is AnimeSource -> listOf(instance)
                is AnimeSourceFactory -> instance.createSources()
                else -> throw IllegalArgumentException("Invalid source entry class")
            }
        }
        require(sources.isNotEmpty() && sources.size <= 1000)
        require(sources.map { it.id }.distinct().size == sources.size) { "Duplicate source identifiers" }
        return Loaded(loadKey, info.packageName, sources).also { loaded[info.packageName] = it }
    }

    private suspend fun execute(request: JSONObject): Any {
        val operation = request.getString("operation")
        if(operation=="revoke") {
            val pkg=request.getString("pkg")
            require(pkg.matches(Regex("[A-Za-z0-9_]+(\\.[A-Za-z0-9_]+)+")))
            val editor=trust.edit()
            trust.all.keys.filter { it.startsWith("$pkg:") }.forEach { editor.remove(it) }
            editor.commit(); loaded.remove(pkg); stopPackageHttpServers(pkg)
            return JSONObject().put("trusted",false)
        }
        if (operation == "clear_cookies") {
            val payload = request.optJSONObject("payload") ?: JSONObject()
            val domain = payload.optString("domain", "").trim().lowercase()
            var removed = 0
            if (::networkHelper.isInitialized) {
                if (domain.isNotEmpty() && domain.matches(Regex("^[a-z0-9.-]+$"))) {
                    "https://$domain/".toHttpUrlOrNull()?.let { httpUrl ->
                        removed = networkHelper.cookieJar.remove(httpUrl)
                    }
                } else {
                    networkHelper.cookieJar.removeAll()
                }
            }
            return JSONObject().put("cleared", removed)
        }
        val info = packageInfo(request.getString("pkg"))
        require(isExtension(info)) { "This is not an anime extension" }
        if (operation == "trust") {
            require(request.getString("signer") == APKSignatures.current(info)) { "Signer changed" }
            require(request.getString("versionCode") == info.longVersionCode.toString()) { "Version changed" }
            trust.edit().putBoolean(identity(info), true).commit()
            loaded.remove(info.packageName)
            return JSONObject().put("trusted", true)
        }
        val entry = load(info)
        val source = entry.sources.single { it.id.toString() == request.getString("sourceId") }
        val payload = request.optJSONObject("payload") ?: JSONObject()

        fun animeInput(): SAnime = codec.anime(payload.optJSONObject("anime") ?: payload)
        return when (operation) {
            "filters" -> codec.filters(source.getFilterList())
            "preferences" -> ExtensionPreferences.describe(this, source)
            "set_preferences" -> ExtensionPreferences.update(this, source, payload)
            "popular", "latest", "search" -> {
                val selected = source
                val page = payload.optInt("page", 1); require(page in 1..100_000)
                val result = when (operation) {
                    "popular" -> selected.getPopularAnime(page)
                    "latest" -> { require(selected.supportsLatest); selected.getLatestUpdates(page) }
                    else -> {
                        val filters = selected.getFilterList()
                        payload.optJSONArray("filters")?.let { codec.applyFilters(filters, it) }
                        selected.getSearchAnime(page, payload.optString("query"), filters)
                    }
                }
                JSONObject().put("results", JSONArray(result.animes.map(codec::anime))).put("hasNextPage", result.hasNextPage)
            }
            "detail" -> {
                val input = animeInput()
                if (input.fetch_type == FetchType.Seasons) {
                    val result = source.getAnimeSeasonUpdate(input, emptyList(), true, true)
                    JSONObject().put("anime", codec.anime(result.anime, input))
                        .put("episodes", JSONArray())
                        .put("seasons", JSONArray(result.seasons.map(codec::anime)))
                } else {
                    var episodeError: Throwable? = null
                    val episodeResult = try {
                        source.getAnimeEpisodeUpdate(input, emptyList(), true, true)
                    } catch (err: UnsupportedOperationException) {
                        episodeError = err; null
                    } catch (err: NotImplementedError) {
                        episodeError = err; null
                    }
                    if (episodeResult == null || (episodeResult.anime.fetch_type == FetchType.Seasons && episodeResult.episodes.isEmpty())) {
                        val seasonResult = try {
                            source.getAnimeSeasonUpdate(input, emptyList(), true, true)
                        } catch (_: Throwable) {
                            if (episodeError != null) throw episodeError
                            null
                        }
                        if (seasonResult != null) {
                            JSONObject().put("anime", codec.anime(seasonResult.anime, input))
                                .put("episodes", JSONArray())
                                .put("seasons", JSONArray(seasonResult.seasons.map(codec::anime)))
                        } else {
                            val resolved = requireNotNull(episodeResult)
                            JSONObject().put("anime", codec.anime(resolved.anime, input))
                                .put("episodes", JSONArray(resolved.episodes.map(codec::episode)))
                        }
                    } else {
                        JSONObject().put("anime", codec.anime(episodeResult.anime, input))
                            .put("episodes", JSONArray(episodeResult.episodes.map(codec::episode)))
                    }
                }
            }
            "seasons" -> {
                val input = animeInput()
                val result = source.getAnimeSeasonUpdate(input, emptyList(), true, true)
                JSONObject().put("anime", codec.anime(result.anime, input)).put("seasons", JSONArray(result.seasons.map(codec::anime)))
            }
            "related" -> {
                require(source.supportsRelatedAnime)
                JSONArray(source.getRelatedAnimeList(animeInput()).map { JSONObject().put("name", it.name).put("animes", JSONArray(it.animes.map(codec::anime))) })
            }
            "hosters" -> {
                val localServer = ensureHttpServerStarted(info.packageName, source)
                val episode = codec.episode(payload)
                val hosts = if (api(info) < 16) try {
                    listOf(Hoster(videoList=source.getVideoList(episode)))
                } catch (_: UnsupportedOperationException) {
                    source.getHosterList(episode)
                } catch (_: NotImplementedError) {
                    source.getHosterList(episode)
                } else try {
                    source.getHosterList(episode)
                } catch (_: UnsupportedOperationException) {
                    listOf(Hoster(videoList=source.getVideoList(episode)))
                } catch (_: NotImplementedError) {
                    listOf(Hoster(videoList=source.getVideoList(episode)))
                } catch (_: IllegalStateException) {
                    listOf(Hoster(videoList=source.getVideoList(episode)))
                }
                val httpSource = source as? AnimeHttpSource
                val sortedHosts = if (httpSource != null) {
                    runCatching { with(httpSource) { hosts.sortHosters() } }.getOrElse { hosts }
                } else hosts
                val sortedWithVideos = sortedHosts.map { h ->
                    val vl = h.videoList
                    if (!vl.isNullOrEmpty()) {
                        val sv = if (httpSource != null) {
                            runCatching { with(httpSource) { vl.sortVideos() } }.getOrElse { vl }
                        } else vl
                        h.copy(videoList = sv.map { rewriteHttpServerPlaceholder(it, localServer) })
                    } else h
                }
                JSONArray(sortedWithVideos.map(codec::hoster))
            }
            "videos" -> {
                val localServer = ensureHttpServerStarted(info.packageName, source)
                val host = codec.hoster(payload)
                val preVideos = host.videoList
                val rawVideos = if (preVideos == null || (host.lazy && preVideos.isEmpty())) {
                    source.getVideoList(host)
                } else {
                    preVideos
                }
                val httpSource = source as? AnimeHttpSource
                val sortedVideos = if (httpSource != null && rawVideos.isNotEmpty()) {
                    runCatching { with(httpSource) { rawVideos.sortVideos() } }.getOrElse { rawVideos }
                } else rawVideos
                JSONArray(sortedVideos.map { codec.video(rewriteHttpServerPlaceholder(it, localServer)) })
            }
            "resolve_video" -> {
                val localServer = ensureHttpServerStarted(info.packageName, source)
                val inputVideo = codec.video(payload)
                val httpSource = source as? AnimeHttpSource
                var resolved = httpSource?.resolveVideo(inputVideo) ?: inputVideo
                if (resolved.videoUrl.isBlank() && inputVideo.url.isNotBlank() && httpSource != null) {
                    val fallbackUrl = runCatching { httpSource.getVideoUrl(inputVideo) }.getOrNull()
                    if (!fallbackUrl.isNullOrBlank()) {
                        resolved = resolved.copy(videoUrl = fallbackUrl, initialized = true)
                    }
                }
                codec.video(rewriteHttpServerPlaceholder(resolved, localServer))
            }
            else -> throw UnsupportedOperationException("Unknown source operation")
        }
    }
}
