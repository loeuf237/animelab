package com.animan.desktop

import android.app.Application
import android.content.Context
import android.webkit.CookieManager
import com.animan.extensions.ExtensionCodec
import com.animan.extensions.ExtensionOperationPolicy
import eu.kanade.tachiyomi.animesource.AnimeCatalogueSource
import eu.kanade.tachiyomi.animesource.AnimeSource
import eu.kanade.tachiyomi.animesource.ConfigurableAnimeSource
import eu.kanade.tachiyomi.animesource.model.FetchType
import eu.kanade.tachiyomi.animesource.model.Hoster
import eu.kanade.tachiyomi.animesource.model.HttpServer
import eu.kanade.tachiyomi.animesource.model.SAnime
import eu.kanade.tachiyomi.animesource.model.Track
import eu.kanade.tachiyomi.animesource.model.Video
import eu.kanade.tachiyomi.animesource.online.AnimeHttpSource
import eu.kanade.tachiyomi.network.JavaScriptEngine
import eu.kanade.tachiyomi.network.NetworkHelper
import eu.kanade.tachiyomi.network.SourceGatewayException
import fi.iki.elonen.NanoHTTPD
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.job
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import org.json.JSONArray
import org.json.JSONObject
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.InjektModule
import uy.kohesive.injekt.api.InjektRegistrar
import uy.kohesive.injekt.api.addSingleton
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors

