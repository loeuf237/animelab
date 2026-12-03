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
        val batch = args.getString("yuzono_batch", "b0")

        val outDir = context.getExternalFilesDir(null) ?: context.filesDir
        outDir.mkdirs()
        val outFile = File(outDir, "yuzono-audit-$batch.jsonl")
        val lines = mutableListOf<String>()

        var client = ExtensionHostClient(context, gateway = testGateway, timeoutMillis = 25_000L)
        fun resetClient() {
            runCatching { client.close() }
            client = ExtensionHostClient(context, gateway = testGateway, timeoutMillis = 25_000L)
        }

        try {
            val initialDiscover = runCatching { JSONObject(client.discover()) }.getOrNull()
            val discoveredMap = mutableMapOf<String, JSONObject>()
            initialDiscover?.optJSONArray("result")?.let { arr ->
                for (i in 0 until arr.length()) {
                    val obj = arr.getJSONObject(i)
                    discoveredMap[obj.getString("pkg")] = obj
                }
            }

            for (pkg in packages) {
                val pkgRec = JSONObject().put("pkg", pkg).put("batch", batch)
                val tStart = System.currentTimeMillis()
                try {
                    val desc = discoveredMap[pkg]
                    if (desc == null) {
                        pkgRec.put("outcome", "NOT_DISCOVERED")
                        lines.add(pkgRec.toString())
                        continue
                    }
                    pkgRec.put("api", desc.optInt("api", -1))
                    pkgRec.put("compatible", desc.optBoolean("compatible", false))
                    pkgRec.put("version", desc.optString("version", ""))
                    if (!desc.optBoolean("compatible", false)) {
                        pkgRec.put("outcome", "INCOMPATIBLE_API")
                        lines.add(pkgRec.toString())
                        continue
                    }

                    val trustResp = invokeJson(
                        client, "trust", pkg,
                        extra = JSONObject().put("versionCode", desc.getString("versionCode")).put("signer", desc.getString("signer"))
                    )
                    if (!trustResp.optBoolean("ok")) {
                        pkgRec.put("outcome", "TRUST_FAILED").put("load_error", trustResp.optString("code") + ":" + trustResp.optString("type"))
                        lines.add(pkgRec.toString())
                        continue
                    }

                    val afterTrust = runCatching { JSONObject(client.discover()) }.getOrNull()
                    val loadedDesc = afterTrust?.optJSONArray("result")?.let { arr ->
                        (0 until arr.length()).map { arr.getJSONObject(it) }.firstOrNull { it.getString("pkg") == pkg }
                    }
                    if (loadedDesc == null) {
                        pkgRec.put("outcome", "DISCOVER_LOST_AFTER_TRUST")
                        resetClient()
                        lines.add(pkgRec.toString())
                        continue
                    }

                    val loadState = loadedDesc.optString("state", "")
                    pkgRec.put("load_state", loadState)
                    if (loadState != "loaded") {
                        pkgRec.put("outcome", "LOAD_FAILED").put("load_error", loadedDesc.optString("error", "unknown"))
                        lines.add(pkgRec.toString())
                        continue
                    }

                    val sources = loadedDesc.optJSONArray("sources") ?: JSONArray()
                    val srcReports = JSONArray()
                    val isTorrent = pkg in torrentPkgs
                    var bestOutcome = "LOADED_NO_SOURCES"

                    for (sIdx in 0 until sources.length()) {
                        val src = sources.getJSONObject(sIdx)
                        val sid = src.getString("id")
                        val srcRec = JSONObject()
                            .put("id", sid)
                            .put("name", src.optString("name", ""))
                            .put("lang", src.optString("lang", ""))
                            .put("baseUrl", src.optString("baseUrl", ""))
                            .put("supportsLatest", src.optBoolean("supportsLatest", false))
                            .put("configurable", src.optBoolean("configurable", false))

                        val filtersResp = invokeJson(client, "filters", pkg, sid)
                        srcRec.put("filters", stepSummary(filtersResp, countKey = null, extraCount = if (filtersResp.optBoolean("ok")) (filtersResp.optJSONArray("result")?.length() ?: 0) else null))

                        if (src.optBoolean("configurable", false)) {
                            val prefResp = invokeJson(client, "preferences", pkg, sid)
                            srcRec.put("preferences", stepSummary(prefResp, countKey = null, extraCount = if (prefResp.optBoolean("ok")) (prefResp.optJSONArray("result")?.length() ?: 0) else null))
                        } else {
                            srcRec.put("preferences", JSONObject().put("ok", true).put("code", "skipped").put("count", 0))
                        }

                        var srcOutcome = if (srcRec.getJSONObject("filters").optBoolean("ok") && srcRec.getJSONObject("preferences").optBoolean("ok")) "METADATA_OK" else "METADATA_ERROR"

                        if (runLive) {
                            var popResp = invokeJson(client, "popular", pkg, sid, JSONObject().put("page", 1))
                            var popItems = popResp.optJSONObject("result")?.optJSONArray("results")
                            if ((!popResp.optBoolean("ok") || (popItems?.length() ?: 0) == 0) && src.optBoolean("supportsLatest", false)) {
                                val latestResp = invokeJson(client, "latest", pkg, sid, JSONObject().put("page", 1))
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

                                var detailResp = invokeJson(client, "detail", pkg, sid, JSONObject().put("anime", firstAnime))
                                var episodes = detailResp.optJSONObject("result")?.optJSONArray("episodes")
                                val seasons = detailResp.optJSONObject("result")?.optJSONArray("seasons")
                                if (detailResp.optBoolean("ok") && (episodes?.length() ?: 0) == 0 && seasons != null && seasons.length() > 0) {
                                    detailResp = invokeJson(client, "detail", pkg, sid, JSONObject().put("anime", seasons.getJSONObject(0)))
                                    episodes = detailResp.optJSONObject("result")?.optJSONArray("episodes")
                                }
                                srcRec.put("detail", stepSummary(detailResp, countKey = "episodes"))

                                if (detailResp.optBoolean("ok") && episodes != null && episodes.length() > 0) {
                                    srcOutcome = "DETAIL_OK"
                                    if (!isTorrent) {
                                        val firstEp = episodes.getJSONObject(0)
                                        val hostersResp = invokeJson(client, "hosters", pkg, sid, firstEp)
                                        val hostersArr = hostersResp.optJSONArray("result")
                                        srcRec.put("hosters", stepSummary(hostersResp, extraCount = if (hostersResp.optBoolean("ok")) (hostersArr?.length() ?: 0) else null))

                                        if (hostersResp.optBoolean("ok") && hostersArr != null && hostersArr.length() > 0) {
                                            val firstHoster = hostersArr.getJSONObject(0)
                                            val preVideos = firstHoster.optJSONArray("videoList")
                                            if (preVideos != null && preVideos.length() > 0 && !firstHoster.optBoolean("lazy", false)) {
                                                srcRec.put("videos", JSONObject().put("ok", true).put("count", preVideos.length()))
                                                srcOutcome = "VIDEOS_OK"
                                            } else {
                                                val videosResp = invokeJson(client, "videos", pkg, sid, firstHoster)
                                                val vArr = videosResp.optJSONArray("result")
                                                srcRec.put("videos", stepSummary(videosResp, extraCount = if (videosResp.optBoolean("ok")) (vArr?.length() ?: 0) else null))
                                                if (videosResp.optBoolean("ok") && (vArr?.length() ?: 0) > 0) {
                                                    srcOutcome = "VIDEOS_OK"
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            val searchResp = invokeJson(client, "search", pkg, sid, JSONObject().put("page", 1).put("query", searchQuery))
                            srcRec.put("search", stepSummary(searchResp, countKey = "results"))
                        }

                        srcRec.put("outcome", srcOutcome)
                        srcReports.put(srcRec)
                        bestOutcome = srcOutcome
                    }

                    pkgRec.put("sources", srcReports)
                    pkgRec.put("outcome", if (sources.length() > 0) bestOutcome else "LOADED_NO_SOURCES")
                    if (bestOutcome == "DISCOVER_LOST_AFTER_TRUST") resetClient()
                } catch (t: Throwable) {
                    pkgRec.put("outcome", "HARNESS_EXCEPTION").put("load_error", "${t.javaClass.simpleName}:${t.message}")
                    resetClient()
                }
                pkgRec.put("ms", System.currentTimeMillis() - tStart)
                Log.i("YUZONO_AUDIT", "${pkgRec.optString("pkg")} -> ${pkgRec.optString("outcome")} (${pkgRec.optLong("ms")}ms)")
                lines.add(pkgRec.toString())
            }

            outFile.writeText(lines.joinToString("\n", postfix = "\n"))
            Log.i("YUZONO_AUDIT", "Wrote ${lines.size} records to ${outFile.absolutePath}")
        } finally {
            runCatching { client.close() }
            pipeExecutor.shutdownNow()
        }
    }
}
