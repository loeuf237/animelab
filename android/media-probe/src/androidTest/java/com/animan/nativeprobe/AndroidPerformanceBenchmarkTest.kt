package com.animan.nativeprobe

import android.app.ActivityManager
import android.content.Context
import android.media.MediaCodecInfo
import android.media.MediaCodecList
import android.net.Uri
import android.os.Build
import android.os.Debug
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.animan.app.CryptoBridge
import com.animan.app.EngineHost
import com.animan.app.MediaBridge
import com.animan.app.NativeHooks
import com.animan.app.StorageAccess
import com.arthenica.ffmpegkit.FFmpegKitConfig
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.Base64
import java.util.Collections
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.Future
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import javax.crypto.Cipher
import javax.crypto.spec.IvParameterSpec
import javax.crypto.spec.SecretKeySpec
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.roundToLong

@RunWith(AndroidJUnit4::class)
class AndroidPerformanceBenchmarkTest {

    private val clkTck: Long by lazy {
        runCatching { Os.sysconf(OsConstants._SC_CLK_TCK) }.getOrDefault(100L).coerceAtLeast(1L)
    }

    private fun readProcessCpuTicks(): Long {
        val text = File("/proc/self/stat").readText()
        val endParen = text.lastIndexOf(')')
        if (endParen < 0 || endParen + 2 >= text.length) return 0L
        val fields = text.substring(endParen + 2).trim().split(Regex("\\s+"))
        // Field 14 (utime) -> index 11, Field 15 (stime) -> index 12
        val utime = fields.getOrNull(11)?.toLongOrNull() ?: 0L
        val stime = fields.getOrNull(12)?.toLongOrNull() ?: 0L
        return utime + stime
    }

    private fun sampleTaskNiceValues(): JSONObject {
        val dir = File("/proc/self/task")
        val niceValues = mutableListOf<Int>()
        val names = mutableListOf<String>()
        dir.listFiles()?.forEach { tidDir ->
            runCatching {
                val statText = File(tidDir, "stat").readText()
                val startParen = statText.indexOf('(')
                val endParen = statText.lastIndexOf(')')
                if (startParen >= 0 && endParen > startParen) {
                    val comm = statText.substring(startParen + 1, endParen)
                    val fields = statText.substring(endParen + 2).trim().split(Regex("\\s+"))
                    // Field 19 (nice) -> index 16
                    val nice = fields.getOrNull(16)?.toIntOrNull()
                    if (nice != null) {
                        niceValues.add(nice)
                        if (comm.contains("Animan", ignoreCase = true) ||
                            comm.contains("ffmpeg", ignoreCase = true) ||
                            comm.contains("x264", ignoreCase = true) ||
                            nice != 0
                        ) {
                            names.add("$comm:$nice")
                        }
                    }
                }
            }
        }
        val counts = JSONObject()
        niceValues.groupingBy { it }.eachCount().toSortedMap().forEach { (k, v) ->
            counts.put(k.toString(), v)
        }
        return JSONObject()
            .put("totalThreads", niceValues.size)
            .put("niceDistribution", counts)
            .put("notableThreads", JSONArray(names.take(16)))
    }

    private data class BenchOutcome(val metrics: JSONObject, val ok: Boolean, val detail: String = "")