class DesktopRuntimeServer(
    private val dataDir: File,
    private val authToken: String,
    port: Int = 0,
) : NanoHTTPD("127.0.0.1", port) {

    private val app = Application(dataDir)
    private val networkHelper = NetworkHelper(app)
    private val loader = DesktopApkLoader(File(dataDir, "cache"))
    private val httpServers = ConcurrentHashMap<String, HttpServer>()
    private val jobs = ConcurrentHashMap<String, Job>()
    private val codec = ExtensionCodec
    private val shutdownLatch = CountDownLatch(1)
    private val shutdownExecutor = Executors.newSingleThreadExecutor { r ->
        Thread(r, "desktop-runtime-shutdown").apply { isDaemon = true }
    }

    init {
        Injekt.importModule(object : InjektModule {
            override fun InjektRegistrar.registerInjectables() {
                addSingleton<Application>(app)
                addSingleton<Context>(app)
                addSingleton(networkHelper)
                addSingleton(JavaScriptEngine(app))
                addSingleton(Json { ignoreUnknownKeys = true; isLenient = true; explicitNulls = false })
            }
        })
    }

    fun awaitShutdown() {
        shutdownLatch.await()
    }

    override fun stop() {
        httpServers.values.forEach { runCatching { it.stop() } }
        httpServers.clear()
        loader.unloadAll()
        super.stop()
        shutdownLatch.countDown()
    }

    override fun serve(session: IHTTPSession): Response {
        val auth = session.headers["authorization"].orEmpty()
        if (auth != "Bearer $authToken") {
            return jsonResponse(Response.Status.UNAUTHORIZED, JSONObject().put("ok", false).put("code", "unauthorized"))
        }

        return when {
            session.method == Method.GET && session.uri == "/health" -> {
                jsonResponse(
                    Response.Status.OK,
                    JSONObject()
                        .put("ok", true)
                        .put("runtime", "desktop-jvm")
                        .put("loaded", loader.allLoaded().size),
                )
            }
            session.method == Method.POST && session.uri == "/invoke" -> {
                val body = readRequestBody(session)
                val out = handleInvoke(body)
                jsonResponse(Response.Status.OK, out)
            }
            else -> jsonResponse(Response.Status.NOT_FOUND, JSONObject().put("ok", false).put("code", "not_found"))
        }
    }

    private fun readRequestBody(session: IHTTPSession): String {
        val len = session.headers["content-length"]?.toIntOrNull() ?: 0
        require(len in 0..2_000_000) { "Request body exceeds budget" }
        val buf = ByteArray(len)
        var read = 0
        val input = session.inputStream
        while (read < len) {
            val n = input.read(buf, read, len - read)
            if (n <= 0) break
            read += n
        }
        return String(buf, 0, read, Charsets.UTF_8)
    }

    private fun jsonResponse(status: Response.Status, payload: String): Response =
        newFixedLengthResponse(status, "application/json; charset=utf-8", payload)

    private fun jsonResponse(status: Response.Status, payload: JSONObject): Response =
        jsonResponse(status, payload.toString())

    private fun handleInvoke(rawBody: String): String = try {
        val request = JSONObject(rawBody)
        val opId = request.optString("operationId", "").ifBlank { java.util.UUID.randomUUID().toString() }
        val operation = request.getString("operation")
        if (operation == "cancel") {
            val targetId = request.optJSONObject("payload")?.optString("targetOperationId")
                ?: request.optString("targetOperationId", "")
            jobs[targetId]?.cancel()
            JSONObject().put("ok", true).put("result", JSONObject().put("cancelled", true)).toString()
        } else if (operation == "shutdown") {
            shutdownExecutor.execute {
                Thread.sleep(50)
                stop()
            }
            JSONObject().put("ok", true).put("result", JSONObject().put("stopping", true)).toString()
        } else {
            val result = runBlocking {
                withTimeout(ExtensionOperationPolicy.workerTimeoutMillis(operation)) {
                    jobs[opId] = currentCoroutineContext().job
                    try {
                        withContext(Dispatchers.IO) { execute(request) }
                    } finally {
                        jobs.remove(opId)
                    }
                }
            }
            JSONObject().put("ok", true).put("result", result).toString()
        }
    } catch (error: Throwable) {
        val networkError = generateSequence(error) { it.cause }.take(12)
            .filterIsInstance<SourceGatewayException>().firstOrNull()
        if (networkError != null) {
            val code = networkError.code.takeIf {
                it in setOf(
                    "verification_required", "rate_limited", "source_network_error",
                    "network_dns", "network_tls", "network_timeout", "network_error",
                )
            } ?: "source_network_error"
            JSONObject()
                .put("ok", false)
                .put("code", code)
                .apply { if (code == "verification_required") put("url", networkError.target) }
                .toString()
        } else {
            val code = ExtensionOperationPolicy.failureCode(error)
            JSONObject()
                .put("ok", false)
                .put("code", code)
                .put("type", error.javaClass.simpleName)
                .put("detail", error.message.orEmpty().take(240))
                .toString()
        }
    }

    private fun describe(source: AnimeSource): JSONObject = JSONObject()
        .put("id", source.id.toString())
        .put("name", source.name)
        .put("lang", source.lang)
        .put("baseUrl", (source as? AnimeHttpSource)?.baseUrl ?: "")
        .put("supportsLatest", (source as? AnimeCatalogueSource)?.supportsLatest ?: false)
        .put("configurable", source is ConfigurableAnimeSource)
        .put("supportsRelatedAnime", source.supportsRelatedAnime)

    private fun describeLoaded(ext: LoadedDesktopExtension): JSONObject = JSONObject()
        .put("pkg", ext.meta.pkg)
        .put("name", ext.meta.name)
        .put("version", ext.meta.version)
        .put("versionCode", ext.meta.versionCode.toString())
        .put("api", ext.meta.apiLevel)
        .put("sha256", ext.meta.sha256)
        .put("trusted", true)
        .put("is_installed", true)
        .put("compatible", true)
        .put("runtime", "desktop-jvm")
        .put("state", "loaded")
        .put("sources", JSONArray(ext.sources.map(::describe)))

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
            if (!server.wasStarted()) server.start()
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

    private suspend fun execute(request: JSONObject): Any {
        val operation = request.getString("operation")
        val payload = request.optJSONObject("payload") ?: JSONObject()

        when (operation) {
            "discover" -> return JSONArray(loader.allLoaded().map(::describeLoaded))
            "load_apk" -> {
                val apkPath = payload.getString("apkPath")
                val loadedExt = loader.load(File(apkPath))
                return describeLoaded(loadedExt)
            }
            "unload_apk" -> {
                val pkg = request.optString("pkg").ifBlank { payload.optString("pkg") }
                stopPackageHttpServers(pkg)
                return JSONObject().put("unloaded", loader.unload(pkg))
            }
            "set_cookies" -> {
                val url = payload.getString("url")
                val cookies = payload.optJSONArray("cookies") ?: JSONArray()
                val cm = CookieManager.getInstance()
                var count = 0
                for (i in 0 until cookies.length()) {
                    val raw = cookies.optString(i)
                    if (raw.isNotBlank()) {
                        cm.setCookie(url, raw)
                        count += 1
                    }
                }
                return JSONObject().put("applied", count)
            }
            "clear_cookies" -> {
                val domain = payload.optString("domain", "").trim().lowercase()
                val removed = if (domain.isNotEmpty() && domain.matches(Regex("^[a-z0-9.-]+$"))) {
                    "https://$domain/".toHttpUrlOrNull()?.let { networkHelper.cookieJar.remove(it) } ?: 0
                } else {
                    networkHelper.cookieJar.removeAll()
                    0
                }
                return JSONObject().put("cleared", removed)
            }
        }

        val pkg = request.getString("pkg")
        val apkPath = payload.optString("apkPath", "")
        val entry = loader.get(pkg) ?: run {
            require(apkPath.isNotBlank()) { "Package $pkg is not loaded and no apkPath was supplied" }
            loader.load(File(apkPath))
        }
        val sourceId = request.optString("sourceId", "")
        val source = if (sourceId.isNotBlank()) {
            entry.sources.single { it.id.toString() == sourceId }
        } else {
            entry.sources.first()
        }

        fun animeInput(): SAnime = codec.anime(payload.optJSONObject("anime") ?: payload)

        return when (operation) {
            "filters" -> codec.filters(source.getFilterList())
            "preferences" -> DesktopExtensionPreferences.describe(app, source)
            "set_preferences" -> DesktopExtensionPreferences.update(app, source, payload)
            "popular", "latest", "search" -> {
                val page = payload.optInt("page", 1)
                require(page in 1..100_000)
                val result = when (operation) {
                    "popular" -> source.getPopularAnime(page)
                    "latest" -> {
                        require(source.supportsLatest)
                        source.getLatestUpdates(page)
                    }
                    else -> {
                        val filters = source.getFilterList()
                        payload.optJSONArray("filters")?.let { codec.applyFilters(filters, it) }
                        source.getSearchAnime(page, payload.optString("query"), filters)
                    }
                }
                JSONObject()
                    .put("results", JSONArray(result.animes.map(codec::anime)))
                    .put("hasNextPage", result.hasNextPage)
            }
            "detail" -> {
                val input = animeInput()
                if (input.fetch_type == FetchType.Seasons) {
                    val result = source.getAnimeSeasonUpdate(input, emptyList(), true, true)
                    JSONObject()
                        .put("anime", codec.anime(result.anime, input))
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
                            JSONObject()
                                .put("anime", codec.anime(seasonResult.anime, input))
                                .put("episodes", JSONArray())
                                .put("seasons", JSONArray(seasonResult.seasons.map(codec::anime)))
                        } else {
                            val resolved = requireNotNull(episodeResult)
                            JSONObject()
                                .put("anime", codec.anime(resolved.anime, input))
                                .put("episodes", JSONArray(resolved.episodes.map(codec::episode)))
                        }
                    } else {
                        JSONObject()
                            .put("anime", codec.anime(episodeResult.anime, input))
                            .put("episodes", JSONArray(episodeResult.episodes.map(codec::episode)))
                    }
                }
            }
            "seasons" -> {
                val input = animeInput()
                val result = source.getAnimeSeasonUpdate(input, emptyList(), true, true)
                JSONObject()
                    .put("anime", codec.anime(result.anime, input))
                    .put("seasons", JSONArray(result.seasons.map(codec::anime)))
            }
            "related" -> {
                require(source.supportsRelatedAnime)
                JSONArray(source.getRelatedAnimeList(animeInput()).map {
                    JSONObject().put("name", it.name).put("animes", JSONArray(it.animes.map(codec::anime)))
                })
            }
            "hosters" -> {
                val localServer = ensureHttpServerStarted(entry.meta.pkg, source)
                val episode = codec.episode(payload)
                val hosts = if (entry.meta.apiLevel < 16) try {
                    listOf(Hoster(videoList = source.getVideoList(episode)))
                } catch (_: UnsupportedOperationException) {
                    source.getHosterList(episode)
                } catch (_: NotImplementedError) {
                    source.getHosterList(episode)
                } else try {
                    source.getHosterList(episode)
                } catch (_: UnsupportedOperationException) {
                    listOf(Hoster(videoList = source.getVideoList(episode)))
                } catch (_: NotImplementedError) {
                    listOf(Hoster(videoList = source.getVideoList(episode)))
                } catch (_: IllegalStateException) {
                    listOf(Hoster(videoList = source.getVideoList(episode)))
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
                val localServer = ensureHttpServerStarted(entry.meta.pkg, source)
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
                val localServer = ensureHttpServerStarted(entry.meta.pkg, source)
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
            else -> throw UnsupportedOperationException("Unknown source operation: $operation")
        }
    }
}

fun main(args: Array<String>) {
    var dataDirPath = System.getenv("ANIMELAB_JVM_DATA_DIR")
        ?: File(System.getProperty("user.home"), ".animan/extensions/jvm_runtime").absolutePath
    var port = 0
    var i = 0
    while (i < args.size) {
        when (args[i]) {
            "--data-dir" -> if (i + 1 < args.size) dataDirPath = args[++i]
            "--port" -> if (i + 1 < args.size) port = args[++i].toIntOrNull() ?: 0
        }
        i++
    }
    val token = System.getenv("ANIMELAB_JVM_TOKEN").orEmpty()
    require(token.length >= 16) { "ANIMELAB_JVM_TOKEN must be set (min 16 chars)" }

    val dataDir = File(dataDirPath).apply { mkdirs() }
    val server = DesktopRuntimeServer(dataDir = dataDir, authToken = token, port = port)
    server.start(150_000, false)

    Runtime.getRuntime().addShutdownHook(Thread {
        runCatching { server.stop() }
    })

    val ready = JSONObject()
        .put("ready", true)
        .put("port", server.listeningPort)
        .put("pid", ProcessHandle.current().pid())
    println(ready.toString())
    System.out.flush()

    server.awaitShutdown()
}
