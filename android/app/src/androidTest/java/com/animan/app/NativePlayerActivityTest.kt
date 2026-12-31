package com.animan.app

import android.content.Context
import android.net.Uri
import android.os.SystemClock
import android.view.View
import android.widget.TextView
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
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
    fun playerActivityPlaysSeeksLocksAndSurvivesRecreation() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val mediaFile = ensureTestMp4(context)
        try {
            val payload = JSONObject()
                .put("url", Uri.fromFile(mediaFile).toString())
                .put("isHls", false)
                .put("isDownloaded", true)
                .put("title", "Sintel Open Animation")
                .put("episodeTitle", "Épisode 1 - Démo 120 Hz")
                .put("episodeNumber", "1")
                .put("skipIntroSeconds", 85)
                .put("playbackRate", 1.0)
                .put("subtitleScalePercent", 110)
                .put("subtitleFont", "vlc")
                .put("subtitleBgOpacity", 0.0)
                .put("hasPrev", false)
                .put("hasNext", true)
                .toString()

            val intent = PlayerActivity.createIntent(context, payload)
            ActivityScenario.launch<PlayerActivity>(intent).use { scenario ->
                // 1. Wait for ExoPlayer to become ready and start playback
                val readyDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(15)
                var durationMs = 0L
                var positionMs = 0L
                while (System.nanoTime() < readyDeadline) {
                    scenario.onActivity { activity ->
                        durationMs = activity.durationMsForTest()
                        positionMs = activity.currentPositionMsForTest()
                    }
                    if (durationMs >= 90_000L && positionMs > 100L) break
                    SystemClock.sleep(150)
                }
                assertTrue("Expected duration >= 90s, got ${durationMs}ms", durationMs >= 90_000L)

                // 2. Verify title, cinema controls overlay, touch-isolation & lifted subtitles
                scenario.onActivity { activity ->
                    val titleView = activity.findViewById<TextView>(R.id.titleText)
                    assertEquals("Sintel Open Animation", titleView.text.toString())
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

                // 5. Recreate activity (simulates config/process recreation) and assert position preserved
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
            }
        } finally {
            mediaFile.delete()
        }
    }
}