    private fun measureTask(
        name: String,
        threadPriority: Int?,
        powerManager: PowerManager,
        sampleNiceMidRun: Boolean = false,
        block: () -> Pair<Boolean, String>
    ): JSONObject {
        val mainHandler = Handler(Looper.getMainLooper())
        val stopMonitor = AtomicBoolean(false)
        val mainLatenciesMs = Collections.synchronizedList(mutableListOf<Double>())
        val niceSamples = Collections.synchronizedList(mutableListOf<JSONObject>())

        val monitorThread = Thread({
            while (!stopMonitor.get()) {
                val latch = CountDownLatch(1)
                val postedAt = SystemClock.elapsedRealtimeNanos()
                var execMs = -1.0
                val posted = mainHandler.post {
                    execMs = (SystemClock.elapsedRealtimeNanos() - postedAt) / 1_000_000.0
                    latch.countDown()
                }
                if (posted) {
                    if (latch.await(1500, TimeUnit.MILLISECONDS) && execMs >= 0.0) {
                        mainLatenciesMs.add(execMs)
                    } else {
                        mainLatenciesMs.add(1500.0)
                    }
                }
                try {
                    Thread.sleep(16)
                } catch (_: InterruptedException) {
                    break
                }
            }
        }, "BenchUiMonitor").apply { isDaemon = true }

        val samplerThread = if (sampleNiceMidRun) {
            Thread({
                var count = 0
                while (!stopMonitor.get() && count < 6) {
                    try {
                        Thread.sleep(250)
                    } catch (_: InterruptedException) {
                        break
                    }
                    if (!stopMonitor.get()) {
                        niceSamples.add(sampleTaskNiceValues())
                        count++
                    }
                }
            }, "BenchNiceSampler").apply { isDaemon = true }
        } else null

        val nativeBefore = Debug.getNativeHeapAllocatedSize()
        val thermalBefore = powerManager.currentThermalStatus
        val cpuBefore = readProcessCpuTicks()
        val wallStartNs = SystemClock.elapsedRealtimeNanos()
        monitorThread.start()
        samplerThread?.start()

        val prevPrio = runCatching { Process.getThreadPriority(Process.myTid()) }.getOrNull()
        var ok = false
        var detail = ""
        try {
            if (threadPriority != null) {
                Process.setThreadPriority(threadPriority)
                MediaBridge.setWorkerPriority(threadPriority.coerceIn(Process.THREAD_PRIORITY_DEFAULT, Process.THREAD_PRIORITY_LOWEST))
            } else {
                MediaBridge.setWorkerPriority(Process.THREAD_PRIORITY_BACKGROUND)
            }
            val result = block()
            ok = result.first
            detail = result.second
        } catch (t: Throwable) {
            ok = false
            detail = "${t.javaClass.simpleName}: ${t.message}"
        } finally {
            MediaBridge.setWorkerPriority(Process.THREAD_PRIORITY_BACKGROUND)
            if (threadPriority != null && prevPrio != null) {
                runCatching { Process.setThreadPriority(prevPrio) }
            }
        }

        val wallMs = max(1.0, (SystemClock.elapsedRealtimeNanos() - wallStartNs) / 1_000_000.0)
        val cpuAfter = readProcessCpuTicks()
        stopMonitor.set(true)
        monitorThread.join(1000)
        samplerThread?.join(500)

        val nativeAfter = Debug.getNativeHeapAllocatedSize()
        val thermalAfter = powerManager.currentThermalStatus
        val cpuTimeMs = max(0L, cpuAfter - cpuBefore) * 1000.0 / clkTck.toDouble()
        val cpuTotalPercent = (cpuTimeMs / wallMs) * 100.0
        val cores = Runtime.getRuntime().availableProcessors().coerceAtLeast(1)
        val cpuDevicePercent = cpuTotalPercent / cores.toDouble()

        val sorted = synchronized(mainLatenciesMs) { mainLatenciesMs.sorted() }
        val avgUiMs = if (sorted.isEmpty()) 0.0 else sorted.average()
        val p95UiMs = if (sorted.isEmpty()) 0.0 else sorted[((sorted.size - 1) * 0.95).toInt()]
        val maxUiMs = sorted.lastOrNull() ?: 0.0
        val jank16 = sorted.count { it > 16.6 }
        val jank32 = sorted.count { it > 32.0 }

        val obj = JSONObject()
            .put("name", name)
            .put("ok", ok)
            .put("detail", detail.take(400))
            .put("threadPriorityRequested", threadPriority ?: JSONObject.NULL)
            .put("wallMs", (wallMs * 10.0).roundToLong() / 10.0)
            .put("cpuTimeMs", (cpuTimeMs * 10.0).roundToLong() / 10.0)
            .put("cpuTotalPercent", (cpuTotalPercent * 10.0).roundToLong() / 10.0)
            .put("cpuDevicePercent", (cpuDevicePercent * 10.0).roundToLong() / 10.0)
            .put("mainThreadSamples", sorted.size)
            .put("mainThreadAvgMs", (avgUiMs * 100.0).roundToLong() / 100.0)
            .put("mainThreadP95Ms", (p95UiMs * 100.0).roundToLong() / 100.0)
            .put("mainThreadMaxMs", (maxUiMs * 100.0).roundToLong() / 100.0)
            .put("mainThreadJankOver16ms", jank16)
            .put("mainThreadJankOver32ms", jank32)
            .put("nativeHeapDeltaBytes", nativeAfter - nativeBefore)
            .put("thermalBefore", thermalBefore)
            .put("thermalAfter", thermalAfter)
        if (niceSamples.isNotEmpty()) {
            obj.put("midRunThreadNice", niceSamples.last())
        }
        return obj
    }

    private fun runFfmpeg(vararg args: String, timeoutMs: Int = 240_000): JSONObject {
        return JSONObject(MediaBridge.execute("ffmpeg", JSONArray(args.toList()).toString(), timeoutMs))
    }

