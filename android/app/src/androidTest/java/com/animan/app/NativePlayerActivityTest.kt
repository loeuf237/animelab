package com.animan.app

import android.content.Context
import android.net.Uri
import android.os.SystemClock
import android.view.View
import android.widget.TextView
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.UiDevice
import com.animan.app.player.PlayerActivity
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class NativePlayerActivityTest {

    private fun ensureTestMp4(context: Context): File {
        val target = File(context.cacheDir, "native_player_test_100s.mp4")
        if (target.isFile && target.length() > 16_000L) return target
        target.delete()
        val args = JSONArray(
            listOf(
                "-y",
                "-f", "lavfi", "-i", "color=c=0x0f3038:s=320x180:r=5",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                "-t", "100",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-g", "5",
                "-c:a", "aac", "-b:a", "48k",
                "-movflags", "+faststart",
                target.absolutePath,
            ),
        )
        val raw = MediaBridge.execute("ffmpeg", args.toString(), 45_000)
        val res = JSONObject(raw)
        assertEquals("FFmpeg test fixture failed: $raw", 0, res.optInt("returncode", -1))
        assertTrue("Generated MP4 missing or empty", target.isFile && target.length() > 16_000L)
        return target
    }

    @Test
    fun smartResumePolicyEnforcesShortVideoAnd15SecondEdges() {
        // Videos < 3 minutes (< 180_000ms) never auto-resume
        assertEquals(0L, PlayerActivity.computeEffectiveResumeMs(45_000L, 100_000L))
        assertEquals(0L, PlayerActivity.computeEffectiveResumeMs(90_000L, 179_000L))
        // Videos >= 3 minutes closed within first 15s or last 15s restart at 0
        assertEquals(0L, PlayerActivity.computeEffectiveResumeMs(15_000L, 1_440_000L))
        assertEquals(0L, PlayerActivity.computeEffectiveResumeMs(1_425_000L, 1_440_000L))
        // Mid-episode timestamps resume normally
        assertEquals(16_000L, PlayerActivity.computeEffectiveResumeMs(16_000L, 1_440_000L))
        assertEquals(600_000L, PlayerActivity.computeEffectiveResumeMs(600_000L, 1_440_000L))
        assertEquals(1_424_000L, PlayerActivity.computeEffectiveResumeMs(1_424_000L, 1_440_000L))
    }

    @Test
    fun playerActivityPlaysShortVideoFromZeroSupportsLegacyParityAndSurvivesRecreation() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val mediaFile = ensureTestMp4(context)
        try {
            val mediaUriStr = Uri.fromFile(mediaFile).toString()
            val qualities = JSONObject()
                .put("1080p", mediaUriStr)
                .put("720p", mediaUriStr)
            val servers = JSONArray().put("Server A").put("Server B")
            val episodes = JSONArray()
                .put(
                    JSONObject()
                        .put("index", 0)
                        .put("number", "1")
                        .put("title", "Épisode 1 - Démo 120 Hz")
                        .put("rawTitle", "Démo 120 Hz")
                        .put("isDownloaded", true)
                        .put("durationSeconds", 100)
                        .put("playerUrl", mediaUriStr),
                )
                .put(
                    JSONObject()
                        .put("index", 1)
                        .put("number", "2")
                        .put("title", "Épisode 2 - Chapitre suivant")
                        .put("rawTitle", "Chapitre suivant")
                        .put("isDownloaded", true)
                        .put("durationSeconds", 100)
                        .put("playerUrl", mediaUriStr),
                )
                .put(
                    JSONObject()
                        .put("index", 2)
                        .put("number", "3")
                        .put("title", "Épisode 3 - Final")
                        .put("rawTitle", "Final")
                        .put("isDownloaded", true)
                        .put("durationSeconds", 100)
                        .put("playerUrl", mediaUriStr),
                )
            val payload = JSONObject()
                .put("url", mediaUriStr)
                .put("isHls", false)
                .put("isDownloaded", true)
                .put("container", "mp4")
                .put("title", "Sintel Open Animation")
                .put("episodeTitle", "Épisode 1 - Démo 120 Hz")
                .put("episodeNumber", "1")
                .put("currentEpisodeIndex", 0)
                .put("episodes", episodes)
                // Even if a stale resumeSeconds (45s) is passed for a 100s (< 3 min) clip,
                // fresh open MUST restart at 0s and auto-play!
                .put("resumeSeconds", 45.0)
                .put("durationSeconds", 100.0)
                .put("skipIntroSeconds", 85)
                .put("playbackRate", 1.0)
                .put("autoPlayNext", true)
                .put("subtitleScalePercent", 110)
                .put("subtitleFont", "vlc")
                .put("subtitleBgOpacity", 0.5)
                .put("hasPrev", false)
                .put("hasNext", true)
                .put("nextEpisodeNumber", "2")
                .put("nextEpisodeTitle", "Chapitre suivant")
                .put("selectedServer", "Server A")
                .put("availableServers", servers)
                .put("selectedQuality", "1080p")
                .put("availableQualities", qualities)
                .toString()

            val intent = PlayerActivity.createIntent(context, payload)
            ActivityScenario.launch<PlayerActivity>(intent).use { scenario ->
                // 1. Wait for ExoPlayer ready and confirm short (<3 min) video auto-replays from near 0s (not 45s!)
                val readyDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(15)
                var durationMs = 0L
                var positionMs = -1L
                while (System.nanoTime() < readyDeadline) {
                    scenario.onActivity { activity ->
                        durationMs = activity.durationMsForTest()
                        positionMs = activity.currentPositionMsForTest()
                    }
                    if (durationMs >= 90_000L && positionMs > 100L) break
                    SystemClock.sleep(150)
                }
                assertTrue("Expected duration >= 90s, got ${durationMs}ms", durationMs >= 90_000L)
                assertTrue(
                    "Short video (<3 min) must restart near 0s instead of resuming at 45s (got ${positionMs}ms)",
                    positionMs in 100L..12_000L,
                )

                // 2. Verify title, media badge, legacy parity state, touch-isolation & zero web fallback
                scenario.onActivity { activity ->
                    val titleView = activity.findViewById<TextView>(R.id.titleText)
                    assertEquals("Sintel Open Animation", titleView.text.toString())
                    assertTrue(
                        "Expected Local MP4 media badge, got '${activity.mediaBadgeTextForTest()}'",
                        activity.mediaBadgeTextForTest().contains("MP4"),
                    )
                    assertEquals("1080p", activity.selectedQualityForTest())
                    assertEquals(0.5f, activity.subtitleBgOpacityForTest(), 0.01f)
                    assertEquals(85, activity.skipIntroSecondsForTest())
                    assertTrue(activity.autoPlayNextForTest())
                    assertNotNull("Expected external player button on error overlay", activity.findViewById<View>(R.id.btnErrorExternal))
                    assertNotNull("Expected switch server button on error overlay", activity.findViewById<View>(R.id.btnErrorSwitchServer))
                    val controls = activity.findViewById<View>(R.id.controlsOverlay)
                    assertEquals(View.VISIBLE, controls.visibility)
                    assertTrue("topBar must consume touches", activity.findViewById<View>(R.id.topBar).isClickable)
                    assertTrue("bottomBar must consume touches", activity.findViewById<View>(R.id.bottomBar).isClickable)
                    assertTrue("errorOverlay must consume touches", activity.findViewById<View>(R.id.errorOverlay).isClickable)
                    assertEquals(110, activity.subtitleScalePercentForTest())
                    assertTrue(
                        "Subtitles should lift above bottom controls when visible (got ${activity.subtitleBottomPaddingForTest()})",
                        activity.subtitleBottomPaddingForTest() >= 0.24f,
                    )
                }

                // 3. Trigger Skip Intro (+85s) and verify position jumps forward
                scenario.onActivity { activity ->
                    activity.performSkipIntro()
                }
                val skipDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
                var afterSkipMs = 0L
                while (System.nanoTime() < skipDeadline) {
                    scenario.onActivity { activity ->
                        afterSkipMs = activity.currentPositionMsForTest()
                    }
                    if (afterSkipMs >= 75_000L) break
                    SystemClock.sleep(100)
                }
                assertTrue("Expected position >= 75s after +85s skip, got ${afterSkipMs}ms", afterSkipMs >= 75_000L)

                // 4. Toggle screen lock and verify controls hide and subtitles settle back down
                scenario.onActivity { activity ->
                    activity.findViewById<View>(R.id.btnLock).performClick()
                    assertTrue("Expected screen lock enabled", activity.isLockedForTest())
                    assertEquals(View.GONE, activity.findViewById<View>(R.id.controlsOverlay).visibility)
                    assertTrue(
                        "Subtitles should lower when controls are hidden (got ${activity.subtitleBottomPaddingForTest()})",
                        activity.subtitleBottomPaddingForTest() < 0.12f,
                    )
                    activity.findViewById<View>(R.id.unlockOverlay).performClick()
                    assertFalse("Expected screen lock disabled", activity.isLockedForTest())
                    assertTrue(
                        "Subtitles should lift back up when unlocked (got ${activity.subtitleBottomPaddingForTest()})",
                        activity.subtitleBottomPaddingForTest() >= 0.24f,
                    )
                }

                // 5. Recreate activity mid-session (config/rotation) and assert live position preserved
                scenario.recreate()
                val restoreDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(12)
                var restoredPosMs = 0L
                while (System.nanoTime() < restoreDeadline) {
                    scenario.onActivity { activity ->
                        restoredPosMs = activity.currentPositionMsForTest()
                    }
                    if (restoredPosMs >= 70_000L) break
                    SystemClock.sleep(150)
                }
                assertTrue("Expected recreated PlayerActivity to preserve position >= 70s, got ${restoredPosMs}ms", restoredPosMs >= 70_000L)

                // 6. Verify Portrait playlist panel, Fullscreen toggle, in-activity episode switcher,
                //    and compact zero-scroll Media Info dialog
                val captureShots = InstrumentationRegistry.getArguments()
                    .getString("capture_screenshots", "false")
                    .equals("true", ignoreCase = true)
                val uiDevice = if (captureShots) {
                    UiDevice.getInstance(InstrumentationRegistry.getInstrumentation())
                } else {
                    null
                }
                val shotDir = if (captureShots) {
                    File(context.externalCacheDir ?: context.cacheDir, "player_ui_shots").apply { mkdirs() }
                } else {
                    null
                }
                fun snap(name: String) {
                    if (uiDevice != null && shotDir != null) {
                        SystemClock.sleep(700)
                        uiDevice.takeScreenshot(File(shotDir, name))
                    }
                }

                val mockInfo = JSONObject()
                    .put("fileName", "[@demo_source 1080p] Sintel Open Animation Episode 02.mp4")
                    .put("location", "Stockage interne/Movies/Sintel Open Animation/[@demo_source 1080p] Sintel Open Animation Episode 02.mp4")
                    .put("createdAt", "2026-10-14T14:29:00Z")
                    .put("sizeBytes", 240_543_210L)
                    .put("width", 1920)
                    .put("height", 1080)
                    .put("fps", 23.98)
                    .put("durationSeconds", 1186.0)
                    .put("videoCodec", "H.264 (AVC)")
                    .put("audioCodec", "AAC")
                    .put("audioChannels", 2)
                    .put("container", "MP4")

                scenario.onActivity { activity ->
                    assertEquals(3, activity.playlistCountForTest())
                    assertEquals(0, activity.activeEpisodeIndexForTest())
                    assertEquals("1/3", activity.findViewById<TextView>(R.id.portraitCounter).text.toString())

                    // Ensure portrait mode is active first and verify playlist visibility
                    activity.exitFullscreenToPortrait()
                    assertFalse("Expected portrait mode active", activity.isFullscreenForTest())
                    assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.portraitPanel).visibility)
                }
                snap("01_portrait_playlist.png")

                // Switch seamlessly to episode 2 inside the same PlayerActivity & capture portrait info dialog
                scenario.onActivity { activity ->
                    activity.switchToPlaylistIndex(1)
                    assertEquals(1, activity.activeEpisodeIndexForTest())
                    assertEquals("2/3", activity.findViewById<TextView>(R.id.portraitCounter).text.toString())
                    assertEquals(
                        "Épisode 2 - Chapitre suivant",
                        activity.findViewById<TextView>(R.id.portraitEpisodeTitle).text.toString(),
                    )
                }
                snap("02_portrait_episode2_active.png")

                scenario.onActivity { activity ->
                    val infoDialog = activity.openMediaInfoDialogWithMockForTest(mockInfo)
                    assertNotNull("Expected compact Media Info dialog to open", infoDialog)
                    assertTrue("Expected compact Media Info dialog showing", infoDialog!!.isShowing)
                    val card = infoDialog.findViewById<View>(R.id.mediaInfoCard)
                    assertNotNull("Expected mediaInfoCard view inside dialog", card)
                    assertEquals(
                        "H.264 (AVC) · AAC (2ch) · MP4",
                        infoDialog.findViewById<TextView>(R.id.infoValCodecs).text.toString(),
                    )
                    val screenH = activity.resources.displayMetrics.heightPixels
                    val maxWidth = (activity.resources.displayMetrics.widthPixels * 0.90f).toInt()
                    card.measure(
                        View.MeasureSpec.makeMeasureSpec(maxWidth, View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED),
                    )
                    assertTrue(
                        "Compact Media Info card (${card.measuredHeight}px) must fit within screen height (${screenH}px) without scrolling",
                        card.measuredHeight in 1 until screenH,
                    )
                }
                snap("03_portrait_media_info.png")

                // Dismiss portrait dialog, enter fullscreen landscape -> portrait playlist hides
                scenario.onActivity { activity ->
                    activity.mediaInfoDialogForTest()?.dismiss()
                    activity.enterFullscreenMode()
                    assertTrue("Expected fullscreen mode enabled", activity.isFullscreenForTest())
                    assertEquals(View.GONE, activity.findViewById<View>(R.id.portraitPanel).visibility)
                }
                if (captureShots) {
                    // Wait for OS orientation transition animation to complete before capturing landscape frame
                    val orientDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(4)
                    var inLandscape = false
                    while (System.nanoTime() < orientDeadline && !inLandscape) {
                        scenario.onActivity { activity ->
                            inLandscape = activity.resources.configuration.orientation ==
                                android.content.res.Configuration.ORIENTATION_LANDSCAPE
                        }
                        if (!inLandscape) SystemClock.sleep(150)
                    }
                    SystemClock.sleep(1200)
                }
                snap("04_landscape_fullscreen.png")

                // Open compact Media Info dialog in Landscape and verify zero-scroll height
                scenario.onActivity { activity ->
                    val infoDialog = activity.openMediaInfoDialogWithMockForTest(mockInfo)
                    assertNotNull("Expected compact Media Info dialog in landscape", infoDialog)
                    assertTrue("Expected compact Media Info dialog showing in landscape", infoDialog!!.isShowing)
                    val card = infoDialog.findViewById<View>(R.id.mediaInfoCard)
                    val screenH = activity.resources.displayMetrics.heightPixels
                    val maxWidth = (activity.resources.displayMetrics.widthPixels * 0.88f).toInt()
                    card.measure(
                        View.MeasureSpec.makeMeasureSpec(maxWidth, View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED),
                    )
                    assertTrue(
                        "Landscape Media Info card (${card.measuredHeight}px) must fit within screen height (${screenH}px) without scrolling",
                        card.measuredHeight in 1 until screenH,
                    )
                }
                snap("05_landscape_media_info.png")

                scenario.onActivity { activity ->
                    activity.mediaInfoDialogForTest()?.dismiss()
                    activity.exitFullscreenToPortrait()
                    assertFalse("Expected portrait mode restored", activity.isFullscreenForTest())
                    assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.portraitPanel).visibility)
                }
            }
        } finally {
            mediaFile.delete()
        }
    }
}
