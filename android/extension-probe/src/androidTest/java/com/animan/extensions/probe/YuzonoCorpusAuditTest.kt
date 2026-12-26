package com.animan.extensions.probe

import android.os.ParcelFileDescriptor
import android.util.Base64
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.animan.extensions.ExtensionHostClient
import com.animan.extensions.IExtensionHttp
import okhttp3.Headers
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.io.IOException
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class YuzonoCorpusAuditTest {

    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .callTimeout(20, TimeUnit.SECONDS)
        .followRedirects(true)
        .followSslRedirects(true)
        .build()

    private val noRedirectClient = httpClient.newBuilder()
        .followRedirects(false)
        .followSslRedirects(false)
        .build()

    private val pipeExecutor = Executors.newCachedThreadPool()

    private val testGateway = object : IExtensionHttp.Stub() {
        private val userAgent = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"

        override fun request(payload: String): ParcelFileDescriptor {
            val responseJson = handleRequest(payload)
            val bytes = responseJson.toString().toByteArray(Charsets.UTF_8)
            val pipe = ParcelFileDescriptor.createPipe()
            pipeExecutor.execute {
                runCatching {
                    ParcelFileDescriptor.AutoCloseOutputStream(pipe[1]).use { out ->
                        out.write(bytes)
                        out.flush()
                    }
                }
            }
            return pipe[0]
        }

        private fun handleRequest(rawPayload: String): JSONObject {
            val input = JSONObject(rawPayload)
            if (input.optString("action") == "user_agent") {
                return JSONObject().put("userAgent", userAgent)
            }
            val url = input.getString("url")
            return try {
                val method = input.optString("method", "GET").uppercase()
                val headersBuilder = Headers.Builder()
                val headerPairs = input.optJSONArray("headers") ?: JSONArray()
                var hasUa = false
                for (i in 0 until headerPairs.length()) {
                    val pair = headerPairs.getJSONArray(i)
                    val k = pair.getString(0)
                    val v = pair.getString(1)
                    if (k.equals("User-Agent", ignoreCase = true)) hasUa = true
                    headersBuilder.add(k, v)
                }
                if (!hasUa) headersBuilder.add("User-Agent", userAgent)

                val rawBodyB64 = input.optString("body", "")
                val reqBody = if (method in setOf("POST", "PUT", "PATCH")) {
                    val bytes = if (rawBodyB64.isNotEmpty()) Base64.decode(rawBodyB64, Base64.DEFAULT) else ByteArray(0)
                    val ct = headersBuilder.get("Content-Type")?.toMediaTypeOrNull()
                    bytes.toRequestBody(ct)
                } else {
                    null
                }
                val req = Request.Builder()
                    .url(url)
                    .headers(headersBuilder.build())
                    .method(method, reqBody)
                    .build()

                val client = if (input.optBoolean("followRedirects", true)) httpClient else noRedirectClient
                client.newCall(req).execute().use { resp ->
                    val rawResp = resp.body.bytes()
                    val capped = if (rawResp.size > 12_000_000) rawResp.copyOf(12_000_000) else rawResp
                    val textHead = String(capped.copyOf(minOf(capped.size, 4096)), Charsets.UTF_8).lowercase()
                    val isCf = (resp.code == 403 || resp.code == 503) &&
                        (resp.header("cf-mitigated") == "challenge" ||
                            "just a moment" in textHead ||
                            "cf-browser-verification" in textHead ||
                            "challenge-platform" in textHead)
                    if (isCf) {
                        return JSONObject().put("error", "verification_required").put("url", resp.request.url.toString())
                    }
                    val respHeaders = JSONArray()
                    for (i in 0 until resp.headers.size) {
                        respHeaders.put(JSONArray().put(resp.headers.name(i)).put(resp.headers.value(i)))
                    }
                    JSONObject()
                        .put("url", resp.request.url.toString())
                        .put("status", resp.code)
                        .put("headers", respHeaders)
                        .put("contentType", resp.header("Content-Type") ?: "")
                        .put("body", Base64.encodeToString(capped, Base64.NO_WRAP))
                }
            } catch (err: IOException) {
                JSONObject().put("error", "network_error").put("url", url).put("detail", err.javaClass.simpleName)
            } catch (err: Throwable) {
                JSONObject().put("error", "source_network_error").put("url", url).put("detail", err.javaClass.simpleName)
            }
        }
    }

    private fun probeLoopbackStream(url: String, headersArr: JSONArray?): JSONObject {
        val maxBytes = 3 * 1024 * 1024
        return try {
            val hb = Headers.Builder().add("Range", "bytes=0-${maxBytes - 1}")
            var hasUa = false
            if (headersArr != null) {
                for (i in 0 until headersArr.length()) {
                    val pair = headersArr.optJSONArray(i) ?: continue
                    if (pair.length() >= 2) {
                        val k = pair.optString(0)
                        val v = pair.optString(1)
                        if (k.equals("User-Agent", ignoreCase = true)) hasUa = true
                        if (k.isNotBlank() && v.isNotBlank()) hb.add(k, v)
                    }
                }
            }
            if (!hasUa) hb.add("User-Agent", "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36")
            val req = Request.Builder().url(url).headers(hb.build()).get().build()
            httpClient.newCall(req).execute().use { resp ->
                val code = resp.code
                val ct = resp.header("Content-Type")?.substringBefore(';')?.trim()?.lowercase().orEmpty()
                if (code !in setOf(200, 206)) {
                    return JSONObject().put("verified", false).put("reason", "loopback_http_$code").put("status", code).put("bytes", 0)
                }
                val stream = resp.body.byteStream()
                val buf = ByteArray(65536)
                val out = java.io.ByteArrayOutputStream()
                while (out.size() < maxBytes) {
                    val n = stream.read(buf, 0, minOf(buf.size, maxBytes - out.size()))
                    if (n <= 0) break
                    out.write(buf, 0, n)
                    if (out.size() >= 65536) break
                }
                val data = out.toByteArray()
                val headStr = String(data, 0, minOf(data.size, 512), Charsets.UTF_8).trimStart()
                val fmt = when {
                    data.size >= 12 && (String(data, 0, minOf(data.size, 64), Charsets.ISO_8859_1).let { "ftyp" in it || "moov" in it || "moof" in it || "styp" in it }) -> "mp4(local)"
                    data.size >= 4 && data[0] == 0x1A.toByte() && data[1] == 0x45.toByte() && data[2] == 0xDF.toByte() && data[3] == 0xA3.toByte() -> "mkv/webm(local)"
                    data.isNotEmpty() && data[0] == 0x47.toByte() && (data.size < 189 || data[188] == 0x47.toByte()) -> "mpeg-ts(local)"
                    headStr.startsWith("#EXTM3U") -> "hls(local)"
                    "<MPD" in headStr -> "dash-mpd(local)"
                    else -> null
                }
                if (fmt != null) {
                    JSONObject().put("verified", true).put("format", fmt).put("status", code).put("content_type", ct).put("bytes", data.size)
                } else {
                    JSONObject().put("verified", false).put("reason", "loopback_not_video_header").put("status", code).put("content_type", ct).put("bytes", data.size)
                }
            }
        } catch (t: Throwable) {
            JSONObject().put("verified", false).put("reason", "loopback_${t.javaClass.simpleName}").put("bytes", 0)
        }
    }

    private fun invokeJson(client: ExtensionHostClient, operation: String, pkg: String, sourceId: String = "", payload: JSONObject = JSONObject(), extra: JSONObject = JSONObject()): JSONObject {
        val request = JSONObject()
            .put("operationId", UUID.randomUUID().toString())
            .put("operation", operation)
            .put("pkg", pkg)
            .put("sourceId", sourceId)
            .put("payload", payload)
        extra.keys().forEach { key -> request.put(key, extra.get(key)) }
        val raw = client.invoke(request.toString())
        return runCatching { JSONObject(raw) }.getOrElse {
            JSONObject().put("ok", false).put("code", "invalid_ipc_json").put("type", it.javaClass.simpleName)
        }
    }

    private fun stepSummary(resp: JSONObject, countKey: String? = null, extraCount: Int? = null): JSONObject {
        val out = JSONObject().put("ok", resp.optBoolean("ok"))
        if (!resp.optBoolean("ok")) {
            out.put("code", resp.optString("code", "unknown"))
            out.put("type", resp.optString("type", ""))
        } else if (extraCount != null) {
            out.put("count", extraCount)
        } else if (countKey != null) {
            val res = resp.opt("result")
            val count = when (res) {
                is JSONArray -> res.length()
                is JSONObject -> (res.optJSONArray(countKey)?.length() ?: 0)
                else -> 0
            }
            out.put("count", count)
        }
        return out
    }

    @Test
    fun audit_yuzono_batch() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Yuzono audit disabled", args.getString("yuzono_audit") == "true")

        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val packages = args.getString("yuzono_packages").orEmpty().split(',').map { it.trim() }.filter { it.isNotEmpty() }
        val torrentPkgs = args.getString("yuzono_torrent_pkgs").orEmpty().split(',').map { it.trim() }.filter { it.isNotEmpty() }.toSet()
        val runLive = args.getString("yuzono_run_live", "true") == "true"
        val maxSources = args.getString("yuzono_max_sources", "0").toIntOrNull() ?: 0
        val parallel = (args.getString("yuzono_parallel", "1").toIntOrNull() ?: 1).coerceIn(1, 5)
        val batch = args.getString("yuzono_batch", "b0")

        val outDir = context.getExternalFilesDir(null) ?: context.filesDir
        outDir.mkdirs()
        val outFile = File(outDir, "yuzono-audit-$batch.jsonl")
        val lines = java.util.Collections.synchronizedList(mutableListOf<String>())

        val clientLock = Any()
        var client = ExtensionHostClient(context, gateway = testGateway, timeoutMillis = 25_000L)
        fun currentClient(): ExtensionHostClient = synchronized(clientLock) { client }
        fun resetClient() = synchronized(clientLock) {
            runCatching { client.close() }
            client = ExtensionHostClient(context, gateway = testGateway, timeoutMillis = 25_000L)
        }

        try {
            val initialDiscover = runCatching { JSONObject(currentClient().discover()) }.getOrNull()
            val discoveredMap = mutableMapOf<String, JSONObject>()
            initialDiscover?.optJSONArray("result")?.let { arr ->
                for (i in 0 until arr.length()) {
                    val obj = arr.getJSONObject(i)
                    discoveredMap[obj.getString("pkg")] = obj
                }
            }

            // Trust and discover all packages in the batch up-front so parallel workers don't contend on trust/discover.
            val trustedLoadedMap = mutableMapOf<String, JSONObject>()
            val readyPackages = mutableListOf<String>()
            for (pkg in packages) {
                val desc = discoveredMap[pkg]
                if (desc == null) {
                    lines.add(JSONObject().put("pkg", pkg).put("batch", batch).put("outcome", "NOT_DISCOVERED").toString())
                    continue
                }
                if (!desc.optBoolean("compatible", false)) {
                    lines.add(
                        JSONObject().put("pkg", pkg).put("batch", batch)
                            .put("api", desc.optInt("api", -1)).put("compatible", false)
                            .put("version", desc.optString("version", ""))
                            .put("outcome", "INCOMPATIBLE_API").toString()
                    )
                    continue
                }
                val trustResp = invokeJson(
                    currentClient(), "trust", pkg,
                    extra = JSONObject().put("versionCode", desc.getString("versionCode")).put("signer", desc.getString("signer"))
                )
                if (!trustResp.optBoolean("ok")) {
                    lines.add(
                        JSONObject().put("pkg", pkg).put("batch", batch)
                            .put("outcome", "TRUST_FAILED")
                            .put("load_error", trustResp.optString("code") + ":" + trustResp.optString("type")).toString()
                    )
                    continue
                }
                readyPackages.add(pkg)
            }

            if (readyPackages.isNotEmpty()) {
                val afterTrust = runCatching { JSONObject(currentClient().discover()) }.getOrNull()
                afterTrust?.optJSONArray("result")?.let { arr ->
                    for (i in 0 until arr.length()) {
                        val obj = arr.getJSONObject(i)
                        trustedLoadedMap[obj.getString("pkg")] = obj
                    }
                }
            }

            fun auditOne(pkg: String) {
                val pkgRec = JSONObject().put("pkg", pkg).put("batch", batch)
                val tStart = System.currentTimeMillis()
                try {
                    val desc = discoveredMap[pkg]!!
                    pkgRec.put("api", desc.optInt("api", -1))
                    pkgRec.put("compatible", true)
                    pkgRec.put("version", desc.optString("version", ""))
                    val loadedDesc = trustedLoadedMap[pkg]
                    if (loadedDesc == null) {
                        pkgRec.put("outcome", "DISCOVER_LOST_AFTER_TRUST")
                        lines.add(pkgRec.toString())
                        return
                    }

                    val loadState = loadedDesc.optString("state", "")
                    pkgRec.put("load_state", loadState)
                    if (loadState != "loaded") {
                        pkgRec.put("outcome", "LOAD_FAILED").put("load_error", loadedDesc.optString("error", "unknown"))
                        lines.add(pkgRec.toString())
                        return
                    }

                    val c = currentClient()
                    val sources = loadedDesc.optJSONArray("sources") ?: JSONArray()
                    val allSources = (0 until sources.length()).map { sources.getJSONObject(it) }
                    val selectedSources = if (maxSources > 0 && allSources.size > maxSources) {
                        allSources.sortedBy { s ->
                            when (s.optString("lang", "").lowercase()) {
                                "fr" -> 0
                                "en" -> 1
                                "all" -> 2
                                else -> 3
                            }
                        }.take(maxSources)
                    } else {
                        allSources
                    }
                    val srcReports = JSONArray()
                    val isTorrent = pkg in torrentPkgs
                    var bestOutcome = "LOADED_NO_SOURCES"

                    for (src in selectedSources) {
                        val sid = src.getString("id")
                        val srcRec = JSONObject()
                            .put("id", sid)
                            .put("name", src.optString("name", ""))
                            .put("lang", src.optString("lang", ""))
                            .put("baseUrl", src.optString("baseUrl", ""))
                            .put("supportsLatest", src.optBoolean("supportsLatest", false))
                            .put("configurable", src.optBoolean("configurable", false))

                        val filtersResp = invokeJson(c, "filters", pkg, sid)
                        srcRec.put("filters", stepSummary(filtersResp, countKey = null, extraCount = if (filtersResp.optBoolean("ok")) (filtersResp.optJSONArray("result")?.length() ?: 0) else null))

                        if (src.optBoolean("configurable", false)) {
                            val prefResp = invokeJson(c, "preferences", pkg, sid)
                            srcRec.put("preferences", stepSummary(prefResp, countKey = null, extraCount = if (prefResp.optBoolean("ok")) (prefResp.optJSONArray("result")?.length() ?: 0) else null))
                        } else {
                            srcRec.put("preferences", JSONObject().put("ok", true).put("code", "skipped").put("count", 0))
                        }

                        var srcOutcome = if (srcRec.getJSONObject("filters").optBoolean("ok") && srcRec.getJSONObject("preferences").optBoolean("ok")) "METADATA_OK" else "METADATA_ERROR"

                        if (runLive) {
                            var popResp = invokeJson(c, "popular", pkg, sid, JSONObject().put("page", 1))
                            var popItems = popResp.optJSONObject("result")?.optJSONArray("results")
                            if ((!popResp.optBoolean("ok") || (popItems?.length() ?: 0) == 0) && src.optBoolean("supportsLatest", false)) {
                                val latestResp = invokeJson(c, "latest", pkg, sid, JSONObject().put("page", 1))
                                val latestItems = latestResp.optJSONObject("result")?.optJSONArray("results")
                                if (latestResp.optBoolean("ok") && (latestItems?.length() ?: 0) > 0) {
                                    popResp = latestResp
                                    popItems = latestItems
                                }
                            }
                            srcRec.put("popular", stepSummary(popResp, countKey = "results"))

                            var searchQuery = "naruto"
                            if (popResp.optBoolean("ok") && popItems != null && popItems.length() > 0) {
                                val firstAnime = popItems.getJSONObject(0)
                                val title = firstAnime.optString("title", "")
                                Regex("[A-Za-z0-9]{4,}").find(title)?.value?.let { searchQuery = it }
                                srcOutcome = "CATALOG_OK"

                                var detailResp = invokeJson(c, "detail", pkg, sid, JSONObject().put("anime", firstAnime))
                                var episodes = detailResp.optJSONObject("result")?.optJSONArray("episodes")
                                val seasons = detailResp.optJSONObject("result")?.optJSONArray("seasons")
                                if (detailResp.optBoolean("ok") && (episodes?.length() ?: 0) == 0 && seasons != null && seasons.length() > 0) {
                                    detailResp = invokeJson(c, "detail", pkg, sid, JSONObject().put("anime", seasons.getJSONObject(0)))
                                    episodes = detailResp.optJSONObject("result")?.optJSONArray("episodes")
                                }
                                srcRec.put("detail", stepSummary(detailResp, countKey = "episodes"))

                                if (detailResp.optBoolean("ok") && episodes != null && episodes.length() > 0) {
                                    srcOutcome = "DETAIL_OK"
                                    if (!isTorrent) {
                                        val firstEp = episodes.getJSONObject(0)
                                        val hostersResp = invokeJson(c, "hosters", pkg, sid, firstEp)
                                        val hostersArr = hostersResp.optJSONArray("result")
                                        srcRec.put("hosters", stepSummary(hostersResp, extraCount = if (hostersResp.optBoolean("ok")) (hostersArr?.length() ?: 0) else null))

                                        if (hostersResp.optBoolean("ok") && hostersArr != null && hostersArr.length() > 0) {
                                            var vArr: JSONArray? = null
                                            val maxHosters = minOf(hostersArr.length(), 3)
                                            for (hIdx in 0 until maxHosters) {
                                                val hoster = hostersArr.getJSONObject(hIdx)
                                                val preVideos = hoster.optJSONArray("videoList")
                                                val candArr: JSONArray? = if (preVideos != null && preVideos.length() > 0 && !hoster.optBoolean("lazy", false)) {
                                                    srcRec.put("videos", JSONObject().put("ok", true).put("count", preVideos.length()))
                                                    preVideos
                                                } else {
                                                    val videosResp = invokeJson(c, "videos", pkg, sid, hoster)
                                                    val arr = videosResp.optJSONArray("result")
                                                    srcRec.put("videos", stepSummary(videosResp, extraCount = if (videosResp.optBoolean("ok")) (arr?.length() ?: 0) else null))
                                                    if (videosResp.optBoolean("ok")) arr else null
                                                }
                                                if (candArr != null && candArr.length() > 0) {
                                                    vArr = candArr
                                                    break
                                                }
                                            }
                                            if (vArr != null && vArr.length() > 0) {
                                                srcOutcome = "VIDEOS_OK"
                                                val maxTry = minOf(vArr.length(), 2)
                                                for (vIdx in 0 until maxTry) {
                                                    val rawVid = vArr.getJSONObject(vIdx)
                                                    val resolvedResp = invokeJson(c, "resolve_video", pkg, sid, rawVid)
                                                    val finalVid = if (resolvedResp.optBoolean("ok")) resolvedResp.optJSONObject("result") ?: rawVid else rawVid
                                                    val vUrl = finalVid.optString("videoUrl", "").ifBlank { finalVid.optString("url", "") }.replace("\\/", "/")
                                                    if (vUrl.startsWith("http://") || vUrl.startsWith("https://")) {
                                                        val hdrsArr = finalVid.optJSONArray("headers") ?: JSONArray()
                                                        val rvObj = JSONObject()
                                                            .put("url", vUrl)
                                                            .put("title", finalVid.optString("videoTitle", ""))
                                                            .put("headers", hdrsArr)
                                                        if (vUrl.startsWith("http://127.0.0.1:") || vUrl.startsWith("http://localhost:")) {
                                                            rvObj.put("local_probe", probeLoopbackStream(vUrl, hdrsArr))
                                                        }
                                                        srcRec.put("resolved_video", rvObj)
                                                        break
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            val searchResp = invokeJson(c, "search", pkg, sid, JSONObject().put("page", 1).put("query", searchQuery))
                            srcRec.put("search", stepSummary(searchResp, countKey = "results"))
                        }

                        srcRec.put("outcome", srcOutcome)
                        srcReports.put(srcRec)
                        bestOutcome = srcOutcome
                    }

                    pkgRec.put("sources", srcReports)
                    pkgRec.put("outcome", if (sources.length() > 0) bestOutcome else "LOADED_NO_SOURCES")
                } catch (t: Throwable) {
                    pkgRec.put("outcome", "HARNESS_EXCEPTION").put("load_error", "${t.javaClass.simpleName}:${t.message}")
                    if (parallel == 1) resetClient()
                }
                pkgRec.put("ms", System.currentTimeMillis() - tStart)
                Log.i("YUZONO_AUDIT", "${pkgRec.optString("pkg")} -> ${pkgRec.optString("outcome")} (${pkgRec.optLong("ms")}ms)")
                lines.add(pkgRec.toString())
            }

            if (parallel <= 1) {
                for (pkg in readyPackages) auditOne(pkg)
            } else {
                val pool = Executors.newFixedThreadPool(parallel)
                try {
                    val futures = readyPackages.map { pkg -> pool.submit { auditOne(pkg) } }
                    futures.forEach { f -> runCatching { f.get() } }
                } finally {
                    pool.shutdownNow()
                }
            }

            outFile.writeText(lines.joinToString("\n", postfix = "\n"))
            Log.i("YUZONO_AUDIT", "Wrote ${lines.size} records to ${outFile.absolutePath}")
        } finally {
            runCatching { currentClient().close() }
            pipeExecutor.shutdownNow()
        }
    }
}