    private fun parseCapabilityList(stdout: String): List<String> {
        val items = mutableListOf<String>()
        val regex = Regex("""^\s*[A-Z.]{2,8}\s+([a-zA-Z0-9_]+)\s""")
        stdout.lineSequence().forEach { line ->
            regex.find(line)?.groupValues?.getOrNull(1)?.let { items.add(it) }
        }
        return items.distinct().sorted()
    }

    private fun sha256File(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buf = ByteArray(1024 * 1024)
        FileInputStream(file).use { input ->
            while (true) {
                val n = input.read(buf)
                if (n <= 0) break
                digest.update(buf, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    private fun writeSegmentStream(
        payload: ByteArray,
        target: File,
        doFsync: Boolean,
        hashDuringWrite: Boolean,
        bufferSize: Int = 65536
    ): String? {
        val digest = if (hashDuringWrite) MessageDigest.getInstance("SHA-256") else null
        val buf = ByteArray(bufferSize)
        ByteArrayInputStream(payload).use { input ->
            FileOutputStream(target).use { fos ->
                while (true) {
                    val n = input.read(buf)
                    if (n <= 0) break
                    fos.write(buf, 0, n)
                    digest?.update(buf, 0, n)
                }
                fos.flush()
                if (doFsync) fos.fd.sync()
            }
        }
        return digest?.digest()?.joinToString("") { "%02x".format(it) }
    }

    @Test
    fun runPerformanceBenchmarks() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        EngineHost.context = context
        StorageAccess.useDownloads()

        val power = context.getSystemService(Context.POWER_SERVICE) as PowerManager
        val activityManager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memInfo = ActivityManager.MemoryInfo()
        activityManager.getMemoryInfo(memInfo)

        val root = File(context.cacheDir, "perf-bench").apply {
            deleteRecursively()
            mkdirs()
        }
        val privateDownloads = File(context.filesDir, "downloads").apply { mkdirs() }
        val exportedUris = mutableListOf<Uri>()

        try {
            // 1. Environment & Capabilities
            val cpuCores = Runtime.getRuntime().availableProcessors()
            val cpuInfoProcessors = runCatching {
                File("/proc/cpuinfo").readLines().count { it.startsWith("processor") }
            }.getOrDefault(cpuCores)

            // Ensure fontconfig is initialized via HardsubProbe first
            val probeDir = File(root, "hardsub-init").apply { mkdirs() }
            val hardsubProbe = JSONObject(MediaBridge.probeHardsub(probeDir.path))
            FFmpegKitConfig.setFontDirectory(context, "/system/fonts", null)

            val hwaccelsOut = runFfmpeg("-hide_banner", "-hwaccels").optString("stdout")
            val hwaccels = hwaccelsOut.lineSequence()
                .map { it.trim() }
                .filter { it.isNotEmpty() && !it.startsWith("Hardware acceleration") }
                .toList()
            val encoders = parseCapabilityList(runFfmpeg("-hide_banner", "-encoders").optString("stdout"))
            val decoders = parseCapabilityList(runFfmpeg("-hide_banner", "-decoders").optString("stdout"))
            val filters = parseCapabilityList(runFfmpeg("-hide_banner", "-filters").optString("stdout"))

            val mediaCodecReport = JSONArray()
            MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos.forEach { info: MediaCodecInfo ->
                val types = info.supportedTypes.joinToString(",")
                if (types.contains("avc", ignoreCase = true) ||
                    types.contains("hevc", ignoreCase = true) ||
                    types.contains("vp9", ignoreCase = true) ||
                    types.contains("av01", ignoreCase = true)
                ) {
                    mediaCodecReport.put(
                        JSONObject()
                            .put("name", info.name)
                            .put("isEncoder", info.isEncoder)
                            .put("types", types)
                            .put("isHardwareAccelerated", info.isHardwareAccelerated)
                            .put("isSoftwareOnly", info.isSoftwareOnly)
                            .put("isVendor", info.isVendor)
                    )
                }
            }

            val envObj = JSONObject()
                .put("api", Build.VERSION.SDK_INT)
                .put("release", Build.VERSION.RELEASE)
                .put("abi", Build.SUPPORTED_ABIS.firstOrNull() ?: "unknown")
                .put("supportedAbis", JSONArray(Build.SUPPORTED_ABIS.toList()))
                .put("availableProcessors", cpuCores)
                .put("procCpuInfoProcessors", cpuInfoProcessors)
                .put("totalMemMB", memInfo.totalMem / (1024 * 1024))
                .put("availMemMB", memInfo.availMem / (1024 * 1024))
                .put("pageSize", Os.sysconf(OsConstants._SC_PAGESIZE))
                .put("thermalInitial", power.currentThermalStatus)
                .put("hardsubProbe", hardsubProbe)

            val capsObj = JSONObject()
                .put("ffmpegVersion", FFmpegKitConfig.getFFmpegVersion())
                .put("hwaccels", JSONArray(hwaccels))
                .put("hasH264MediaCodecEncoder", "h264_mediacodec" in encoders)
                .put("hasHevcMediaCodecEncoder", "hevc_mediacodec" in encoders)
                .put("hasH264MediaCodecDecoder", "h264_mediacodec" in decoders)
                .put("hasLibx264", "libx264" in encoders)
                .put("hasLibx265", "libx265" in encoders)
                .put("hasSubtitlesFilter", "subtitles" in filters)
                .put("hasAssFilter", "ass" in filters)
                .put("hasOpenClFilter", filters.any { it.contains("opencl", ignoreCase = true) })
                .put("hasVulkanFilter", filters.any { it.contains("vulkan", ignoreCase = true) })
                .put("encoderCount", encoders.size)
                .put("decoderCount", decoders.size)
                .put("filterCount", filters.size)
                .put("androidMediaCodecs", mediaCodecReport)

            // 2. Prepare synthetic fixtures
            val fontsDir = File(root, "fonts").apply { mkdirs() }
            val sysFont = File(hardsubProbe.optString("fontPath", "/system/fonts/Roboto-Regular.ttf"))
                .takeIf { it.isFile } ?: File("/system/fonts/Roboto-Regular.ttf")
            sysFont.copyTo(File(fontsDir, "bench.ttf"), overwrite = true)

            val assFile = File(root, "bench.ass").apply {
                writeText(
                    """
                    [Script Info]
                    Title: AnimeLab Benchmark
                    ScriptType: v4.00+
                    PlayResX: 1280
                    PlayResY: 720

                    [V4+ Styles]
                    Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
                    Style: Default,${sysFont.nameWithoutExtension},42,&H00FFFFFF,&H000000FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,2.5,1,2,24,24,28,1

                    [Events]
                    Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
                    Dialogue: 0,0:00:00.20,0:00:03.20,Default,,0,0,0,,AnimeLab Hardsub Benchmark - Ligne 1
                    Dialogue: 0,0:00:03.30,0:00:06.60,Default,,0,0,0,,{\i1}Style ASS{\i0} et polices embarquées
                    Dialogue: 0,0:00:06.70,0:00:09.80,Default,,0,0,0,,Mesure CPU / Priorité / Fluidité UI
                    """.trimIndent()
                )
            }
            val srtFile = File(root, "bench.srt").apply {
                writeText("1\n00:00:00,200 --> 00:00:04,500\nAnimeLab Subtitle Track 1\n\n2\n00:00:05,000 --> 00:00:09,500\nSubtitle Track 2\n")
            }
            val vttFile = File(root, "bench.vtt").apply {
                writeText("WEBVTT\n\n00:00:00.200 --> 00:00:04,500\nAnimeLab WebVTT Track\n\n00:00:05.000 --> 00:00:09,500\nConverted cleanly to SRT\n")
            }

            fun esc(f: File): String {
                val first = f.canonicalPath.flatMap { if (it in "\\': \t\n") listOf('\\', it) else listOf(it) }.joinToString("")
                return first.flatMap { if (it in "\\'[],; \t\n") listOf('\\', it) else listOf(it) }.joinToString("")
            }

            val clip720 = File(root, "clip_720p.mp4")
            val r720 = runFfmpeg(
                "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=24",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                "-t", "10", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-c:a", "aac", clip720.path
            )
            assertTrue("720p fixture failed: $r720", r720.getInt("returncode") == 0 && clip720.length() > 10_000)

            val clip1080 = File(root, "clip_1080p.mp4")
            val r1080 = runFfmpeg(
                "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=24",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                "-t", "10", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-c:a", "aac", clip1080.path
            )
            assertTrue("1080p fixture failed: $r1080", r1080.getInt("returncode") == 0 && clip1080.length() > 10_000)

            // 1s ~250KB MPEG-TS segment for HLS concat + episode I/O benchmarks
            val baseSeg = File(root, "seg_base.ts")
            val rSeg = runFfmpeg(
                "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=24",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                "-t", "1", "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "2M",
                "-maxrate", "2M", "-bufsize", "1M", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-f", "mpegts", baseSeg.path
            )
            assertTrue("TS fixture failed: $rSeg", rSeg.getInt("returncode") == 0 && baseSeg.length() > 50_000)
            val baseSegBytes = baseSeg.readBytes()

            // 3. Hardsub CPU & Priority Benchmarks
            val hardsubResults = JSONArray()
            val vfAss = "subtitles=filename=${esc(assFile)}:fontsdir=${esc(fontsDir)}"

            data class HardsubSpec(
                val id: String,
                val input: File,
                val preset: String,
                val threads: Int,
                val filterThreads: Int,
                val priority: Int?,
                val clipSeconds: Double = 10.0,
                val codec: String = "libx264",
                val bitrate: String = "2500k"
            )

            val specs = mutableListOf(
                HardsubSpec("baseline_720p_veryfast_t1_nice0", clip720, "veryfast", 1, 1, Process.THREAD_PRIORITY_DEFAULT),
                HardsubSpec("lot1_720p_cpu40_t2_nice16", clip720, "veryfast", 2, 1, 16),
                HardsubSpec("lot1_720p_cpu80_t3_nice10", clip720, "veryfast", 3, 1, Process.THREAD_PRIORITY_BACKGROUND),
                HardsubSpec("lot1_720p_cpu100_t4_nice0", clip720, "veryfast", 4, 2, Process.THREAD_PRIORITY_DEFAULT),
                HardsubSpec("baseline_1080p_veryfast_t1_nice0", clip1080, "veryfast", 1, 1, Process.THREAD_PRIORITY_DEFAULT),
                HardsubSpec("lot1_1080p_cpu80_t3_nice10", clip1080, "veryfast", 3, 1, Process.THREAD_PRIORITY_BACKGROUND)
            )
            if ("h264_mediacodec" in encoders) {
                specs.add(HardsubSpec("lot2_720p_mediacodec_2500k_nice10", clip720, "veryfast", 3, 1, Process.THREAD_PRIORITY_BACKGROUND, codec = "h264_mediacodec", bitrate = "2500k"))
                specs.add(HardsubSpec("lot2_1080p_mediacodec_4500k_nice10", clip1080, "veryfast", 3, 1, Process.THREAD_PRIORITY_BACKGROUND, codec = "h264_mediacodec", bitrate = "4500k"))
            }

            specs.forEach { spec ->
                val outFile = File(root, "${spec.id}.mp4")
                val m = measureTask(spec.id, spec.priority, power, sampleNiceMidRun = true) {
                    val cmd = mutableListOf(
                        "-v", "error", "-y", "-i", spec.input.path,
                        "-vf", vfAss,
                        "-c:v", spec.codec
                    )
                    if (spec.codec == "libx264") {
                        cmd += listOf("-crf", "20", "-preset", spec.preset, "-pix_fmt", "yuv420p")
                    } else {
                        cmd += listOf("-b:v", spec.bitrate, "-pix_fmt", "yuv420p")
                    }
                    cmd += listOf(
                        "-threads", spec.threads.toString(),
                        "-filter_threads", spec.filterThreads.toString(),
                        "-c:a", "copy", "-sn", "-movflags", "+faststart",
                        outFile.path
                    )
                    val res = runFfmpeg(*cmd.toTypedArray(), timeoutMs = 240_000)
                    val ok = !res.optBoolean("timedOut") && res.optInt("returncode", -1) == 0 && outFile.length() > 1000
                    Pair(ok, if (ok) "size=${outFile.length()}" else res.optString("stderr"))
                }
                val wallSec = m.getDouble("wallMs") / 1000.0
                val fps = if (wallSec > 0) (spec.clipSeconds * 24.0) / wallSec else 0.0
                val speed = if (wallSec > 0) spec.clipSeconds / wallSec else 0.0
                m.put("outputBytes", if (outFile.isFile) outFile.length() else 0L)
                m.put("effectiveFps", (fps * 100.0).roundToLong() / 100.0)
                m.put("realtimeMultiplier", (speed * 100.0).roundToLong() / 100.0)
                hardsubResults.put(m)
                outFile.delete()
            }

            // 4. Download, AES-128, HLS Assembly, Subtitle Soft-Mux & I/O Benchmarks
            val pipelineResults = JSONArray()
            val segPayload = ByteArray(256 * 1024) { (it * 31 % 251).toByte() }
            val segCount = 100

            // 4a. Legacy sequential HLS write (16 KiB buffer + 100x fsync + second-pass SHA256 + json)
            val seqDir = File(root, "hls_seq").apply { mkdirs() }
            pipelineResults.put(measureTask("hls_100seg_legacy_16k_fsync_2pass_sha256", Process.THREAD_PRIORITY_DEFAULT, power) {
                var totalBytes = 0L
                for (i in 0 until segCount) {
                    val tmp = File(seqDir, "seg_%05d.tmp".format(i))
                    val dst = File(seqDir, "seg_%05d.ts".format(i))
                    writeSegmentStream(segPayload, tmp, doFsync = true, hashDuringWrite = false, bufferSize = 16384)
                    check(tmp.renameTo(dst))
                    val digest = sha256File(dst)
                    File(seqDir, "seg_%05d.json".format(i)).writeText("{\"size\":${dst.length()},\"sha256\":\"$digest\"}")
                    totalBytes += dst.length()
                }
                Pair(totalBytes == segPayload.size.toLong() * segCount, "bytes=$totalBytes")
            })
            seqDir.deleteRecursively()

            // 4b. Lot 1 sequential HLS write (64 KiB buffer + streaming SHA-256, no per-segment fsync, same per-segment .json resume format)
            val lot1HlsDir = File(root, "hls_lot1").apply { mkdirs() }
            pipelineResults.put(measureTask("hls_100seg_lot1_64k_streaming_sha256_nofsync", Process.THREAD_PRIORITY_BACKGROUND, power) {
                var totalBytes = 0L
                for (i in 0 until segCount) {
                    val tmp = File(lot1HlsDir, "seg_%05d.tmp".format(i))
                    val dst = File(lot1HlsDir, "seg_%05d.ts".format(i))
                    val digest = writeSegmentStream(segPayload, tmp, doFsync = false, hashDuringWrite = true, bufferSize = 65536)!!
                    check(tmp.renameTo(dst))
                    File(lot1HlsDir, "seg_%05d.json".format(i)).writeText("{\"size\":${dst.length()},\"sha256\":\"$digest\"}")
                    totalBytes += dst.length()
                }
                Pair(totalBytes == segPayload.size.toLong() * segCount, "bytes=$totalBytes")
            })
            lot1HlsDir.deleteRecursively()

            // 4c. AES-128 Decryption: Base64 CryptoBridge.decrypt vs Lot 1 CryptoBridge.decryptBytes
            val aesKey = "0123456789abcdef".toByteArray()
            val aesIv = ByteArray(16)
            val encCipher = Cipher.getInstance("AES/CBC/PKCS5Padding").apply {
                init(Cipher.ENCRYPT_MODE, SecretKeySpec(aesKey, "AES"), IvParameterSpec(aesIv))
            }
            val encryptedSeg = encCipher.doFinal(segPayload)
            val keyB64 = Base64.getEncoder().encodeToString(aesKey)
            val ivB64 = Base64.getEncoder().encodeToString(aesIv)

            pipelineResults.put(measureTask("aes128_100seg_legacy_base64", Process.THREAD_PRIORITY_DEFAULT, power) {
                var decryptedBytes = 0L
                repeat(segCount) {
                    val b64In = Base64.getEncoder().encodeToString(encryptedSeg)
                    val b64Out = CryptoBridge.decrypt(b64In, keyB64, ivB64, true)
                    decryptedBytes += Base64.getDecoder().decode(b64Out).size
                }
                Pair(decryptedBytes == segPayload.size.toLong() * segCount, "bytes=$decryptedBytes")
            })

            pipelineResults.put(measureTask("aes128_100seg_lot1_direct_bytes", Process.THREAD_PRIORITY_BACKGROUND, power) {
                var decryptedBytes = 0L
                repeat(segCount) {
                    decryptedBytes += CryptoBridge.decryptBytes(encryptedSeg, aesKey, aesIv, true).size
                }
                Pair(decryptedBytes == segPayload.size.toLong() * segCount, "bytes=$decryptedBytes")
            })

            // 4d. HLS Concat Remux (100 real MPEG-TS segments -> ~25 MB 100s MP4)
            val realSegDir = File(root, "hls_real").apply { mkdirs() }
            val concatList = File(realSegDir, "concat_list.txt")
            val listText = StringBuilder()
            for (i in 0 until segCount) {
                val sf = File(realSegDir, "seg_%05d.ts".format(i))
                sf.writeBytes(baseSegBytes)
                listText.append("file '${sf.name}'\n")
            }
            concatList.writeText(listText.toString())

            val episodeMp4 = File(root, "episode_100s.mp4")
            pipelineResults.put(measureTask("hls_concat_remux_100seg", Process.THREAD_PRIORITY_BACKGROUND, power) {
                val res = runFfmpeg(
                    "-v", "error", "-y",
                    "-f", "concat", "-safe", "0", "-i", concatList.path,
                    "-c", "copy", "-bsf:a", "aac_adtstoasc",
                    episodeMp4.path
                )
                val ok = !res.optBoolean("timedOut") && res.optInt("returncode", -1) == 0 && episodeMp4.length() > 1_000_000
                Pair(ok, if (ok) "size=${episodeMp4.length()}" else res.optString("stderr"))
            })
            realSegDir.deleteRecursively()

            // 4e. OutputProcessor ensure_master legacy copy+fsync+2xSHA256 vs Lot 1 single-pass copy+SHA256
            val masterDir = File(root, "master_io").apply { mkdirs() }
            pipelineResults.put(measureTask("ensure_master_legacy_copy_fsync_2pass_sha256", Process.THREAD_PRIORITY_DEFAULT, power) {
                val master = File(masterDir, "master.mp4")
                val buf = ByteArray(1024 * 1024)
                FileInputStream(episodeMp4).use { input ->
                    FileOutputStream(master).use { fos ->
                        while (true) {
                            val n = input.read(buf)
                            if (n <= 0) break
                            fos.write(buf, 0, n)
                        }
                        fos.flush()
                        fos.fd.sync()
                    }
                }
                val h1 = sha256File(master)
                val h2 = sha256File(episodeMp4)
                master.delete()
                Pair(h1 == h2, "size=${episodeMp4.length()}")
            })

            pipelineResults.put(measureTask("ensure_master_lot1_single_pass_copy_sha256", Process.THREAD_PRIORITY_BACKGROUND, power) {
                val master = File(masterDir, "master_lot1.mp4")
                val staging = File(masterDir, "master_lot1.partial")
                val digest = MessageDigest.getInstance("SHA-256")
                val buf = ByteArray(1024 * 1024)
                FileInputStream(episodeMp4).use { input ->
                    FileOutputStream(staging).use { fos ->
                        while (true) {
                            val n = input.read(buf)
                            if (n <= 0) break
                            fos.write(buf, 0, n)
                            digest.update(buf, 0, n)
                        }
                        fos.flush()
                    }
                }
                check(staging.renameTo(master))
                val h = digest.digest().joinToString("") { "%02x".format(it) }
                val ok = h.length == 64 && master.length() == episodeMp4.length()
                master.delete()
                Pair(ok, "size=${episodeMp4.length()}")
            })
            masterDir.deleteRecursively()

            // 4f. MKV Soft-Mux (1 subtitle ASS and 3 subtitles ASS+VTT->SRT+SRT)
            val mkv1 = File(root, "softmux_1sub.mkv")
            pipelineResults.put(measureTask("mkv_soft_mux_1sub", Process.THREAD_PRIORITY_BACKGROUND, power) {
                val res = runFfmpeg(
                    "-v", "error", "-y",
                    "-i", episodeMp4.path, "-i", assFile.path,
                    "-map", "0:v", "-map", "0:a", "-map", "1:s:0",
                    "-default_mode", "passthrough", "-c:v", "copy", "-c:a", "copy", "-c:s", "copy",
                    "-metadata:s:s:0", "language=fre", "-metadata:s:s:0", "title=VF/VOSTFR",
                    mkv1.path
                )
                val ok = !res.optBoolean("timedOut") && res.optInt("returncode", -1) == 0 && mkv1.length() > 1_000_000
                Pair(ok, if (ok) "size=${mkv1.length()}" else res.optString("stderr"))
            })

            val mkv3 = File(root, "softmux_3subs_and_font.mkv")
            pipelineResults.put(measureTask("mkv_soft_mux_3subs_and_font", Process.THREAD_PRIORITY_BACKGROUND, power) {
                val res = runFfmpeg(
                    "-v", "error", "-y",
                    "-i", episodeMp4.path, "-i", assFile.path, "-i", vttFile.path, "-i", srtFile.path,
                    "-map", "0:v", "-map", "0:a",
                    "-default_mode", "passthrough", "-c:v", "copy", "-c:a", "copy", "-c:s", "copy",
                    "-map", "1:s:0", "-metadata:s:s:0", "language=fre",
                    "-map", "2:s:0", "-c:s:1", "srt", "-metadata:s:s:1", "language=eng",
                    "-map", "3:s:0", "-metadata:s:s:2", "language=jpn",
                    "-attach", File(fontsDir, "bench.ttf").path,
                    "-metadata:s:t:0", "mimetype=application/x-truetype-font",
                    "-metadata:s:t:0", "filename=bench.ttf",
                    mkv3.path
                )
                val ok = !res.optBoolean("timedOut") && res.optInt("returncode", -1) == 0 && mkv3.length() > 1_000_000
                Pair(ok, if (ok) "size=${mkv3.length()}" else res.optString("stderr"))
            })

            // 4g. Post-mux verification: legacy unbounded vs Lot 1 -threads 3 nice 10 vs Lot 1 skip_decode (ffprobe-only)
            pipelineResults.put(measureTask("verify_3point_legacy_unbounded", Process.THREAD_PRIORITY_DEFAULT, power, sampleNiceMidRun = true) {
                var allOk = true
                for (pos in listOf("10", "50", "85")) {
                    val res = runFfmpeg(
                        "-v", "error", "-ss", pos, "-i", mkv1.path,
                        "-t", "4", "-map", "0:v:0", "-map", "0:a?", "-sn", "-dn",
                        "-fps_mode", "passthrough", "-enc_time_base", "-1", "-f", "null", "-"
                    )
                    if (res.optBoolean("timedOut") || res.optInt("returncode", -1) != 0) allOk = false
                }
                Pair(allOk, "unbounded 3x4s decode @10s,50s,85s")
            })

            pipelineResults.put(measureTask("verify_3point_lot1_threads3_nice10", Process.THREAD_PRIORITY_BACKGROUND, power, sampleNiceMidRun = true) {
                var allOk = true
                for (pos in listOf("10", "50", "85")) {
                    val res = runFfmpeg(
                        "-v", "error", "-threads", "3", "-ss", pos, "-i", mkv1.path,
                        "-t", "4", "-map", "0:v:0", "-map", "0:a?", "-sn", "-dn",
                        "-fps_mode", "passthrough", "-enc_time_base", "-1", "-f", "null", "-"
                    )
                    if (res.optBoolean("timedOut") || res.optInt("returncode", -1) != 0) allOk = false
                }
                Pair(allOk, "-threads 3 3x4s decode @10s,50s,85s")
            })

            pipelineResults.put(measureTask("verify_post_softmux_lot1_ffprobe_only", Process.THREAD_PRIORITY_BACKGROUND, power) {
                val res = JSONObject(
                    MediaBridge.execute(
                        "ffprobe",
                        JSONArray(listOf("-v", "error", "-show_entries", "format=duration,size,format_name:stream=codec_type,codec_name", "-of", "json", mkv1.path)).toString(),
                        30_000
                    )
                )
                val ok = !res.optBoolean("timedOut") && res.optInt("returncode", -1) == 0
                Pair(ok, "ffprobe-only skip_decode=true validation")
            })

            // 4h. MediaStore export of ~25 MB MKV
            pipelineResults.put(measureTask("mediastore_export_mkv", Process.THREAD_PRIORITY_BACKGROUND, power) {
                val privateMkv = File(privateDownloads, "bench_export_${System.currentTimeMillis()}.mkv")
                mkv1.copyTo(privateMkv, overwrite = true)
                try {
                    val uriStr = NativeHooks.exportFile(privateMkv.path, "bench-export")
                    exportedUris.add(Uri.parse(uriStr))
                    Pair(uriStr.startsWith("content://"), "size=${privateMkv.length()}")
                } finally {
                    privateMkv.delete()
                }
            })

            val report = JSONObject()
                .put("environment", envObj)
                .put("capabilities", capsObj)
                .put("hardsubBenchmarks", hardsubResults)
                .put("pipelineBenchmarks", pipelineResults)

            val outDir = requireNotNull(context.getExternalFilesDir(null))
            outDir.mkdirs()
            val reportJson = report.toString(2) + "\n"
            val reportFile = File(outDir, "benchmark-report.json")
            reportFile.writeText(reportJson)
            File(context.filesDir, "benchmark-report.json").writeText(reportJson)

            // Compact stdout/logcat summary
            val summary = JSONObject()
                .put("api", Build.VERSION.SDK_INT)
                .put("abi", Build.SUPPORTED_ABIS.firstOrNull())
                .put("cores", cpuCores)
                .put("h264_mediacodec", "h264_mediacodec" in encoders)
                .put("hardsubCount", hardsubResults.length())
                .put("pipelineCount", pipelineResults.length())
                .put("reportPath", reportFile.absolutePath)
            android.util.Log.i("ANIMAN_BENCHMARK", "ANIMAN_BENCHMARK_SUMMARY=$summary")
            println("ANIMAN_BENCHMARK_SUMMARY=$summary")
            assertTrue("Missing benchmark report", reportFile.isFile && reportFile.length() > 100)
        } finally {
            exportedUris.forEach { uri -> runCatching { context.contentResolver.delete(uri, null, null) } }
            root.deleteRecursively()
        }
    }
}
