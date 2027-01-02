package com.animan.app.player

import android.app.Dialog
import android.app.PendingIntent
import android.app.PictureInPictureParams
import android.app.RemoteAction
import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.Icon
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.format.DateFormat as AndroidDateFormat
import android.util.LruCache
import android.util.Rational
import android.view.HapticFeedbackConstants
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.view.Window
import android.view.WindowManager
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.annotation.OptIn
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.TrackSelectionOverride
import androidx.media3.common.Tracks
import androidx.media3.common.VideoSize
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.exoplayer.source.MergingMediaSource
import androidx.media3.exoplayer.trackselection.DefaultTrackSelector
import androidx.media3.session.MediaSession
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.CaptionStyleCompat
import androidx.media3.ui.SubtitleView
import com.animan.app.EngineHost
import com.animan.app.MainActivity
import com.animan.app.R
import com.animan.app.databinding.ActivityPlayerBinding
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.lang.ref.WeakReference
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.net.URLEncoder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.abs
import kotlin.math.min
import kotlin.math.roundToInt

@OptIn(UnstableApi::class)
class PlayerActivity : AppCompatActivity() {

    data class SubtitleSpec(
        val url: String,
        val label: String,
        val language: String,
        val mimeType: String,
        val selected: Boolean,
        val embedded: Boolean = false,
        val codec: String = "",
    )

    data class AudioTrackSpec(
        val key: String,
        val label: String,
        val language: String,
        val src: String,
        val audioIndex: Int,
        val codec: String,
        val channels: Int,
        val selected: Boolean,
    )

    data class ChapterSpec(
        val startMs: Long,
        val endMs: Long,
        val title: String,
        val kind: String,
    )

    data class PlaylistItemSpec(
        val index: Int,
        val number: String,
        val title: String,
        val rawTitle: String,
        val version: String,
        val isStandalone: Boolean,
        val isDownloaded: Boolean,
        val isWatched: Boolean,
        val downloadTaskId: String,
        val thumbnailUrl: String,
        val durationSeconds: Int,
        val durationMinutes: Int,
        val playerUrl: String,
    )

    data class PlayerLaunchConfig(
        val url: String,
        val audioStreamUrl: String?,
        val isHls: Boolean,
        val isDownloaded: Boolean,
        val container: String,
        val serverType: String,
        val title: String,
        val seriesCoverUrl: String,
        val episodeTitle: String,
        val episodeNumber: String,
        val currentEpisodeIndex: Int,
        val episodes: List<PlaylistItemSpec>,
        val version: String,
        val source: String,
        val animeUrl: String,
        val taskId: String,
        val sessionId: String,
        val resumeSeconds: Double,
        val durationSeconds: Double,
        val exactResume: Boolean,
        val skipIntroSeconds: Int,
        val playbackRate: Float,
        val autoPlayNext: Boolean,
        val subtitleScalePercent: Int,
        val subtitleFont: String,
        val subtitleBgOpacity: Float,
        val hasPrev: Boolean,
        val hasNext: Boolean,
        val nextEpisodeTitle: String,
        val nextEpisodeNumber: String,
        val canLaunchExternal: Boolean,
        val selectedServer: String,
        val availableServers: List<String>,
        val selectedQuality: String,
        val availableQualities: LinkedHashMap<String, String>,
        val selectedAudio: String,
        val audioTracks: List<AudioTrackSpec>,
        val headers: Map<String, String>,
        val subtitles: List<SubtitleSpec>,
        val chapters: List<ChapterSpec>,
    )

    companion object {
        const val EXTRA_PAYLOAD_JSON = "animelab_player_payload_json"
        const val EXTRA_PAYLOAD_TOKEN = "animelab_player_payload_token"
        const val EXTRA_RESUME_ONLY = "animelab_player_resume_only"

        private const val INLINE_INTENT_PAYLOAD_LIMIT = 64_000
        private val largePayloadStore = ConcurrentHashMap<String, String>()

        const val SHORT_VIDEO_NO_RESUME_MS = 180_000L
        const val RESUME_EDGE_RESET_MS = 15_000L
        private const val AUTO_NEXT_COUNTDOWN_SECONDS = 5

        private const val ACTION_PIP_CONTROL = "com.animan.app.player.ACTION_PIP_CONTROL"
        private const val EXTRA_PIP_CMD = "pip_cmd"
        private const val PIP_CMD_REWIND = 1
        private const val PIP_CMD_TOGGLE_PLAY = 2
        private const val PIP_CMD_FORWARD = 3

        private const val STATE_POSITION_MS = "state_position_ms"
        private const val STATE_PLAYBACK_RATE = "state_playback_rate"
        private const val STATE_LOCKED = "state_locked"
        private const val STATE_RESIZE_MODE = "state_resize_mode"
        private const val STATE_SHOW_REMAINING = "state_show_remaining"
        private const val STATE_SUBTITLE_SCALE = "state_subtitle_scale"
        private const val STATE_SUBTITLE_FONT = "state_subtitle_font"
        private const val STATE_SUBTITLE_BG = "state_subtitle_bg"
        private const val STATE_SKIP_INTRO_SEC = "state_skip_intro_sec"
        private const val STATE_AUTOPLAY_NEXT = "state_autoplay_next"
        private const val STATE_ACTIVE_URL = "state_active_url"
        private const val STATE_SELECTED_QUALITY = "state_selected_quality"
        private const val STATE_SELECTED_AUDIO = "state_selected_audio"
        private const val STATE_SELECTED_SUBTITLE = "state_selected_subtitle"
        private const val STATE_FULLSCREEN_MODE = "state_fullscreen_mode"
        private const val STATE_PLAYLIST_REVERSED = "state_playlist_reversed"
        private const val STATE_ACTIVE_EPISODE_INDEX = "state_active_episode_index"

        private val SPEED_STEPS = floatArrayOf(0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 1.75f, 2.0f)
        private val SKIP_INTRO_PRESETS = intArrayOf(60, 85, 90, 120)
        private val SUBTITLE_SCALE_STEPS = intArrayOf(60, 70, 85, 100, 115, 130, 150, 180)
        private val SUBTITLE_FONTS = arrayOf("vlc", "clean", "serif")
        private val SUBTITLE_BG_OPACITIES = floatArrayOf(0.0f, 0.5f, 0.75f)
        private val RESIZE_MODES = intArrayOf(
            AspectRatioFrameLayout.RESIZE_MODE_FIT,
            AspectRatioFrameLayout.RESIZE_MODE_ZOOM,
            AspectRatioFrameLayout.RESIZE_MODE_FILL,
        )

        @Volatile
        private var activeRef: WeakReference<PlayerActivity>? = null

        @JvmStatic
        fun isActive(): Boolean {
            val inst = activeRef?.get()
            return inst != null && !inst.isDestroyed && !inst.isFinishing
        }

        @JvmStatic
        fun resumeIfActive(context: Context): Boolean {
            val inst = activeRef?.get()
            if (inst == null || inst.isDestroyed || inst.isFinishing) return false
            val intent = Intent(context, PlayerActivity::class.java).apply {
                putExtra(EXTRA_RESUME_ONLY, true)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
            }
            context.startActivity(intent)
            return true
        }

        fun createIntent(context: Context, payloadJson: String): Intent =
            Intent(context, PlayerActivity::class.java).apply {
                if (payloadJson.length <= INLINE_INTENT_PAYLOAD_LIMIT) {
                    putExtra(EXTRA_PAYLOAD_JSON, payloadJson)
                } else {
                    if (largePayloadStore.size > 4) largePayloadStore.clear()
                    val token = UUID.randomUUID().toString()
                    largePayloadStore[token] = payloadJson
                    try {
                        File(context.cacheDir, "player_payload_cache.json").writeText(payloadJson)
                    } catch (_: Exception) {
                    }
                    putExtra(EXTRA_PAYLOAD_TOKEN, token)
                }
            }

        /**
         * Shared smart-resume policy when reopening a closed video:
         * - Videos shorter than 3 minutes (< 180s) never auto-resume (restart from 0).
         * - Videos closed within the first 15s (<= 15s) or within 15s of the end restart from 0.
         */
        fun computeEffectiveResumeMs(resumeMs: Long, durationMs: Long): Long {
            if (resumeMs <= 0L) return 0L
            if (durationMs in 1L until SHORT_VIDEO_NO_RESUME_MS) return 0L
            if (resumeMs <= RESUME_EDGE_RESET_MS) return 0L
            if (durationMs > 0L && (durationMs - resumeMs) <= RESUME_EDGE_RESET_MS) return 0L
            return resumeMs
        }

        fun formatTimeMs(ms: Long): String {
            if (ms <= 0L) return "0:00"
            val totalSeconds = ms / 1000L
            val hrs = totalSeconds / 3600L
            val mins = (totalSeconds % 3600L) / 60L
            val secs = totalSeconds % 60L
            return if (hrs > 0L) {
                String.format(Locale.US, "%d:%02d:%02d", hrs, mins, secs)
            } else {
                String.format(Locale.US, "%d:%02d", mins, secs)
            }
        }
    }

    private lateinit var binding: ActivityPlayerBinding
    private lateinit var config: PlayerLaunchConfig
    private var player: ExoPlayer? = null
    private var trackSelector: DefaultTrackSelector? = null
    private var mediaSession: MediaSession? = null
    private var mediaSourceFactory: DefaultMediaSourceFactory? = null

    private val uiHandler = Handler(Looper.getMainLooper())
    private var isScrubbing = false
    private var controlsVisible = true
    private var isLocked = false
    private var isFullscreenMode = false
    private var lastKnownOrientation = Configuration.ORIENTATION_UNDEFINED
    private var playlistReversed = false
    private var activeEpisodeIndex = 0
    private var playlistAdapter: PlaylistAdapter? = null
    private var switchEpisodeJob: Job? = null
    private val thumbCache = object : LruCache<String, Bitmap>(8 * 1024 * 1024) {
        override fun sizeOf(key: String, value: Bitmap): Int = value.byteCount
    }
    private val watchedIndices = mutableSetOf<Int>()
    private var baseTopPadTop = 0
    private var baseTopPadStart = 0
    private var baseTopPadEnd = 0
    private var baseBotPadBottom = 0
    private var baseBotPadStart = 0
    private var baseBotPadEnd = 0
    private var baseRecyclerPadBottom = 0
    private val unlockOrientationRunnable = Runnable {
        if (!isFullscreenMode && !isInPictureInPictureMode && !isFinishing && !isDestroyed) {
            requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_USER
        }
    }
    private var showRemainingTime = false
    private var resizeModeIndex = 0
    private var currentPlaybackRate = 1.0f
    private var skipIntroSeconds = 85
    private var autoPlayNext = true
    private var subtitleScalePercent = 100
    private var subtitleFont = "vlc"
    private var subtitleBgOpacity = 0.0f
    private var subtitleBottomPaddingFraction = 0.28f
    private var activeMediaUrl = ""
    private var selectedQuality = "HD"
    private var selectedAudioKey = ""
    private var selectedSubtitleUrl: String? = null
    private var videoAspectRatio = Rational(16, 9)

    private var savedResumeMs = 0L
    private var enforceFreshResumeRules = true
    private var initialDurationChecked = false
    private var checkpointSequence = 0
    private var lastCheckpointMs = 0L
    private var exitActionDispatched = false
    private var markedWatched = false
    private var pipReceiverRegistered = false
    private var wasPlayingBeforeBackground = false
    private var nextCountdownRemaining = 0
    private var checkpointJob: Job? = null

    // Gesture state
    private enum class GestureMode { NONE, BRIGHTNESS, VOLUME, SCRUB, SPEED_BOOST }
    private var gestureMode = GestureMode.NONE
    private var downX = 0f
    private var downY = 0f
    private var startBrightness = 0.5f
    private var startVolume = 0
    private var maxVolume = 15
    private var scrubBasePositionMs = 0L
    private var scrubTargetPositionMs = 0L
    private var preBoostRate = 1.0f
    private var lastTapTimeMs = 0L
    private var lastTapZone = -1
    private var accumulatedSeekSec = 0
    private var pendingSingleTap: Runnable? = null
    private var holdBoostRunnable: Runnable? = null

    private val pipControlReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action != ACTION_PIP_CONTROL) return
            when (intent.getIntExtra(EXTRA_PIP_CMD, 0)) {
                PIP_CMD_REWIND -> seekBySeconds(-10, showRipple = false)
                PIP_CMD_TOGGLE_PLAY -> {
                    togglePlayPause()
                    updatePipParams()
                }
                PIP_CMD_FORWARD -> seekBySeconds(10, showRipple = false)
            }
        }
    }

    private val hideControlsRunnable = Runnable {
        if (player?.isPlaying == true && !isScrubbing && !isLocked) {
            setControlsVisible(false)
        }
    }
    private val hideUnlockRunnable = Runnable {
        binding.unlockOverlay.visibility = View.GONE
    }
    private val hideHudRunnable = Runnable {
        binding.hudBadge.visibility = View.GONE
    }
    private val hideLeftSeekRunnable = Runnable {
        binding.seekLeftBadge.visibility = View.GONE
        accumulatedSeekSec = 0
    }
    private val hideRightSeekRunnable = Runnable {
        binding.seekRightBadge.visibility = View.GONE
        accumulatedSeekSec = 0
    }
    private val nextCountdownRunnable = object : Runnable {
        override fun run() {
            if (nextCountdownRemaining <= 1) {
                cancelNextCountdown()
                triggerAdjacentEpisode(delta = 1, ended = true)
                return
            }
            nextCountdownRemaining -= 1
            binding.nextCountdownLabel.text = getString(R.string.player_up_next, nextCountdownRemaining)
            uiHandler.postDelayed(this, 1_000L)
        }
    }
    private val progressTicker = object : Runnable {
        override fun run() {
            updateTimelineUi()
            val p = player
            if (p != null && p.isPlaying) {
                val now = SystemClock.elapsedRealtime()
                if (now - lastCheckpointMs >= 10_000L) {
                    lastCheckpointMs = now
                    sendCheckpoint(final = false, ended = false)
                }
            }
            uiHandler.postDelayed(this, 500L)
        }
    }

    private fun readRawPayload(sourceIntent: Intent?): String? {
        if (sourceIntent == null) return null
        val inline = sourceIntent.getStringExtra(EXTRA_PAYLOAD_JSON)
        if (!inline.isNullOrBlank()) return inline
        val token = sourceIntent.getStringExtra(EXTRA_PAYLOAD_TOKEN)
        if (!token.isNullOrBlank()) {
            largePayloadStore[token]?.let { return it }
        }
        return try {
            val cacheFile = File(cacheDir, "player_payload_cache.json")
            if (cacheFile.isFile) cacheFile.readText() else null
        } catch (_: Exception) {
            null
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        activeRef = WeakReference(this)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        binding = ActivityPlayerBinding.inflate(layoutInflater)
        setContentView(binding.root)

        val rawPayload = readRawPayload(intent)
        val parsed = parseLaunchConfig(rawPayload)
        if (parsed == null) {
            finishAndRemoveTask()
            return
        }
        config = parsed
        activeEpisodeIndex = parsed.currentEpisodeIndex.coerceIn(0, (parsed.episodes.size - 1).coerceAtLeast(0))
        parsed.episodes.forEach { if (it.isWatched) watchedIndices += it.index }

        val isRecreated = savedInstanceState != null
        enforceFreshResumeRules = !isRecreated && !config.exactResume

        if (savedInstanceState != null) {
            savedResumeMs = savedInstanceState.getLong(STATE_POSITION_MS, (config.resumeSeconds * 1000.0).toLong())
            currentPlaybackRate = savedInstanceState.getFloat(STATE_PLAYBACK_RATE, config.playbackRate)
            isLocked = savedInstanceState.getBoolean(STATE_LOCKED, false)
            isFullscreenMode = savedInstanceState.getBoolean(
                STATE_FULLSCREEN_MODE,
                resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE,
            )
            playlistReversed = savedInstanceState.getBoolean(STATE_PLAYLIST_REVERSED, false)
            activeEpisodeIndex = savedInstanceState.getInt(STATE_ACTIVE_EPISODE_INDEX, activeEpisodeIndex)
                .coerceIn(0, (config.episodes.size - 1).coerceAtLeast(0))
            resizeModeIndex = savedInstanceState.getInt(STATE_RESIZE_MODE, 0).coerceIn(0, RESIZE_MODES.lastIndex)
            showRemainingTime = savedInstanceState.getBoolean(STATE_SHOW_REMAINING, false)
            skipIntroSeconds = savedInstanceState.getInt(STATE_SKIP_INTRO_SEC, config.skipIntroSeconds).coerceIn(15, 300)
            autoPlayNext = savedInstanceState.getBoolean(STATE_AUTOPLAY_NEXT, config.autoPlayNext)
            subtitleScalePercent = savedInstanceState.getInt(STATE_SUBTITLE_SCALE, config.subtitleScalePercent).coerceIn(60, 180)
            subtitleFont = savedInstanceState.getString(STATE_SUBTITLE_FONT, config.subtitleFont) ?: config.subtitleFont
            subtitleBgOpacity = savedInstanceState.getFloat(STATE_SUBTITLE_BG, config.subtitleBgOpacity).coerceIn(0f, 1f)
            activeMediaUrl = savedInstanceState.getString(STATE_ACTIVE_URL, config.url) ?: config.url
            selectedQuality = savedInstanceState.getString(STATE_SELECTED_QUALITY, config.selectedQuality) ?: config.selectedQuality
            selectedAudioKey = savedInstanceState.getString(STATE_SELECTED_AUDIO, config.selectedAudio) ?: config.selectedAudio
            selectedSubtitleUrl = savedInstanceState.getString(STATE_SELECTED_SUBTITLE, initialSelectedSubtitleUrl(config))
        } else {
            isFullscreenMode = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
            applyConfigFields(config)
        }
        lastKnownOrientation = resources.configuration.orientation

        registerPipReceiver()
        setupInsets()
        setupControls()
        setupPortraitPlaylist()
        setupGestures()
        applyLayoutMode()
        initPlayer()

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (isLocked) {
                    showUnlockHint()
                    return
                }
                if (binding.nextEpisodeOverlay.visibility == View.VISIBLE) {
                    cancelNextCountdown()
                    return
                }
                if (isFullscreenMode && !isInPictureInPictureMode) {
                    exitFullscreenToPortrait()
                    return
                }
                finishWithAction("closed", bringMainToFront = true)
            }
        })
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        activeRef = WeakReference(this)

        if (intent.getBooleanExtra(EXTRA_RESUME_ONLY, false)) {
            restoreFromPipOrBackground()
            return
        }

        val rawPayload = readRawPayload(intent)
        val incoming = parseLaunchConfig(rawPayload) ?: run {
            restoreFromPipOrBackground()
            return
        }

        // If user tapped the exact same episode already loaded (e.g. while floating in PiP),
        // bring the player cleanly back without dropping playback position.
        if (sameMediaIdentity(config, incoming) && !incoming.exactResume) {
            restoreFromPipOrBackground()
            return
        }

        // Switching to a different episode or server/stream cleanly inside the existing PlayerActivity
        switchEpisodeJob?.cancel()
        cancelNextCountdown()
        sendCheckpoint(final = true, ended = false)
        releasePlayerOnly()

        config = incoming
        activeEpisodeIndex = incoming.currentEpisodeIndex.coerceIn(0, (incoming.episodes.size - 1).coerceAtLeast(0))
        watchedIndices.clear()
        incoming.episodes.forEach { if (it.isWatched) watchedIndices += it.index }
        enforceFreshResumeRules = !incoming.exactResume
        initialDurationChecked = false
        exitActionDispatched = false
        markedWatched = false
        applyConfigFields(incoming)
        bindConfigChrome()
        refreshPortraitPlaylist(scrollToActive = true)
        applyLayoutMode()
        initPlayer()
        restoreFromPipOrBackground()
    }

    private fun sameMediaIdentity(a: PlayerLaunchConfig, b: PlayerLaunchConfig): Boolean {
        if (a.taskId.isNotBlank() && b.taskId.isNotBlank()) return a.taskId == b.taskId
        return a.source == b.source &&
            a.animeUrl == b.animeUrl &&
            a.episodeNumber == b.episodeNumber &&
            a.version == b.version &&
            a.url == b.url
    }

    private fun initialSelectedSubtitleUrl(cfg: PlayerLaunchConfig): String? =
        cfg.subtitles.firstOrNull { it.selected }?.url

    private fun applyConfigFields(cfg: PlayerLaunchConfig) {
        val rawResumeMs = (cfg.resumeSeconds * 1000.0).toLong().coerceAtLeast(0L)
        val knownDurMs = (cfg.durationSeconds * 1000.0).toLong().coerceAtLeast(0L)
        savedResumeMs = if (enforceFreshResumeRules) {
            computeEffectiveResumeMs(rawResumeMs, knownDurMs)
        } else {
            rawResumeMs
        }
        currentPlaybackRate = cfg.playbackRate.coerceIn(0.25f, 4.0f)
        skipIntroSeconds = cfg.skipIntroSeconds.coerceIn(15, 300)
        autoPlayNext = cfg.autoPlayNext
        subtitleScalePercent = cfg.subtitleScalePercent.coerceIn(60, 180)
        subtitleFont = cfg.subtitleFont
        subtitleBgOpacity = cfg.subtitleBgOpacity.coerceIn(0f, 1f)
        activeMediaUrl = cfg.url
        selectedQuality = cfg.selectedQuality
        selectedAudioKey = cfg.selectedAudio
        selectedSubtitleUrl = initialSelectedSubtitleUrl(cfg)
    }

    private fun restoreFromPipOrBackground() {
        applyLayoutMode()
        binding.playerView.onResume()
        setControlsVisible(true)
        updatePipParams()
        MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("pip_exit", ended = false))
    }

    private fun toggleFullscreen() {
        if (isFullscreenMode) {
            exitFullscreenToPortrait()
        } else {
            enterFullscreenMode()
        }
    }

    fun enterFullscreenMode() {
        uiHandler.removeCallbacks(unlockOrientationRunnable)
        isFullscreenMode = true
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        applyLayoutMode()
    }

    fun exitFullscreenToPortrait() {
        isFullscreenMode = false
        if (isLocked) {
            isLocked = false
            binding.unlockOverlay.visibility = View.GONE
            uiHandler.removeCallbacks(hideUnlockRunnable)
        }
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT
        uiHandler.removeCallbacks(unlockOrientationRunnable)
        uiHandler.postDelayed(unlockOrientationRunnable, 1_200L)
        applyLayoutMode()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (!isInPictureInPictureMode) {
            if (newConfig.orientation != lastKnownOrientation) {
                lastKnownOrientation = newConfig.orientation
                val nowLandscape = newConfig.orientation == Configuration.ORIENTATION_LANDSCAPE
                if (nowLandscape != isFullscreenMode) {
                    isFullscreenMode = nowLandscape
                    if (!isFullscreenMode && isLocked) {
                        isLocked = false
                        binding.unlockOverlay.visibility = View.GONE
                    }
                }
            }
            applyLayoutMode()
            mediaInfoDialog?.takeIf { it.isShowing }?.let { calibrateMediaInfoDialogWindow(it) }
        }
    }

    private fun applyLayoutMode() {
        val inPip = isInPictureInPictureMode
        val showPortrait = !isFullscreenMode && !inPip
        setupSystemBars()

        val stageParams = binding.videoStage.layoutParams as LinearLayout.LayoutParams
        if (showPortrait) {
            val metrics = resources.displayMetrics
            val screenW = metrics.widthPixels.coerceAtLeast(320)
            val minStageH = (180 * metrics.density).roundToInt()
            val maxStageH = (metrics.heightPixels * 0.44f).roundToInt().coerceAtLeast(minStageH)
            stageParams.width = ViewGroup.LayoutParams.MATCH_PARENT
            stageParams.height = ((screenW * 9) / 16).coerceIn(minStageH, maxStageH)
            stageParams.weight = 0f
            binding.videoStage.layoutParams = stageParams
            binding.portraitPanel.visibility = View.VISIBLE

            // Clean compact video overlay in Portrait 16:9 viewport
            binding.topSubtitleRow.visibility = View.GONE
            binding.btnLock.visibility = View.GONE
            binding.btnRewind.visibility = View.GONE
            binding.btnForward.visibility = View.GONE
            binding.bottomPillsRow.visibility = View.GONE
            binding.btnFullscreen.setImageResource(R.drawable.ic_player_fullscreen)
            binding.btnFullscreen.contentDescription = getString(R.string.player_fullscreen)
        } else {
            stageParams.width = ViewGroup.LayoutParams.MATCH_PARENT
            stageParams.height = ViewGroup.LayoutParams.MATCH_PARENT
            stageParams.weight = 0f
            binding.videoStage.layoutParams = stageParams
            binding.portraitPanel.visibility = View.GONE

            // Full Cinema controls in Landscape Fullscreen
            binding.topSubtitleRow.visibility = View.VISIBLE
            binding.btnLock.visibility = View.VISIBLE
            binding.btnRewind.visibility = View.VISIBLE
            binding.btnForward.visibility = View.VISIBLE
            binding.bottomPillsRow.visibility = View.VISIBLE
            binding.btnFullscreen.setImageResource(R.drawable.ic_player_fullscreen_exit)
            binding.btnFullscreen.contentDescription = getString(R.string.player_exit_fullscreen)
        }

        ViewCompat.requestApplyInsets(binding.playerRoot)
        binding.playerView.post { updateSubtitleBottomPadding() }
    }

    private fun registerPipReceiver() {
        if (pipReceiverRegistered) return
        try {
            ContextCompat.registerReceiver(
                this,
                pipControlReceiver,
                IntentFilter(ACTION_PIP_CONTROL),
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )
            pipReceiverRegistered = true
        } catch (_: Exception) {
        }
    }

    private fun unregisterPipReceiver() {
        if (!pipReceiverRegistered) return
        pipReceiverRegistered = false
        try {
            unregisterReceiver(pipControlReceiver)
        } catch (_: Exception) {
        }
    }

    private fun setupSystemBars() {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        controller.isAppearanceLightStatusBars = false
        controller.isAppearanceLightNavigationBars = false

        val showBars = !isFullscreenMode || isInMultiWindowMode
        if (showBars && !isInPictureInPictureMode) {
            @Suppress("DEPRECATION")
            window.statusBarColor = Color.BLACK
            @Suppress("DEPRECATION")
            window.navigationBarColor = Color.parseColor("#0D1117")
            controller.show(WindowInsetsCompat.Type.systemBars())
        } else {
            @Suppress("DEPRECATION")
            window.statusBarColor = Color.TRANSPARENT
            @Suppress("DEPRECATION")
            window.navigationBarColor = Color.TRANSPARENT
            controller.hide(WindowInsetsCompat.Type.systemBars())
        }
    }

    override fun onMultiWindowModeChanged(isInMultiWindowMode: Boolean, newConfig: Configuration) {
        super.onMultiWindowModeChanged(isInMultiWindowMode, newConfig)
        applyLayoutMode()
    }

    override fun onStart() {
        super.onStart()
        activeRef = WeakReference(this)
        binding.playerView.onResume()
    }

    override fun onResume() {
        super.onResume()
        activeRef = WeakReference(this)
        binding.playerView.onResume()
        if (!isInPictureInPictureMode) {
            setupSystemBars()
            if (wasPlayingBeforeBackground) {
                wasPlayingBeforeBackground = false
                player?.play()
            }
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && !isInPictureInPictureMode) {
            setupSystemBars()
        }
    }

    private fun setupInsets() {
        baseTopPadTop = binding.topBar.paddingTop
        baseTopPadStart = binding.topBar.paddingStart
        baseTopPadEnd = binding.topBar.paddingEnd
        baseBotPadBottom = binding.bottomBar.paddingBottom
        baseBotPadStart = binding.bottomBar.paddingStart
        baseBotPadEnd = binding.bottomBar.paddingEnd
        baseRecyclerPadBottom = binding.playlistRecycler.paddingBottom

        ViewCompat.setOnApplyWindowInsetsListener(binding.playerRoot) { _, insets ->
            val safe = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or
                    WindowInsetsCompat.Type.captionBar(),
            )
            if (isInPictureInPictureMode) {
                binding.playerRoot.setPadding(0, 0, 0, 0)
                binding.topBar.setPaddingRelative(baseTopPadStart, baseTopPadTop, baseTopPadEnd, binding.topBar.paddingBottom)
                binding.bottomBar.setPaddingRelative(baseBotPadStart, binding.bottomBar.paddingTop, baseBotPadEnd, baseBotPadBottom)
            } else if (!isFullscreenMode) {
                // Portrait mode: black status bar above 16:9 video stage; nav bar inset inside scrollable list
                binding.playerRoot.setBackgroundColor(Color.BLACK)
                binding.playerRoot.setPadding(safe.left, safe.top, safe.right, 0)
                binding.playlistRecycler.setPadding(
                    binding.playlistRecycler.paddingLeft,
                    binding.playlistRecycler.paddingTop,
                    binding.playlistRecycler.paddingRight,
                    baseRecyclerPadBottom + safe.bottom,
                )
                binding.topBar.setPaddingRelative(baseTopPadStart, baseTopPadTop, baseTopPadEnd, binding.topBar.paddingBottom)
                binding.bottomBar.setPaddingRelative(baseBotPadStart, binding.bottomBar.paddingTop, baseBotPadEnd, baseBotPadBottom)
            } else {
                // Fullscreen Landscape: edge-to-edge video; safe-area cutout padding inside overlay bars
                binding.playerRoot.setBackgroundColor(Color.BLACK)
                binding.playerRoot.setPadding(0, 0, 0, 0)
                binding.topBar.setPaddingRelative(
                    baseTopPadStart + safe.left,
                    baseTopPadTop + safe.top,
                    baseTopPadEnd + safe.right,
                    binding.topBar.paddingBottom,
                )
                binding.bottomBar.setPaddingRelative(
                    baseBotPadStart + safe.left,
                    binding.bottomBar.paddingTop,
                    baseBotPadEnd + safe.right,
                    baseBotPadBottom + safe.bottom,
                )
            }
            insets
        }
        ViewCompat.requestApplyInsets(binding.playerRoot)
    }

    private fun bindConfigChrome() {
        val seriesTitle = config.title.ifBlank { getString(R.string.app_name) }
        val epTitle = config.episodeTitle.ifBlank {
            if (config.episodeNumber.isNotBlank()) "Épisode ${config.episodeNumber}" else seriesTitle
        }
        binding.titleText.text = seriesTitle
        binding.subtitleText.text = epTitle
        binding.subtitleText.visibility = if (binding.subtitleText.text.isNullOrBlank()) View.GONE else View.VISIBLE

        val badgeParts = mutableListOf<String>()
        if (config.isDownloaded) {
            badgeParts += getString(R.string.player_local_badge)
            if (config.container.isNotBlank()) badgeParts += config.container.uppercase(Locale.US)
        } else {
            if (config.source.isNotBlank()) badgeParts += config.source
            if (config.serverType.isNotBlank()) badgeParts += config.serverType
        }
        val badgeText = badgeParts.joinToString(" · ")
        if (badgeText.isNotEmpty()) {
            binding.mediaBadge.text = badgeText
            binding.mediaBadge.visibility = View.VISIBLE
            binding.portraitMetaBadge.text = badgeText
            binding.portraitMetaBadge.visibility = View.VISIBLE
        } else {
            binding.mediaBadge.visibility = View.GONE
            binding.portraitMetaBadge.visibility = View.GONE
        }

        // Portrait series header
        binding.portraitEpisodeTitle.text = epTitle
        binding.portraitSeriesTitle.text = seriesTitle
        val totalCount = config.episodes.size
        if (totalCount > 0) {
            binding.portraitCounter.text = "${(activeEpisodeIndex + 1).coerceAtMost(totalCount)}/$totalCount"
            binding.portraitCounter.visibility = View.VISIBLE
        } else {
            binding.portraitCounter.visibility = View.GONE
        }
        binding.btnPortraitReverse.visibility = if (totalCount > 1) View.VISIBLE else View.GONE
        binding.btnPortraitReverse.imageTintList = ColorStateList.valueOf(
            ContextCompat.getColor(this, if (playlistReversed) R.color.accent_teal else R.color.text_white),
        )

        binding.btnPrev.visibility = if (config.hasPrev) View.VISIBLE else View.GONE
        binding.btnNext.visibility = if (config.hasNext) View.VISIBLE else View.GONE
        val pipSupported = packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)
        binding.btnPip.visibility = if (pipSupported) View.VISIBLE else View.GONE

        binding.btnErrorSwitchServer.visibility =
            if (config.availableServers.size > 1) View.VISIBLE else View.GONE
        binding.btnErrorExternal.visibility =
            if (config.canLaunchExternal) View.VISIBLE else View.GONE

        applyResizeModeUi()
        applySpeedUi()
        updateSkipButtonUi()
    }

    private fun setupControls() {
        bindConfigChrome()

        binding.btnBack.setOnClickListener { finishWithAction("closed", bringMainToFront = true) }
        binding.btnMediaInfo.setOnClickListener { showMediaInfoDialog() }
        binding.btnPortraitInfo.setOnClickListener { showMediaInfoDialog() }
        binding.btnFullscreen.setOnClickListener { toggleFullscreen() }
        binding.btnPortraitFullscreen.setOnClickListener { enterFullscreenMode() }
        binding.btnPortraitReverse.setOnClickListener {
            playlistReversed = !playlistReversed
            bindConfigChrome()
            refreshPortraitPlaylist(scrollToActive = true)
        }
        binding.btnLock.setOnClickListener { toggleLock() }
        binding.unlockOverlay.setOnClickListener { toggleLock() }
        binding.btnPip.setOnClickListener { enterPipModeIfPossible() }
        binding.btnTracks.setOnClickListener { showTracksAndSettingsDialog() }

        binding.btnPlayPause.setOnClickListener {
            togglePlayPause()
            bumpControlsTimeout()
        }
        binding.btnRewind.setOnClickListener {
            seekBySeconds(-10, showRipple = true)
            bumpControlsTimeout()
        }
        binding.btnForward.setOnClickListener {
            seekBySeconds(10, showRipple = true)
            bumpControlsTimeout()
        }
        binding.btnPrev.setOnClickListener { triggerAdjacentEpisode(delta = -1, ended = false) }
        binding.btnNext.setOnClickListener { triggerAdjacentEpisode(delta = 1, ended = false) }

        binding.btnSkipIntro.setOnClickListener {
            performSkipIntro()
            bumpControlsTimeout()
        }
        binding.btnSpeed.setOnClickListener {
            cyclePlaybackSpeed()
            bumpControlsTimeout()
        }
        binding.btnAspect.setOnClickListener {
            cycleResizeMode()
            bumpControlsTimeout()
        }
        binding.timeTotal.setOnClickListener {
            showRemainingTime = !showRemainingTime
            updateTimelineUi()
            bumpControlsTimeout()
        }

        binding.btnNextPlayNow.setOnClickListener {
            cancelNextCountdown()
            triggerAdjacentEpisode(delta = 1, ended = true)
        }
        binding.btnNextCancel.setOnClickListener {
            cancelNextCountdown()
            setControlsVisible(true)
        }

        binding.btnErrorRetry.setOnClickListener {
            binding.errorOverlay.visibility = View.GONE
            player?.prepare()
            player?.play()
        }
        binding.btnErrorSwitchServer.setOnClickListener {
            showServerPickerDialog()
        }
        binding.btnErrorExternal.setOnClickListener {
            finishWithAction("open_external", bringMainToFront = true)
        }

        binding.seekBar.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                if (!fromUser) return
                val dur = player?.duration ?: C.TIME_UNSET
                if (dur > 0L) {
                    val targetMs = (dur * progress) / 1000L
                    binding.timeCurrent.text = formatTimeMs(targetMs)
                    showHud(formatTimeMs(targetMs))
                }
            }

            override fun onStartTrackingTouch(seekBar: SeekBar?) {
                isScrubbing = true
                uiHandler.removeCallbacks(hideControlsRunnable)
            }

            override fun onStopTrackingTouch(seekBar: SeekBar?) {
                isScrubbing = false
                val dur = player?.duration ?: C.TIME_UNSET
                val prog = seekBar?.progress ?: 0
                if (dur > 0L) {
                    player?.seekTo((dur * prog) / 1000L)
                }
                bumpControlsTimeout()
            }
        })

        binding.bottomBar.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
            updateSubtitleBottomPadding()
        }

        if (isLocked) {
            binding.controlsOverlay.visibility = View.GONE
            binding.unlockOverlay.visibility = View.VISIBLE
        }
    }

    private fun setupGestures() {
        val touchSlop = ViewConfiguration.get(this).scaledTouchSlop.toFloat()
        val audioManager = getSystemService(Context.AUDIO_SERVICE) as AudioManager

        binding.gestureSurface.setOnTouchListener { view, event ->
            val width = view.width.coerceAtLeast(1).toFloat()
            val height = view.height.coerceAtLeast(1).toFloat()

            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.x
                    downY = event.y
                    gestureMode = GestureMode.NONE
                    startBrightness = window.attributes.screenBrightness.let { if (it < 0f) 0.5f else it }
                    maxVolume = audioManager.getStreamMaxVolume(AudioManager.STREAM_MUSIC).coerceAtLeast(1)
                    startVolume = audioManager.getStreamVolume(AudioManager.STREAM_MUSIC)
                    scrubBasePositionMs = player?.currentPosition?.coerceAtLeast(0L) ?: 0L
                    scrubTargetPositionMs = scrubBasePositionMs

                    if (!isLocked) {
                        holdBoostRunnable?.let { uiHandler.removeCallbacks(it) }
                        val runnable = Runnable {
                            if (gestureMode == GestureMode.NONE && !isLocked && player?.isPlaying == true) {
                                gestureMode = GestureMode.SPEED_BOOST
                                preBoostRate = currentPlaybackRate
                                player?.setPlaybackParameters(PlaybackParameters(2.0f))
                                binding.speedBoostBadge.visibility = View.VISIBLE
                                view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                            }
                        }
                        holdBoostRunnable = runnable
                        uiHandler.postDelayed(runnable, 450L)
                    }
                    true
                }

                MotionEvent.ACTION_MOVE -> {
                    val dx = event.x - downX
                    val dy = event.y - downY
                    if (isLocked) return@setOnTouchListener true

                    if (gestureMode == GestureMode.NONE && (abs(dx) > touchSlop || abs(dy) > touchSlop)) {
                        holdBoostRunnable?.let { uiHandler.removeCallbacks(it) }
                        holdBoostRunnable = null
                        pendingSingleTap?.let { uiHandler.removeCallbacks(it) }
                        pendingSingleTap = null

                        gestureMode = if (abs(dx) > abs(dy) * 1.2f) {
                            GestureMode.SCRUB
                        } else if (!isFullscreenMode) {
                            GestureMode.NONE
                        } else if (downX < width * 0.5f) {
                            GestureMode.BRIGHTNESS
                        } else {
                            GestureMode.VOLUME
                        }
                    }

                    when (gestureMode) {
                        GestureMode.BRIGHTNESS -> {
                            val delta = -dy / (height * 0.72f)
                            val target = (startBrightness + delta).coerceIn(0.02f, 1.0f)
                            window.attributes = window.attributes.apply { screenBrightness = target }
                            showHud(getString(R.string.player_brightness, (target * 100f).roundToInt()))
                        }
                        GestureMode.VOLUME -> {
                            val delta = -dy / (height * 0.72f)
                            val targetVol = (startVolume + (delta * maxVolume)).roundToInt().coerceIn(0, maxVolume)
                            audioManager.setStreamVolume(AudioManager.STREAM_MUSIC, targetVol, 0)
                            val pct = ((targetVol.toFloat() / maxVolume.toFloat()) * 100f).roundToInt()
                            showHud(getString(R.string.player_volume, pct))
                        }
                        GestureMode.SCRUB -> {
                            val dur = player?.duration?.takeIf { it > 0L } ?: 0L
                            val seekSpanMs = 120_000L
                            val deltaMs = ((dx / width) * seekSpanMs).toLong()
                            scrubTargetPositionMs = (scrubBasePositionMs + deltaMs).let { candidate ->
                                if (dur > 0L) candidate.coerceIn(0L, dur) else candidate.coerceAtLeast(0L)
                            }
                            val deltaSec = ((scrubTargetPositionMs - scrubBasePositionMs) / 1000L).toInt()
                            val sign = if (deltaSec >= 0) "+" else ""
                            showHud("${formatTimeMs(scrubTargetPositionMs)} ($sign${deltaSec}s)")
                        }
                        else -> Unit
                    }
                    true
                }

                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    holdBoostRunnable?.let { uiHandler.removeCallbacks(it) }
                    holdBoostRunnable = null

                    when (gestureMode) {
                        GestureMode.SPEED_BOOST -> {
                            player?.setPlaybackParameters(PlaybackParameters(preBoostRate))
                            binding.speedBoostBadge.visibility = View.GONE
                        }
                        GestureMode.SCRUB -> {
                            if (event.actionMasked == MotionEvent.ACTION_UP) {
                                player?.seekTo(scrubTargetPositionMs)
                                updateTimelineUi()
                            }
                        }
                        GestureMode.BRIGHTNESS, GestureMode.VOLUME -> Unit
                        GestureMode.NONE -> {
                            if (event.actionMasked == MotionEvent.ACTION_UP) {
                                handleTap(event.x, width)
                            }
                        }
                    }
                    gestureMode = GestureMode.NONE
                    true
                }

                else -> false
            }
        }
    }

    private fun handleTap(x: Float, width: Float) {
        if (isLocked) {
            showUnlockHint()
            return
        }
        val zone = when {
            x < width * 0.34f -> 0
            x > width * 0.66f -> 2
            else -> 1
        }
        val now = SystemClock.elapsedRealtime()
        if (zone == lastTapZone && (now - lastTapTimeMs) <= 280L) {
            pendingSingleTap?.let { uiHandler.removeCallbacks(it) }
            pendingSingleTap = null
            lastTapTimeMs = now
            when (zone) {
                0 -> seekBySeconds(-10, showRipple = true)
                2 -> seekBySeconds(10, showRipple = true)
                else -> togglePlayPause()
            }
        } else {
            lastTapZone = zone
            lastTapTimeMs = now
            pendingSingleTap?.let { uiHandler.removeCallbacks(it) }
            val single = Runnable {
                setControlsVisible(!controlsVisible)
            }
            pendingSingleTap = single
            uiHandler.postDelayed(single, 240L)
        }
    }

    private fun buildSubtitleConfigurations(): List<MediaItem.SubtitleConfiguration> =
        config.subtitles.mapNotNull { sub ->
            val subUri = resolvePlayableUri(sub.url) ?: return@mapNotNull null
            val isChosen = selectedSubtitleUrl != null && sub.url == selectedSubtitleUrl
            val labelText = buildString {
                append(sub.label.ifBlank { sub.language.uppercase(Locale.US) })
                if (sub.embedded && sub.codec.isNotBlank()) {
                    append(" • ")
                    append(sub.codec.uppercase(Locale.US))
                }
            }
            MediaItem.SubtitleConfiguration.Builder(subUri)
                .setMimeType(sub.mimeType)
                .setLanguage(sub.language.ifBlank { null })
                .setLabel(labelText)
                .setSelectionFlags(if (isChosen) C.SELECTION_FLAG_DEFAULT else 0)
                .build()
        }

    private fun buildMediaItem(mediaUri: Uri): MediaItem {
        val builder = MediaItem.Builder()
            .setUri(mediaUri)
            .setSubtitleConfigurations(buildSubtitleConfigurations())
        if (config.isHls || mediaUri.toString().contains(".m3u8", ignoreCase = true)) {
            builder.setMimeType(MimeTypes.APPLICATION_M3U8)
        }
        return builder.build()
    }

    private fun applyMediaSource(exo: ExoPlayer, rawUrl: String, seekPositionMs: Long, playImmediately: Boolean): Boolean {
        val resolvedMediaUri = resolvePlayableUri(rawUrl) ?: return false
        val factory = mediaSourceFactory ?: return false
        val mainItem = buildMediaItem(resolvedMediaUri)
        val companionAudioUri = config.audioStreamUrl?.let { resolvePlayableUri(it) }
        if (companionAudioUri != null) {
            val videoSource = factory.createMediaSource(mainItem)
            val audioSource = factory.createMediaSource(MediaItem.fromUri(companionAudioUri))
            exo.setMediaSource(MergingMediaSource(videoSource, audioSource))
        } else {
            exo.setMediaItem(mainItem)
        }
        exo.setPlaybackParameters(PlaybackParameters(currentPlaybackRate))
        if (seekPositionMs > 1_000L) {
            exo.seekTo(seekPositionMs)
        } else {
            exo.seekTo(0L)
        }
        exo.prepare()
        exo.playWhenReady = playImmediately
        return true
    }

    private fun initPlayer() {
        val selector = DefaultTrackSelector(this).apply {
            val paramsBuilder = buildUponParameters()
                .setPreferredTextLanguage(Locale.getDefault().language)
            if (selectedSubtitleUrl == null && config.subtitles.isNotEmpty()) {
                paramsBuilder.setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true)
            }
            setParameters(paramsBuilder)
        }
        trackSelector = selector

        val resolvedMediaUri = resolvePlayableUri(activeMediaUrl)
        if (resolvedMediaUri == null) {
            showPlaybackError("Cible média non autorisée ou invalide.")
            return
        }

        val httpFactory = DefaultHttpDataSource.Factory()
            .setAllowCrossProtocolRedirects(true)
            .setConnectTimeoutMs(15_000)
            .setReadTimeoutMs(25_000)

        val requestHeaders = LinkedHashMap<String, String>()
        for ((k, v) in config.headers) {
            if (!k.contains('\r') && !k.contains('\n') && !v.contains('\r') && !v.contains('\n')) {
                requestHeaders[k] = v
            }
        }
        if (isLoopbackEngineUri(resolvedMediaUri) && EngineHost.token.isNotBlank()) {
            requestHeaders["X-Animan-Session"] = EngineHost.token
            requestHeaders["Cookie"] = "animan_android_session=${EngineHost.token}"
        }
        if (requestHeaders.isNotEmpty()) {
            httpFactory.setDefaultRequestProperties(requestHeaders)
        }

        val dataSourceFactory = DefaultDataSource.Factory(this, httpFactory)
        val factory = DefaultMediaSourceFactory(dataSourceFactory)
        mediaSourceFactory = factory

        val audioAttrs = AudioAttributes.Builder()
            .setUsage(C.USAGE_MEDIA)
            .setContentType(C.AUDIO_CONTENT_TYPE_MOVIE)
            .build()

        val exo = ExoPlayer.Builder(this)
            .setTrackSelector(selector)
            .setMediaSourceFactory(factory)
            .setAudioAttributes(audioAttrs, true)
            .setHandleAudioBecomingNoisy(true)
            .build()

        player = exo
        binding.playerView.player = exo
        applySubtitleAppearance()
        binding.playerView.resizeMode = RESIZE_MODES[resizeModeIndex]

        exo.addListener(object : Player.Listener {
            override fun onVideoSizeChanged(videoSize: VideoSize) {
                if (videoSize.width > 0 && videoSize.height > 0) {
                    val ratio = videoSize.width.toFloat() / videoSize.height.toFloat()
                    // Android PiP requires aspect ratio between 1/2.39 and 2.39/1
                    videoAspectRatio = when {
                        ratio < 0.45f -> Rational(9, 20)
                        ratio > 2.35f -> Rational(21, 9)
                        else -> Rational(videoSize.width, videoSize.height)
                    }
                    updatePipParams()
                }
            }

            override fun onPlaybackStateChanged(playbackState: Int) {
                binding.loadingSpinner.visibility =
                    if (playbackState == Player.STATE_BUFFERING) View.VISIBLE else View.GONE
                updatePlayPauseIcon()
                updateTimelineUi()
                if (playbackState == Player.STATE_READY) {
                    binding.errorOverlay.visibility = View.GONE
                    val durMs = exo.duration
                    if (enforceFreshResumeRules && !initialDurationChecked && durMs > 0L) {
                        initialDurationChecked = true
                        val effectiveMs = computeEffectiveResumeMs(savedResumeMs, durMs)
                        if (effectiveMs == 0L && exo.currentPosition > 1_500L) {
                            savedResumeMs = 0L
                            exo.seekTo(0L)
                            exo.playWhenReady = true
                        }
                    }
                    updatePipParams()
                } else if (playbackState == Player.STATE_ENDED) {
                    markedWatched = true
                    watchedIndices += activeEpisodeIndex
                    playlistAdapter?.notifyDataSetChanged()
                    sendCheckpoint(final = true, ended = true)
                    if (autoPlayNext && config.hasNext && !isInPictureInPictureMode) {
                        startNextCountdown()
                    } else if (autoPlayNext && config.hasNext && isInPictureInPictureMode) {
                        triggerAdjacentEpisode(delta = 1, ended = true)
                    } else {
                        setControlsVisible(true)
                    }
                }
            }

            override fun onIsPlayingChanged(isPlaying: Boolean) {
                updatePlayPauseIcon()
                updatePipParams()
                if (isPlaying) {
                    cancelNextCountdown()
                    bumpControlsTimeout()
                } else {
                    uiHandler.removeCallbacks(hideControlsRunnable)
                }
            }

            override fun onPlayerError(error: PlaybackException) {
                val detail = error.localizedMessage ?: error.errorCodeName
                showPlaybackError(detail)
            }
        })

        mediaSession = MediaSession.Builder(this, exo)
            .setId("animelab_player_${SystemClock.elapsedRealtime()}")
            .build()

        applyMediaSource(exo, activeMediaUrl, savedResumeMs, playImmediately = true)
        lastCheckpointMs = SystemClock.elapsedRealtime()
        uiHandler.removeCallbacks(progressTicker)
        uiHandler.post(progressTicker)
        bumpControlsTimeout()
    }

    private fun releasePlayerOnly() {
        uiHandler.removeCallbacks(progressTicker)
        uiHandler.removeCallbacks(hideControlsRunnable)
        mediaSession?.release()
        mediaSession = null
        binding.playerView.player = null
        player?.release()
        player = null
    }

    private fun resolvePlayableUri(raw: String?): Uri? {
        val trimmed = raw?.trim().orEmpty()
        if (trimmed.isEmpty()) return null
        if (trimmed.startsWith("/")) {
            if (EngineHost.port <= 0) return null
            return Uri.parse(EngineHost.baseUrl + trimmed)
        }
        val uri = Uri.parse(trimmed)
        return when (uri.scheme?.lowercase(Locale.US)) {
            "http", "https", "content" -> uri
            "file" -> {
                val path = uri.path ?: return null
                val target = File(path).canonicalFile
                val filesRoot = filesDir.canonicalFile.path + File.separator
                val cacheRoot = cacheDir.canonicalFile.path + File.separator
                if (target.isFile && (target.path.startsWith(filesRoot) || target.path.startsWith(cacheRoot))) {
                    Uri.fromFile(target)
                } else {
                    null
                }
            }
            else -> null
        }
    }

    private fun isLoopbackEngineUri(uri: Uri): Boolean =
        uri.scheme == "http" && uri.host == "127.0.0.1" && EngineHost.port > 0 && uri.port == EngineHost.port

    private fun togglePlayPause() {
        val p = player ?: return
        if (p.isPlaying) {
            p.pause()
        } else {
            cancelNextCountdown()
            if (p.playbackState == Player.STATE_ENDED) {
                p.seekTo(0L)
            }
            p.play()
        }
        updatePlayPauseIcon()
    }

    private fun updatePlayPauseIcon() {
        val playing = player?.isPlaying == true
        binding.btnPlayPause.setImageResource(
            if (playing) R.drawable.ic_player_pause else R.drawable.ic_player_play,
        )
    }

    private fun startNextCountdown() {
        cancelNextCountdown()
        if (!autoPlayNext || !config.hasNext) return
        nextCountdownRemaining = AUTO_NEXT_COUNTDOWN_SECONDS
        binding.nextCountdownLabel.text = getString(R.string.player_up_next, nextCountdownRemaining)
        val nextLabel = buildString {
            if (config.nextEpisodeNumber.isNotBlank()) {
                append("Épisode ${config.nextEpisodeNumber}")
                if (config.nextEpisodeTitle.isNotBlank()) append(" — ")
            }
            if (config.nextEpisodeTitle.isNotBlank()) append(config.nextEpisodeTitle)
        }.ifBlank { getString(R.string.player_next_episode) }
        binding.nextEpisodeTitleText.text = nextLabel
        binding.nextEpisodeOverlay.visibility = View.VISIBLE
        setControlsVisible(true)
        uiHandler.postDelayed(nextCountdownRunnable, 1_000L)
    }

    private fun cancelNextCountdown() {
        uiHandler.removeCallbacks(nextCountdownRunnable)
        nextCountdownRemaining = 0
        if (::binding.isInitialized) {
            binding.nextEpisodeOverlay.visibility = View.GONE
        }
    }

    private fun seekBySeconds(deltaSeconds: Int, showRipple: Boolean) {
        val p = player ?: return
        val dur = p.duration.takeIf { it > 0L } ?: Long.MAX_VALUE
        val target = (p.currentPosition + deltaSeconds * 1000L).coerceIn(0L, dur)
        p.seekTo(target)
        updateTimelineUi()
        if (showRipple) {
            binding.gestureSurface.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
            if (deltaSeconds < 0) {
                accumulatedSeekSec = if (accumulatedSeekSec < 0) accumulatedSeekSec + deltaSeconds else deltaSeconds
                binding.seekLeftBadge.text = "${accumulatedSeekSec}s"
                binding.seekLeftBadge.visibility = View.VISIBLE
                uiHandler.removeCallbacks(hideLeftSeekRunnable)
                uiHandler.postDelayed(hideLeftSeekRunnable, 650L)
            } else {
                accumulatedSeekSec = if (accumulatedSeekSec > 0) accumulatedSeekSec + deltaSeconds else deltaSeconds
                binding.seekRightBadge.text = "+${accumulatedSeekSec}s"
                binding.seekRightBadge.visibility = View.VISIBLE
                uiHandler.removeCallbacks(hideRightSeekRunnable)
                uiHandler.postDelayed(hideRightSeekRunnable, 650L)
            }
        } else {
            showHud(if (deltaSeconds >= 0) "+${deltaSeconds}s" else "${deltaSeconds}s")
        }
    }

    private fun activeChapterAt(positionMs: Long): ChapterSpec? =
        config.chapters.firstOrNull { chapter ->
            (chapter.kind == "intro" || chapter.kind == "outro" || chapter.kind == "recap") &&
                positionMs >= chapter.startMs &&
                positionMs < chapter.endMs - 1_000L
        }

    fun performSkipIntro() {
        val p = player ?: return
        val pos = p.currentPosition.coerceAtLeast(0L)
        val chapter = activeChapterAt(pos)
        if (chapter != null) {
            val dur = p.duration.takeIf { it > 0L } ?: chapter.endMs
            p.seekTo(chapter.endMs.coerceAtMost(dur))
            showHud(
                when (chapter.kind) {
                    "outro" -> getString(R.string.player_skip_chapter_outro)
                    "recap" -> getString(R.string.player_skip_chapter_recap)
                    else -> getString(R.string.player_skip_chapter_intro)
                },
            )
            updateTimelineUi()
        } else {
            seekBySeconds(skipIntroSeconds, showRipple = false)
        }
    }

    private fun updateSkipButtonUi() {
        val pos = player?.currentPosition?.coerceAtLeast(0L) ?: 0L
        val chapter = activeChapterAt(pos)
        binding.btnSkipIntro.text = when (chapter?.kind) {
            "intro" -> getString(R.string.player_skip_chapter_intro)
            "outro" -> getString(R.string.player_skip_chapter_outro)
            "recap" -> getString(R.string.player_skip_chapter_recap)
            else -> "+${skipIntroSeconds}s"
        }
    }

    private fun cyclePlaybackSpeed() {
        val idx = SPEED_STEPS.indexOfFirst { abs(it - currentPlaybackRate) < 0.05f }
        currentPlaybackRate = SPEED_STEPS[(idx + 1) % SPEED_STEPS.size]
        player?.setPlaybackParameters(PlaybackParameters(currentPlaybackRate))
        applySpeedUi()
        dispatchLiveSync()
        showHud("${formatRate(currentPlaybackRate)}×")
    }

    private fun applySpeedUi() {
        binding.btnSpeed.text = "${formatRate(currentPlaybackRate)}×"
    }

    private fun formatRate(rate: Float): String =
        if (abs(rate - rate.roundToInt()) < 0.01f) rate.roundToInt().toString() else rate.toString()

    private fun cycleResizeMode() {
        resizeModeIndex = (resizeModeIndex + 1) % RESIZE_MODES.size
        binding.playerView.resizeMode = RESIZE_MODES[resizeModeIndex]
        applyResizeModeUi()
        showHud(binding.aspectLabel.text.toString())
    }

    private fun applyResizeModeUi() {
        binding.aspectLabel.setText(
            when (RESIZE_MODES[resizeModeIndex]) {
                AspectRatioFrameLayout.RESIZE_MODE_ZOOM -> R.string.player_aspect_zoom
                AspectRatioFrameLayout.RESIZE_MODE_FILL -> R.string.player_aspect_fill
                else -> R.string.player_aspect_fit
            },
        )
    }

    private fun toggleLock() {
        isLocked = !isLocked
        if (isLocked) {
            setControlsVisible(false)
            showUnlockHint()
            showHud(getString(R.string.player_locked_hint))
        } else {
            binding.unlockOverlay.visibility = View.GONE
            uiHandler.removeCallbacks(hideUnlockRunnable)
            setControlsVisible(true)
        }
    }

    private fun showUnlockHint() {
        binding.unlockOverlay.visibility = View.VISIBLE
        uiHandler.removeCallbacks(hideUnlockRunnable)
        uiHandler.postDelayed(hideUnlockRunnable, 2600L)
    }

    private fun applySubtitleAppearance() {
        val subtitleView = binding.playerView.subtitleView ?: return
        val typeface = when (subtitleFont) {
            "serif" -> Typeface.SERIF
            "clean" -> Typeface.SANS_SERIF
            else -> Typeface.DEFAULT_BOLD
        }
        val bgAlpha = (subtitleBgOpacity.coerceIn(0f, 1f) * 255f).roundToInt()
        val bgColor = if (bgAlpha <= 2) Color.TRANSPARENT else Color.argb(bgAlpha, 8, 11, 20)
        subtitleView.setApplyEmbeddedStyles(false)
        subtitleView.setApplyEmbeddedFontSizes(false)
        subtitleView.setStyle(
            CaptionStyleCompat(
                Color.WHITE,
                bgColor,
                Color.TRANSPARENT,
                CaptionStyleCompat.EDGE_TYPE_OUTLINE,
                Color.BLACK,
                typeface,
            ),
        )
        // Proportional VLC-calibrated text fraction (~5.4% of viewport height at 100%)
        val baseFraction = SubtitleView.DEFAULT_TEXT_SIZE_FRACTION
        val scaledFraction = (baseFraction * (subtitleScalePercent.coerceIn(60, 180) / 100f))
            .coerceIn(0.032f, 0.11f)
        subtitleView.setFractionalTextSize(scaledFraction)
        updateSubtitleBottomPadding()
    }

    private fun updateSubtitleBottomPadding() {
        val subtitleView = binding.playerView.subtitleView ?: return
        val controlsShown = controlsVisible && !isLocked && !isInPictureInPictureMode
        val fraction = if (controlsShown) {
            val playerH = binding.playerView.height
            val bottomBarH = binding.bottomBar.height
            if (playerH > 0 && bottomBarH > 0) {
                ((bottomBarH.toFloat() / playerH.toFloat()) + 0.025f).coerceIn(0.24f, 0.42f)
            } else {
                0.28f
            }
        } else {
            0.06f
        }
        subtitleBottomPaddingFraction = fraction
        subtitleView.setBottomPaddingFraction(fraction)
    }

    private fun setControlsVisible(visible: Boolean) {
        if (isInPictureInPictureMode) {
            controlsVisible = false
            binding.controlsOverlay.visibility = View.GONE
            updateSubtitleBottomPadding()
            return
        }
        controlsVisible = visible
        binding.controlsOverlay.visibility = if (visible && !isLocked) View.VISIBLE else View.GONE
        updateSubtitleBottomPadding()
        if (visible && !isLocked) {
            bumpControlsTimeout()
        } else {
            uiHandler.removeCallbacks(hideControlsRunnable)
        }
    }

    private fun bumpControlsTimeout() {
        uiHandler.removeCallbacks(hideControlsRunnable)
        if (player?.isPlaying == true && !isScrubbing && !isLocked) {
            uiHandler.postDelayed(hideControlsRunnable, 3200L)
        }
    }

    private fun showHud(text: String) {
        binding.hudBadge.text = text
        binding.hudBadge.visibility = View.VISIBLE
        uiHandler.removeCallbacks(hideHudRunnable)
        uiHandler.postDelayed(hideHudRunnable, 950L)
    }

    private fun showPlaybackError(message: String) {
        binding.loadingSpinner.visibility = View.GONE
        binding.errorMessage.text = message
        binding.btnErrorSwitchServer.visibility =
            if (config.availableServers.size > 1) View.VISIBLE else View.GONE
        binding.btnErrorExternal.visibility =
            if (config.canLaunchExternal) View.VISIBLE else View.GONE
        binding.errorOverlay.visibility = View.VISIBLE
    }

    private fun updateTimelineUi() {
        val p = player ?: return
        val pos = p.currentPosition.coerceAtLeast(0L)
        val dur = p.duration.takeIf { it > 0L } ?: 0L
        val buf = p.bufferedPosition.coerceAtLeast(0L)

        if (!isScrubbing) {
            binding.timeCurrent.text = formatTimeMs(pos)
            binding.timeTotal.text = if (showRemainingTime && dur > 0L) {
                "-${formatTimeMs((dur - pos).coerceAtLeast(0L))}"
            } else {
                formatTimeMs(dur)
            }
            if (dur > 0L) {
                binding.seekBar.progress = ((pos * 1000L) / dur).toInt().coerceIn(0, 1000)
                binding.seekBar.secondaryProgress = ((buf * 1000L) / dur).toInt().coerceIn(0, 1000)
                if (!markedWatched && pos.toDouble() / dur.toDouble() >= 0.85) {
                    markedWatched = true
                }
            }
        }
        updateSkipButtonUi()
    }

    private fun setupPortraitPlaylist() {
        val adapter = PlaylistAdapter { item ->
            switchToPlaylistIndex(item.index)
        }
        playlistAdapter = adapter
        binding.playlistRecycler.layoutManager = LinearLayoutManager(this)
        binding.playlistRecycler.adapter = adapter
        refreshPortraitPlaylist(scrollToActive = true)
    }

    private fun refreshPortraitPlaylist(scrollToActive: Boolean) {
        val adapter = playlistAdapter ?: return
        val ordered = if (playlistReversed) config.episodes.asReversed() else config.episodes
        adapter.submit(ordered, activeEpisodeIndex)
        if (scrollToActive && ordered.isNotEmpty()) {
            val posInList = ordered.indexOfFirst { it.index == activeEpisodeIndex }.coerceAtLeast(0)
            binding.playlistRecycler.post {
                val lm = binding.playlistRecycler.layoutManager as? LinearLayoutManager
                lm?.scrollToPositionWithOffset(posInList, (18 * resources.displayMetrics.density).roundToInt())
            }
        }
    }

    private fun triggerAdjacentEpisode(delta: Int, ended: Boolean) {
        if (config.episodes.size > 1) {
            val targetIdx = activeEpisodeIndex + delta
            if (targetIdx in config.episodes.indices) {
                switchToPlaylistIndex(targetIdx)
                return
            }
        }
        finishWithAction(
            action = if (delta > 0) "next" else "prev",
            ended = ended,
            bringMainToFront = !isInPictureInPictureMode,
        )
    }

    fun switchToPlaylistIndex(targetIndex: Int) {
        val target = config.episodes.getOrNull(targetIndex) ?: return
        if (targetIndex == activeEpisodeIndex && player?.playbackState != Player.STATE_ENDED) {
            player?.play()
            return
        }

        switchEpisodeJob?.cancel()
        cancelNextCountdown()
        sendCheckpoint(final = true, ended = false)

        activeEpisodeIndex = targetIndex
        val nextItem = config.episodes.getOrNull(targetIndex + 1)
        val hasPrevNow = targetIndex > 0
        val hasNextNow = targetIndex < config.episodes.lastIndex
        config = config.copy(
            episodeTitle = target.title.ifBlank {
                if (target.number.isNotBlank()) "Épisode ${target.number}" else config.title
            },
            episodeNumber = target.number,
            version = target.version.ifBlank { config.version },
            taskId = target.downloadTaskId,
            isDownloaded = target.isDownloaded,
            currentEpisodeIndex = targetIndex,
            hasPrev = hasPrevNow,
            hasNext = hasNextNow,
            nextEpisodeTitle = nextItem?.rawTitle?.ifBlank { nextItem.title }.orEmpty(),
            nextEpisodeNumber = nextItem?.number.orEmpty(),
            chapters = emptyList(),
            subtitles = emptyList(),
            audioTracks = emptyList(),
            availableQualities = LinkedHashMap(),
        )
        markedWatched = false
        initialDurationChecked = false
        enforceFreshResumeRules = true
        savedResumeMs = 0L
        selectedAudioKey = ""
        selectedSubtitleUrl = null
        binding.errorOverlay.visibility = View.GONE
        binding.loadingSpinner.visibility = View.VISIBLE
        bindConfigChrome()
        refreshPortraitPlaylist(scrollToActive = false)

        // Direct playable file:// or http:// URL when running standalone (e.g. instrumentation tests)
        if (!EngineHost.httpReady || EngineHost.port <= 0) {
            val directUrl = target.playerUrl.trim()
            if (directUrl.isNotEmpty() && resolvePlayableUri(directUrl) != null) {
                activeMediaUrl = directUrl
                config = config.copy(url = directUrl)
                player?.let { applyMediaSource(it, directUrl, 0L, playImmediately = true) }
                binding.loadingSpinner.visibility = View.GONE
                MainActivity.dispatchNativePlaybackSync(
                    buildSyncPayloadJson("episode_changed", ended = false, targetEpisodeIndex = targetIndex),
                )
            } else {
                finishWithAction(
                    action = "select_episode",
                    targetEpisodeIndex = targetIndex,
                    bringMainToFront = true,
                )
            }
            return
        }

        switchEpisodeJob = lifecycleScope.launch(Dispatchers.IO) {
            try {
                val base = EngineHost.baseUrl
                val token = EngineHost.token
                val localOnly = target.downloadTaskId.isNotBlank() && target.playerUrl.isBlank()

                // 1. Open playback session for resume position + saved track selection
                val sessionBody = JSONObject().apply {
                    if (localOnly || (target.downloadTaskId.isNotBlank() && target.isDownloaded)) {
                        put("taskId", target.downloadTaskId)
                    } else {
                        put("source", config.source)
                        put("animeUrl", config.animeUrl)
                        put("animeName", config.title)
                        val epNumInt = target.number.toDoubleOrNull()
                        put("episodeNumber", epNumInt ?: target.number)
                        put("version", target.version.ifBlank { config.version })
                    }
                }
                val sessionRes = httpJsonRequest("POST", "$base/api/playback/session", token, sessionBody.toString())
                val sessionJson = if (sessionRes.first == 200) sessionRes.second else null
                val newSessionId = sessionJson?.optString("sessionId", "").orEmpty()
                val rawResumeSec = sessionJson?.optDouble("positionSeconds", 0.0)?.takeIf { it.isFinite() && it >= 0.0 } ?: 0.0
                val rawDurSec = sessionJson?.optDouble("durationSeconds", 0.0)?.takeIf { it.isFinite() && it >= 0.0 } ?: 0.0
                val savedSelection = sessionJson?.optJSONObject("selection")
                val savedAudio = savedSelection?.optString("audio", "").orEmpty()
                val savedSub = savedSelection?.optString("subtitle", "").orEmpty()

                if (localOnly) {
                    val taskId = target.downloadTaskId
                    val tracksRes = httpJsonRequest("GET", "$base/api/media/tracks/${URLEncoder.encode(taskId, "UTF-8")}", token)
                    val tracksJson = if (tracksRes.first == 200) tracksRes.second else null
                    val parsedSubs = parseSubtitlesJsonArray(tracksJson?.optJSONArray("subtitles"), savedSub)
                    val parsedAudio = parseAudioTracksJsonArray(tracksJson?.optJSONArray("audioTracks"), savedAudio)
                    val parsedChapters = parseChaptersJsonArray(tracksJson?.optJSONArray("chapters"))
                    val chosenAudio = parsedAudio.firstOrNull { it.selected } ?: parsedAudio.firstOrNull()
                    val resolvedUrl = if (chosenAudio != null && chosenAudio.src.isNotBlank() && chosenAudio.audioIndex > 0) {
                        chosenAudio.src
                    } else {
                        "/api/media/stream/${URLEncoder.encode(taskId, "UTF-8")}"
                    }
                    val newContainer = tracksJson?.optString("container", "").orEmpty()
                    runOnUiThread {
                        if (isFinishing || isDestroyed || activeEpisodeIndex != targetIndex) return@runOnUiThread
                        applyResolvedEpisodeOnMainThread(
                            targetIndex = targetIndex,
                            streamUrl = resolvedUrl,
                            audioStreamUrl = null,
                            isHls = false,
                            isDownloaded = true,
                            container = newContainer,
                            serverType = "Local (Disque)",
                            taskId = taskId,
                            sessionId = newSessionId,
                            resumeSeconds = rawResumeSec,
                            durationSeconds = rawDurSec,
                            subtitles = parsedSubs,
                            audioTracks = parsedAudio,
                            chapters = parsedChapters,
                            availableServers = emptyList(),
                            availableQualities = LinkedHashMap(),
                            selectedQualityVal = "HD",
                        )
                    }
                } else {
                    val qs = buildString {
                        append("animeName=").append(URLEncoder.encode(config.title, "UTF-8"))
                        append("&episodeNumber=").append(URLEncoder.encode(target.number, "UTF-8"))
                        append("&episodeUrl=").append(URLEncoder.encode(target.playerUrl, "UTF-8"))
                        if (config.animeUrl.isNotBlank()) append("&animeUrl=").append(URLEncoder.encode(config.animeUrl, "UTF-8"))
                        val ver = target.version.ifBlank { config.version }
                        if (ver.isNotBlank()) append("&version=").append(URLEncoder.encode(ver, "UTF-8"))
                        if (config.source.isNotBlank()) append("&source=").append(URLEncoder.encode(config.source, "UTF-8"))
                        if (target.downloadTaskId.isNotBlank()) append("&taskId=").append(URLEncoder.encode(target.downloadTaskId, "UTF-8"))
                    }
                    val resolveRes = httpJsonRequest("GET", "$base/api/media/stream/resolve?$qs", token)
                    if (resolveRes.first == 409) {
                        // Verification challenge required — hand back to WebView seamlessly
                        runOnUiThread {
                            if (!isFinishing && !isDestroyed && activeEpisodeIndex == targetIndex) {
                                finishWithAction(
                                    action = "select_episode",
                                    targetEpisodeIndex = targetIndex,
                                    bringMainToFront = true,
                                )
                            }
                        }
                        return@launch
                    }
                    val resJson = resolveRes.second
                    val rawStream = resJson?.optString("streamUrl", "").orEmpty()
                        .ifBlank { resJson?.optString("videoUrl", "").orEmpty() }
                    if (resolveRes.first != 200 || rawStream.isBlank()) {
                        val errMsg = resJson?.optString("error", "").orEmpty()
                            .ifBlank { resJson?.optString("detail", "").orEmpty() }
                            .ifBlank { getString(R.string.player_error_title) }
                        runOnUiThread {
                            if (!isFinishing && !isDestroyed && activeEpisodeIndex == targetIndex) {
                                showPlaybackError(errMsg)
                            }
                        }
                        return@launch
                    }
                    val downloaded = resJson?.optBoolean("isDownloaded", false) == true
                    val hls = !downloaded && (resJson?.optBoolean("isHls", false) == true || rawStream.contains(".m3u8", ignoreCase = true))
                    val parsedSubs = parseSubtitlesJsonArray(resJson?.optJSONArray("subtitles"), savedSub)
                    val parsedAudio = if (downloaded) parseAudioTracksJsonArray(resJson?.optJSONArray("audioTracks"), savedAudio) else emptyList()
                    val parsedChapters = parseChaptersJsonArray(resJson?.optJSONArray("chapters"))
                    val chosenAudio = parsedAudio.firstOrNull { it.selected } ?: parsedAudio.firstOrNull()
                    val finalStreamUrl = if (chosenAudio != null && chosenAudio.src.isNotBlank() && chosenAudio.audioIndex > 0) {
                        chosenAudio.src
                    } else {
                        rawStream
                    }
                    val servers = mutableListOf<String>()
                    resJson?.optJSONArray("availableServers")?.let { arr ->
                        for (i in 0 until arr.length()) {
                            val s = arr.optString(i, "").trim()
                            if (s.isNotEmpty() && s !in servers) servers += s
                        }
                    }
                    val quals = LinkedHashMap<String, String>()
                    (resJson?.optJSONObject("qualities") ?: resJson?.optJSONObject("videoQualities"))?.let { qObj ->
                        val keys = qObj.keys()
                        while (keys.hasNext()) {
                            val k = keys.next()
                            val v = qObj.optString(k, "").trim()
                            if (k.isNotBlank() && v.isNotBlank()) quals[k] = v
                        }
                    }
                    val resolvedTaskId = resJson?.optString("taskId", "").orEmpty().ifBlank { target.downloadTaskId }
                    val compAudio = resJson?.optString("audioStreamUrl", "").orEmpty().takeIf { it.isNotBlank() }
                    runOnUiThread {
                        if (isFinishing || isDestroyed || activeEpisodeIndex != targetIndex) return@runOnUiThread
                        applyResolvedEpisodeOnMainThread(
                            targetIndex = targetIndex,
                            streamUrl = finalStreamUrl,
                            audioStreamUrl = compAudio,
                            isHls = hls,
                            isDownloaded = downloaded,
                            container = resJson?.optString("container", "").orEmpty(),
                            serverType = resJson?.optString("serverType", "").orEmpty(),
                            taskId = resolvedTaskId,
                            sessionId = newSessionId,
                            resumeSeconds = rawResumeSec,
                            durationSeconds = rawDurSec,
                            subtitles = parsedSubs,
                            audioTracks = parsedAudio,
                            chapters = parsedChapters,
                            availableServers = servers,
                            availableQualities = quals,
                            selectedQualityVal = resJson?.optString("selectedQuality", "HD").orEmpty().ifBlank { "HD" },
                        )
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    if (!isFinishing && !isDestroyed && activeEpisodeIndex == targetIndex) {
                        showPlaybackError(e.localizedMessage ?: getString(R.string.player_error_title))
                    }
                }
            }
        }
    }

    private fun applyResolvedEpisodeOnMainThread(
        targetIndex: Int,
        streamUrl: String,
        audioStreamUrl: String?,
        isHls: Boolean,
        isDownloaded: Boolean,
        container: String,
        serverType: String,
        taskId: String,
        sessionId: String,
        resumeSeconds: Double,
        durationSeconds: Double,
        subtitles: List<SubtitleSpec>,
        audioTracks: List<AudioTrackSpec>,
        chapters: List<ChapterSpec>,
        availableServers: List<String>,
        availableQualities: LinkedHashMap<String, String>,
        selectedQualityVal: String,
    ) {
        config = config.copy(
            url = streamUrl,
            audioStreamUrl = audioStreamUrl,
            isHls = isHls,
            isDownloaded = isDownloaded,
            container = container,
            serverType = serverType,
            taskId = taskId,
            sessionId = sessionId,
            resumeSeconds = resumeSeconds,
            durationSeconds = durationSeconds,
            subtitles = subtitles,
            audioTracks = audioTracks,
            chapters = chapters,
            availableServers = availableServers,
            availableQualities = availableQualities,
            selectedQuality = selectedQualityVal,
            selectedAudio = audioTracks.firstOrNull { it.selected }?.key.orEmpty(),
        )
        activeMediaUrl = streamUrl
        selectedQuality = selectedQualityVal
        selectedAudioKey = config.selectedAudio
        selectedSubtitleUrl = initialSelectedSubtitleUrl(config)
        savedResumeMs = computeEffectiveResumeMs(
            (resumeSeconds * 1000.0).toLong().coerceAtLeast(0L),
            (durationSeconds * 1000.0).toLong().coerceAtLeast(0L),
        )
        checkpointSequence = 0
        lastCheckpointMs = SystemClock.elapsedRealtime()
        trackSelector?.let { sel ->
            val pb = sel.buildUponParameters()
                .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, selectedSubtitleUrl == null && subtitles.isNotEmpty())
            sel.setParameters(pb)
        }
        bindConfigChrome()
        val exo = player
        if (exo != null) {
            if (!applyMediaSource(exo, activeMediaUrl, savedResumeMs, playImmediately = true)) {
                showPlaybackError(getString(R.string.player_error_title))
                return
            }
        } else {
            initPlayer()
        }
        MainActivity.dispatchNativePlaybackSync(
            buildSyncPayloadJson("episode_changed", ended = false, targetEpisodeIndex = targetIndex),
        )
    }

    private fun httpJsonRequest(
        method: String,
        urlString: String,
        token: String,
        body: String? = null,
    ): Pair<Int, JSONObject?> {
        val conn = (URL(urlString).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 8_000
            readTimeout = 20_000
            setRequestProperty("Accept", "application/json")
            if (token.isNotBlank()) {
                setRequestProperty("X-Animan-Session", token)
                setRequestProperty("Cookie", "animan_android_session=$token")
            }
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
            }
        }
        return try {
            if (body != null) {
                conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            val json = if (text.isNotBlank()) {
                try {
                    JSONObject(text)
                } catch (_: Exception) {
                    null
                }
            } else {
                null
            }
            code to json
        } finally {
            conn.disconnect()
        }
    }

    private fun parseSubtitlesJsonArray(arr: JSONArray?, savedChoice: String): List<SubtitleSpec> {
        if (arr == null) return emptyList()
        val list = mutableListOf<SubtitleSpec>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            val src = obj.optString("src", "").trim()
            if (src.isEmpty()) continue
            val mime = obj.optString("mimeType", "").trim().ifEmpty {
                when {
                    src.endsWith(".srt", ignoreCase = true) -> MimeTypes.APPLICATION_SUBRIP
                    src.endsWith(".ass", ignoreCase = true) || src.endsWith(".ssa", ignoreCase = true) -> MimeTypes.TEXT_SSA
                    else -> MimeTypes.TEXT_VTT
                }
            }
            val label = obj.optString("label", "")
            val lang = obj.optString("srclang", "")
            val key = JSONArray().put("subtitles").put(lang).put(label).toString()
            val sel = when {
                savedChoice == "null" -> false
                savedChoice.isNotBlank() && savedChoice != "auto" -> savedChoice == key
                else -> i == 0
            }
            list += SubtitleSpec(
                url = src,
                label = label,
                language = lang,
                mimeType = mime,
                selected = sel,
                embedded = obj.optBoolean("embedded", false),
                codec = obj.optString("codec", ""),
            )
        }
        return list
    }

    private fun parseAudioTracksJsonArray(arr: JSONArray?, savedAudioKey: String): List<AudioTrackSpec> {
        if (arr == null) return emptyList()
        val list = mutableListOf<AudioTrackSpec>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            val lang = obj.optString("srclang", "").ifBlank { obj.optString("lang", "") }
            val audioIdx = obj.optInt("index", obj.optInt("audioIndex", i))
            val label = obj.optString("label", "").ifBlank { lang.ifBlank { "Audio #${audioIdx + 1}" } }
            val key = obj.optString("key", "").ifBlank {
                JSONArray().put("audio").put(lang).put(label).toString()
            }
            list += AudioTrackSpec(
                key = key,
                label = label,
                language = lang,
                src = obj.optString("src", "").trim(),
                audioIndex = audioIdx,
                codec = obj.optString("codec", ""),
                channels = obj.optInt("channels", 0),
                selected = if (savedAudioKey.isNotBlank()) key == savedAudioKey else obj.optBoolean("default", i == 0),
            )
        }
        return list
    }

    private fun parseChaptersJsonArray(arr: JSONArray?): List<ChapterSpec> {
        if (arr == null) return emptyList()
        val list = mutableListOf<ChapterSpec>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            val startSec = obj.optDouble("startSeconds", Double.NaN)
            val endSec = obj.optDouble("endSeconds", Double.NaN)
            if (!startSec.isFinite() || !endSec.isFinite() || endSec <= startSec) continue
            list += ChapterSpec(
                startMs = (startSec * 1000.0).toLong().coerceAtLeast(0L),
                endMs = (endSec * 1000.0).toLong(),
                title = obj.optString("title", ""),
                kind = obj.optString("kind", ""),
            )
        }
        return list
    }

    private fun resolveThumbnailFetchUrl(raw: String): String? {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return null
        if (trimmed.startsWith("/")) {
            return if (EngineHost.port > 0) EngineHost.baseUrl + trimmed else null
        }
        if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
            return if (EngineHost.port > 0) {
                "${EngineHost.baseUrl}/api/media/image-proxy?url=${URLEncoder.encode(trimmed, "UTF-8")}"
            } else {
                trimmed
            }
        }
        return null
    }

    private fun loadThumbnailInto(imageView: ImageView, fallbackView: TextView, rawUrl: String) {
        val fetchUrl = resolveThumbnailFetchUrl(rawUrl)
        imageView.tag = fetchUrl
        if (fetchUrl == null) {
            imageView.setImageDrawable(null)
            fallbackView.visibility = View.VISIBLE
            return
        }
        thumbCache.get(fetchUrl)?.let { cached ->
            imageView.setImageBitmap(cached)
            fallbackView.visibility = View.GONE
            return
        }
        imageView.setImageDrawable(null)
        fallbackView.visibility = View.VISIBLE

        lifecycleScope.launch(Dispatchers.IO) {
            val bmp = try {
                val conn = (URL(fetchUrl).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 4_000
                    readTimeout = 6_000
                    if (fetchUrl.startsWith(EngineHost.baseUrl) && EngineHost.token.isNotBlank()) {
                        setRequestProperty("X-Animan-Session", EngineHost.token)
                        setRequestProperty("Cookie", "animan_android_session=${EngineHost.token}")
                    }
                }
                try {
                    if (conn.responseCode == 200) {
                        val bytes = conn.inputStream.use { it.readBytes() }
                        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
                        var sample = 1
                        while (bounds.outWidth / (sample * 2) >= 248 && bounds.outHeight / (sample * 2) >= 140) {
                            sample *= 2
                        }
                        val opts = BitmapFactory.Options().apply { inSampleSize = sample }
                        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opts)
                    } else {
                        null
                    }
                } finally {
                    conn.disconnect()
                }
            } catch (_: Exception) {
                null
            }
            if (bmp != null) {
                thumbCache.put(fetchUrl, bmp)
                runOnUiThread {
                    if (!isFinishing && !isDestroyed && imageView.tag == fetchUrl) {
                        imageView.setImageBitmap(bmp)
                        fallbackView.visibility = View.GONE
                    }
                }
            }
        }
    }

    private inner class PlaylistAdapter(
        private val onItemClick: (PlaylistItemSpec) -> Unit,
    ) : RecyclerView.Adapter<PlaylistAdapter.EpViewHolder>() {

        private var items: List<PlaylistItemSpec> = emptyList()
        private var currentActiveIdx: Int = 0

        fun submit(newItems: List<PlaylistItemSpec>, activeIdx: Int) {
            items = newItems
            currentActiveIdx = activeIdx
            notifyDataSetChanged()
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): EpViewHolder {
            val view = LayoutInflater.from(parent.context)
                .inflate(R.layout.item_portrait_episode, parent, false)
            return EpViewHolder(view)
        }

        override fun getItemCount(): Int = items.size

        override fun onBindViewHolder(holder: EpViewHolder, position: Int) {
            holder.bind(items[position])
        }

        inner class EpViewHolder(itemView: View) : RecyclerView.ViewHolder(itemView) {
            private val rowRoot: View = itemView.findViewById(R.id.epRowRoot)
            private val thumbImage: ImageView = itemView.findViewById(R.id.epThumbImage)
            private val thumbFallback: TextView = itemView.findViewById(R.id.epThumbFallback)
            private val playingBadge: TextView = itemView.findViewById(R.id.epPlayingBadge)
            private val durationBadge: TextView = itemView.findViewById(R.id.epDurationBadge)
            private val titleText: TextView = itemView.findViewById(R.id.epTitleText)
            private val metaText: TextView = itemView.findViewById(R.id.epMetaText)

            fun bind(item: PlaylistItemSpec) {
                val isActive = item.index == currentActiveIdx
                val isWatched = item.isWatched || watchedIndices.contains(item.index)

                rowRoot.setBackgroundResource(
                    if (isActive) R.drawable.portrait_playlist_item_active_bg else 0,
                )
                playingBadge.visibility = if (isActive) View.VISIBLE else View.GONE

                titleText.text = item.title.ifBlank {
                    if (item.number.isNotBlank()) "Épisode ${item.number}" else "#${item.index + 1}"
                }
                titleText.setTextColor(
                    when {
                        isActive -> ContextCompat.getColor(this@PlayerActivity, R.color.accent_teal)
                        isWatched -> Color.parseColor("#B8CBD4")
                        else -> ContextCompat.getColor(this@PlayerActivity, R.color.text_white)
                    },
                )

                val metaParts = mutableListOf<String>()
                if (isActive) metaParts += getString(R.string.player_playlist_playing)
                if (item.isDownloaded) metaParts += getString(R.string.player_playlist_downloaded)
                if (isWatched && !isActive) metaParts += getString(R.string.player_playlist_watched)
                if (item.version.isNotBlank()) metaParts += item.version.uppercase(Locale.US)
                if (metaParts.isEmpty() && config.title.isNotBlank()) metaParts += config.title
                metaText.text = metaParts.joinToString(" · ")
                metaText.visibility = if (metaText.text.isNullOrBlank()) View.GONE else View.VISIBLE

                thumbFallback.text = if (!item.isStandalone && item.number.isNotBlank()) {
                    "EP ${item.number}"
                } else {
                    "#${item.index + 1}"
                }

                val durationLabel = when {
                    item.durationSeconds > 0 -> formatTimeMs(item.durationSeconds * 1000L)
                    item.durationMinutes > 0 -> "${item.durationMinutes} min"
                    !item.isStandalone && item.number.isNotBlank() -> "EP ${item.number}"
                    else -> ""
                }
                if (durationLabel.isNotBlank()) {
                    durationBadge.text = durationLabel
                    durationBadge.visibility = View.VISIBLE
                } else {
                    durationBadge.visibility = View.GONE
                }

                val imgUrl = item.thumbnailUrl.ifBlank { config.seriesCoverUrl }
                loadThumbnailInto(thumbImage, thumbFallback, imgUrl)

                rowRoot.setOnClickListener { onItemClick(item) }
            }
        }
    }

    private fun formatByteSize(bytes: Long): String {
        if (bytes < 0L) return ""
        val kb = 1024.0
        val mb = kb * 1024.0
        val gb = mb * 1024.0
        return when {
            bytes >= gb -> String.format(Locale.getDefault(), "%.2f Go", bytes / gb)
            bytes >= mb -> String.format(Locale.getDefault(), "%.1f Mo", bytes / mb)
            bytes >= kb -> String.format(Locale.getDefault(), "%.1f Ko", bytes / kb)
            else -> "$bytes o"
        }
    }

    private fun formatIsoDateTime(iso: String): String {
        if (iso.isBlank()) return ""
        val clean = iso.trim().replace("Z", "+00:00")
        val patterns = listOf(
            "yyyy-MM-dd'T'HH:mm:ss.SSSSSSXXX",
            "yyyy-MM-dd'T'HH:mm:ss.SSSXXX",
            "yyyy-MM-dd'T'HH:mm:ssXXX",
            "yyyy-MM-dd'T'HH:mm:ss",
        )
        for (pattern in patterns) {
            try {
                val parser = SimpleDateFormat(pattern, Locale.US)
                parser.timeZone = TimeZone.getTimeZone("UTC")
                val parsed: Date = parser.parse(clean) ?: continue
                val datePart = AndroidDateFormat.getMediumDateFormat(this).format(parsed)
                val timePart = AndroidDateFormat.getTimeFormat(this).format(parsed)
                return "$datePart $timePart"
            } catch (_: Exception) {
            }
        }
        return iso
    }

    private fun prettyMediaMime(mime: String?, codecs: String?): String {
        val raw = (codecs?.takeIf { it.isNotBlank() } ?: mime.orEmpty()).lowercase(Locale.US)
        return when {
            raw.contains("hevc") || raw.contains("hvc1") || raw.contains("hev1") || raw.contains("h265") -> "HEVC (H.265)"
            raw.contains("avc") || raw.contains("h264") -> "H.264 (AVC)"
            raw.contains("av01") || raw.contains("av1") -> "AV1"
            raw.contains("vp9") || raw.contains("vp09") -> "VP9"
            raw.contains("mp4a") || raw.contains("aac") -> "AAC"
            raw.contains("opus") -> "Opus"
            raw.contains("flac") -> "FLAC"
            raw.contains("ec-3") || raw.contains("eac3") -> "E-AC-3"
            raw.contains("ac-3") || raw.contains("ac3") -> "AC-3"
            else -> mime?.substringAfter('/')?.uppercase(Locale.US).orEmpty()
        }
    }

    private var mediaInfoDialog: Dialog? = null

    private fun calibrateMediaInfoDialogWindow(dialog: Dialog) {
        val win = dialog.window ?: return
        val metrics = resources.displayMetrics
        val isLandscape = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE || isFullscreenMode
        val maxDp = if (isLandscape) 520f else 356f
        val widthRatio = if (isLandscape) 0.88f else 0.92f
        val targetWidth = min(
            (maxDp * metrics.density).roundToInt(),
            (metrics.widthPixels * widthRatio).roundToInt(),
        ).coerceAtLeast((260 * metrics.density).roundToInt())
        win.setLayout(targetWidth, WindowManager.LayoutParams.WRAP_CONTENT)
        win.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        win.setDimAmount(0.55f)
    }

    private fun bindMediaInfoDialogViews(root: View, remote: JSONObject?) {
        val p = player
        val vFmt = p?.videoFormat
        val aFmt = p?.audioFormat

        val name = remote?.optString("fileName", "").orEmpty().ifBlank {
            config.episodeTitle.ifBlank { config.title }
        }
        val location = remote?.optString("location", "").orEmpty().ifBlank {
            if (!config.isDownloaded) config.serverType.ifBlank { config.source } else ""
        }
        val created = formatIsoDateTime(remote?.optString("createdAt", "").orEmpty())
        val sizeBytes = remote?.optLong("sizeBytes", -1L) ?: -1L
        val sizeStr = if (sizeBytes > 0L) formatByteSize(sizeBytes) else ""

        val w = remote?.optInt("width", 0)?.takeIf { it > 0 } ?: (vFmt?.width?.takeIf { it > 0 } ?: 0)
        val h = remote?.optInt("height", 0)?.takeIf { it > 0 } ?: (vFmt?.height?.takeIf { it > 0 } ?: 0)
        val fps = remote?.optDouble("fps", 0.0)?.takeIf { it > 0.0 }
            ?: (vFmt?.frameRate?.toDouble()?.takeIf { it > 0.0 } ?: 0.0)
        val resStr = if (w > 0 && h > 0) {
            if (fps > 0.0) "${w}×${h} · ${String.format(Locale.US, "%.2f", fps)} fps" else "${w}×${h}"
        } else {
            ""
        }

        val durSec = remote?.optDouble("durationSeconds", 0.0)?.takeIf { it > 0.0 }
            ?: ((p?.duration?.takeIf { it > 0L }?.toDouble() ?: 0.0) / 1000.0)
        val durStr = if (durSec > 0.0) formatTimeMs((durSec * 1000.0).toLong()) else ""

        val vCodec = remote?.optString("videoCodec", "").orEmpty().ifBlank {
            prettyMediaMime(vFmt?.sampleMimeType, vFmt?.codecs)
        }
        val aCodecBase = remote?.optString("audioCodec", "").orEmpty().ifBlank {
            prettyMediaMime(aFmt?.sampleMimeType, aFmt?.codecs)
        }
        val channels = remote?.optInt("audioChannels", 0)?.takeIf { it > 0 }
            ?: (aFmt?.channelCount?.takeIf { it > 0 } ?: 0)
        val aCodec = if (aCodecBase.isNotBlank() && channels > 0) "$aCodecBase (${channels}ch)" else aCodecBase
        val containerStr = remote?.optString("container", "").orEmpty().ifBlank { config.container.uppercase(Locale.US) }
        val codecsStr = listOf(vCodec, aCodec, containerStr).filter { it.isNotBlank() }.joinToString(" · ")

        val rowName = root.findViewById<View>(R.id.infoRowName)
        val valName = root.findViewById<TextView>(R.id.infoValName)
        val isCompactLandscape = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE || isFullscreenMode
        valName.maxLines = if (isCompactLandscape) 2 else 3
        if (name.isNotBlank()) {
            valName.text = name
            rowName.visibility = View.VISIBLE
        } else {
            rowName.visibility = View.GONE
        }

        val rowLoc = root.findViewById<View>(R.id.infoRowLocation)
        val valLoc = root.findViewById<TextView>(R.id.infoValLocation)
        valLoc.maxLines = if (isCompactLandscape) 3 else 4
        if (location.isNotBlank()) {
            valLoc.text = location
            rowLoc.visibility = View.VISIBLE
            rowLoc.setOnClickListener {
                val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("path", location))
                showHud(getString(R.string.player_info_copied))
            }
        } else {
            rowLoc.visibility = View.GONE
        }

        val rowCreatedSize = root.findViewById<View>(R.id.infoRowCreatedSize)
        val cellCreated = root.findViewById<View>(R.id.infoCellCreated)
        val valCreated = root.findViewById<TextView>(R.id.infoValCreated)
        val cellSize = root.findViewById<View>(R.id.infoCellSize)
        val valSize = root.findViewById<TextView>(R.id.infoValSize)
        cellCreated.visibility = if (created.isNotBlank()) {
            valCreated.text = created
            View.VISIBLE
        } else {
            View.GONE
        }
        cellSize.visibility = if (sizeStr.isNotBlank()) {
            valSize.text = sizeStr
            View.VISIBLE
        } else {
            View.GONE
        }
        rowCreatedSize.visibility = if (created.isNotBlank() || sizeStr.isNotBlank()) View.VISIBLE else View.GONE

        val rowResDur = root.findViewById<View>(R.id.infoRowResDur)
        val cellRes = root.findViewById<View>(R.id.infoCellResolution)
        val valRes = root.findViewById<TextView>(R.id.infoValResolution)
        val cellDur = root.findViewById<View>(R.id.infoCellDuration)
        val valDur = root.findViewById<TextView>(R.id.infoValDuration)
        cellRes.visibility = if (resStr.isNotBlank()) {
            valRes.text = resStr
            View.VISIBLE
        } else {
            View.GONE
        }
        cellDur.visibility = if (durStr.isNotBlank()) {
            valDur.text = durStr
            View.VISIBLE
        } else {
            View.GONE
        }
        rowResDur.visibility = if (resStr.isNotBlank() || durStr.isNotBlank()) View.VISIBLE else View.GONE

        val rowCodecs = root.findViewById<View>(R.id.infoRowCodecs)
        val valCodecs = root.findViewById<TextView>(R.id.infoValCodecs)
        if (codecsStr.isNotBlank()) {
            valCodecs.text = codecsStr
            rowCodecs.visibility = View.VISIBLE
        } else {
            rowCodecs.visibility = View.GONE
        }
    }

    private fun showMediaInfoDialog() {
        uiHandler.removeCallbacks(hideControlsRunnable)
        mediaInfoDialog?.dismiss()

        val cardView = LayoutInflater.from(this).inflate(R.layout.dialog_media_info, null, false)
        val dialog = Dialog(this).apply {
            requestWindowFeature(Window.FEATURE_NO_TITLE)
            setContentView(cardView)
            setCanceledOnTouchOutside(true)
            setOnDismissListener {
                if (mediaInfoDialog === this) mediaInfoDialog = null
                bumpControlsTimeout()
            }
        }
        cardView.findViewById<ImageButton>(R.id.btnInfoClose).setOnClickListener { dialog.dismiss() }
        bindMediaInfoDialogViews(cardView, null)
        dialog.show()
        calibrateMediaInfoDialogWindow(dialog)
        mediaInfoDialog = dialog

        val taskId = config.taskId.trim()
        if (taskId.isNotEmpty() && EngineHost.port > 0) {
            lifecycleScope.launch(Dispatchers.IO) {
                val infoJson = try {
                    val url = URL("${EngineHost.baseUrl}/api/media/info/${URLEncoder.encode(taskId, "UTF-8")}")
                    val conn = (url.openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
                        requestMethod = "GET"
                        connectTimeout = 4000
                        readTimeout = 6000
                        if (EngineHost.token.isNotBlank()) {
                            setRequestProperty("X-Animan-Session", EngineHost.token)
                            setRequestProperty("Cookie", "animan_android_session=${EngineHost.token}")
                        }
                    }
                    try {
                        if (conn.responseCode == 200) {
                            JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
                        } else null
                    } finally {
                        conn.disconnect()
                    }
                } catch (_: Exception) {
                    null
                }
                if (infoJson != null && !isFinishing && !isDestroyed) {
                    runOnUiThread {
                        if (!isFinishing && !isDestroyed && dialog.isShowing) {
                            bindMediaInfoDialogViews(cardView, infoJson)
                            calibrateMediaInfoDialogWindow(dialog)
                        }
                    }
                }
            }
        }
    }

    private fun showTracksAndSettingsDialog() {
        val p = player ?: return
        val items = mutableListOf<String>()
        val actions = mutableListOf<() -> Unit>()

        // 1. Audio tracks (backend-probed local MKV multi-audio OR ExoPlayer in-band audio)
        val hasLocalAudioUrls = config.isDownloaded && config.audioTracks.size > 1 && config.audioTracks.any { it.src.isNotBlank() }
        val audioGroups = p.currentTracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }
        if (hasLocalAudioUrls) {
            items += "${getString(R.string.player_audio_tracks)} (${config.audioTracks.size})"
            actions += { showLocalAudioPickerDialog() }
        } else if (audioGroups.isNotEmpty()) {
            items += "${getString(R.string.player_audio_tracks)} (${audioGroups.size})"
            actions += { showTrackPickerDialog(C.TRACK_TYPE_AUDIO, getString(R.string.player_audio_tracks), allowOff = false) }
        }

        // 2. Subtitles & full styling (size, font, background opacity)
        val textGroups = p.currentTracks.groups.filter { it.type == C.TRACK_TYPE_TEXT }
        if (textGroups.isNotEmpty() || config.subtitles.isNotEmpty()) {
            val count = maxOf(textGroups.size, config.subtitles.size)
            items += "${getString(R.string.player_subtitles)} ($count)"
            actions += { showTrackPickerDialog(C.TRACK_TYPE_TEXT, getString(R.string.player_subtitles), allowOff = true) }

            items += "${getString(R.string.player_subtitle_size)}: $subtitleScalePercent%"
            actions += { showSubtitleSizePickerDialog() }

            val fontLabel = when (subtitleFont) {
                "serif" -> getString(R.string.player_subtitle_font_serif)
                "clean" -> getString(R.string.player_subtitle_font_clean)
                else -> getString(R.string.player_subtitle_font_vlc)
            }
            items += "${getString(R.string.player_subtitle_style)}: $fontLabel"
            actions += { showSubtitleFontPickerDialog() }

            items += "${getString(R.string.player_subtitle_bg)}: ${(subtitleBgOpacity * 100f).roundToInt()}%"
            actions += { showSubtitleBgPickerDialog() }
        }

        // 3. Playback Speed
        items += "${getString(R.string.player_playback_speed)}: ${formatRate(currentPlaybackRate)}×"
        actions += { showSpeedPickerDialog() }

        // 4. Skip Intro step preset (+60s/+85s/+90s/+120s)
        items += "${getString(R.string.player_skip_step)}: +${skipIntroSeconds}s"
        actions += { showSkipStepPickerDialog() }

        // 5. Auto-Play Next toggle
        items += "${getString(R.string.player_autoplay_next)}: ${getString(if (autoPlayNext) R.string.player_on else R.string.player_off)}"
        actions += {
            autoPlayNext = !autoPlayNext
            dispatchLiveSync()
            showHud("${getString(R.string.player_autoplay_next)}: ${getString(if (autoPlayNext) R.string.player_on else R.string.player_off)}")
        }

        // 6. MKV Chapters picker
        if (config.chapters.isNotEmpty()) {
            items += "${getString(R.string.player_chapters)} (${config.chapters.size})"
            actions += { showChaptersPickerDialog() }
        }

        // 7. Streaming Quality picker (in-place switch)
        if (config.availableQualities.size > 1) {
            items += "${getString(R.string.player_quality)}: $selectedQuality"
            actions += { showQualityPickerDialog() }
        }

        // 8. Streaming Server picker
        if (config.availableServers.size > 1) {
            items += "${getString(R.string.player_server)}: ${config.selectedServer}"
            actions += { showServerPickerDialog() }
        }

        // 9. External Player handoff
        items += getString(R.string.player_open_external)
        actions += { finishWithAction("open_external", bringMainToFront = true) }

        AlertDialog.Builder(this)
            .setTitle(R.string.player_tracks)
            .setItems(items.toTypedArray()) { _, which ->
                actions.getOrNull(which)?.invoke()
            }
            .show()
    }

    private fun showLocalAudioPickerDialog() {
        val tracks = config.audioTracks
        if (tracks.isEmpty()) return
        val labels = tracks.map { track ->
            buildString {
                append(track.label.ifBlank { track.language.uppercase(Locale.US) })
                if (track.codec.isNotBlank()) {
                    append(" · ")
                    append(track.codec.uppercase(Locale.US))
                    if (track.channels > 0) {
                        append(if (track.channels == 6) " 5.1" else " ${track.channels}.0")
                    }
                }
            }
        }.toTypedArray()
        val checked = tracks.indexOfFirst { it.key == selectedAudioKey || (selectedAudioKey.isBlank() && it.selected) }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_audio_tracks)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                val chosen = tracks.getOrNull(which)
                if (chosen != null && chosen.src.isNotBlank() && chosen.src != activeMediaUrl) {
                    val p = player
                    val pos = p?.currentPosition?.coerceAtLeast(0L) ?: 0L
                    val wasPlaying = p?.isPlaying == true
                    selectedAudioKey = chosen.key
                    activeMediaUrl = chosen.src
                    savedResumeMs = pos
                    enforceFreshResumeRules = false
                    if (p != null) {
                        applyMediaSource(p, activeMediaUrl, pos, playImmediately = wasPlaying)
                    }
                    dispatchLiveSync()
                    showHud(labels[which])
                }
                dialog.dismiss()
            }
            .show()
    }

    private fun showQualityPickerDialog() {
        val entries = config.availableQualities.entries.toList()
        if (entries.isEmpty()) return
        val labels = entries.map { it.key }.toTypedArray()
        val checked = entries.indexOfFirst { it.key == selectedQuality }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_quality)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                val chosen = entries.getOrNull(which)
                if (chosen != null && chosen.value.isNotBlank()) {
                    val p = player
                    val pos = p?.currentPosition?.coerceAtLeast(0L) ?: 0L
                    val wasPlaying = p?.isPlaying == true
                    selectedQuality = chosen.key
                    activeMediaUrl = chosen.value
                    savedResumeMs = pos
                    enforceFreshResumeRules = false
                    if (p != null) {
                        applyMediaSource(p, activeMediaUrl, pos, playImmediately = wasPlaying)
                    }
                    dispatchLiveSync()
                    showHud("${getString(R.string.player_quality)}: ${chosen.key}")
                }
                dialog.dismiss()
            }
            .show()
    }

    private fun showServerPickerDialog() {
        val servers = config.availableServers
        if (servers.isEmpty()) return
        val checked = servers.indexOfFirst { it == config.selectedServer }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_server)
            .setSingleChoiceItems(servers.toTypedArray(), checked) { dialog, which ->
                val chosen = servers.getOrNull(which)
                dialog.dismiss()
                if (!chosen.isNullOrBlank() && chosen != config.selectedServer) {
                    finishWithAction("change_server", extraServer = chosen, bringMainToFront = true)
                }
            }
            .show()
    }

    private fun showChaptersPickerDialog() {
        val chapters = config.chapters
        if (chapters.isEmpty()) return
        val pos = player?.currentPosition?.coerceAtLeast(0L) ?: 0L
        val labels = chapters.map { ch ->
            "${formatTimeMs(ch.startMs)} · ${ch.title.ifBlank { ch.kind.ifBlank { "Chapter" } }}"
        }.toTypedArray()
        val checked = chapters.indexOfFirst { pos >= it.startMs && pos < it.endMs }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_chapters)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                val ch = chapters.getOrNull(which)
                if (ch != null) {
                    player?.seekTo(ch.startMs)
                    updateTimelineUi()
                    showHud(ch.title.ifBlank { formatTimeMs(ch.startMs) })
                }
                dialog.dismiss()
            }
            .show()
    }

    private fun showSkipStepPickerDialog() {
        val labels = SKIP_INTRO_PRESETS.map { "+${it}s" }.toTypedArray()
        val checked = SKIP_INTRO_PRESETS.indexOfFirst { it == skipIntroSeconds }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_skip_step)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                skipIntroSeconds = SKIP_INTRO_PRESETS[which]
                updateSkipButtonUi()
                dispatchLiveSync()
                showHud("+${skipIntroSeconds}s")
                dialog.dismiss()
            }
            .show()
    }

    private fun showTrackPickerDialog(trackType: Int, title: String, allowOff: Boolean) {
        val p = player ?: return
        val selector = trackSelector ?: return
        val labels = mutableListOf<String>()
        val overrides = mutableListOf<Pair<Tracks.Group, Int>?>()
        var checked = 0

        if (allowOff) {
            labels += getString(R.string.player_subtitles_off)
            overrides += null
            val disabled = selector.parameters.disabledTrackTypes.contains(trackType)
            if (disabled) checked = 0
        }

        for (group in p.currentTracks.groups) {
            if (group.type != trackType) continue
            for (i in 0 until group.length) {
                if (!group.isTrackSupported(i)) continue
                val fmt = group.getTrackFormat(i)
                val base = fmt.label?.takeIf { it.isNotBlank() }
                    ?: fmt.language?.takeIf { it.isNotBlank() }?.uppercase(Locale.US)
                    ?: "#${labels.size + 1}"
                val meta = if (trackType == C.TRACK_TYPE_AUDIO && fmt.channelCount > 0) {
                    val ch = if (fmt.channelCount == 6) "5.1" else "${fmt.channelCount}.0"
                    "$base ($ch)"
                } else {
                    base
                }
                if (group.isTrackSelected(i)) {
                    checked = labels.size
                }
                labels += meta
                overrides += (group to i)
            }
        }

        AlertDialog.Builder(this)
            .setTitle(title)
            .setSingleChoiceItems(labels.toTypedArray(), checked) { dialog, which ->
                val choice = overrides.getOrNull(which)
                val builder = selector.buildUponParameters()
                if (choice == null) {
                    builder.setTrackTypeDisabled(trackType, true)
                    if (trackType == C.TRACK_TYPE_TEXT) selectedSubtitleUrl = null
                } else {
                    builder.setTrackTypeDisabled(trackType, false)
                    builder.setOverrideForType(TrackSelectionOverride(choice.first.mediaTrackGroup, choice.second))
                    if (trackType == C.TRACK_TYPE_TEXT) {
                        val subIdx = (which - (if (allowOff) 1 else 0)).coerceAtLeast(0)
                        selectedSubtitleUrl = config.subtitles.getOrNull(subIdx)?.url ?: selectedSubtitleUrl
                    }
                }
                selector.setParameters(builder)
                dispatchLiveSync()
                dialog.dismiss()
            }
            .show()
    }

    private fun showSpeedPickerDialog() {
        val labels = SPEED_STEPS.map { "${formatRate(it)}×" }.toTypedArray()
        val checked = SPEED_STEPS.indexOfFirst { abs(it - currentPlaybackRate) < 0.05f }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_playback_speed)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                currentPlaybackRate = SPEED_STEPS[which]
                player?.setPlaybackParameters(PlaybackParameters(currentPlaybackRate))
                applySpeedUi()
                dispatchLiveSync()
                dialog.dismiss()
            }
            .show()
    }

    private fun showSubtitleSizePickerDialog() {
        val labels = SUBTITLE_SCALE_STEPS.map { "$it%" }.toTypedArray()
        val checked = SUBTITLE_SCALE_STEPS.indexOfFirst { it == subtitleScalePercent }
            .let { if (it >= 0) it else SUBTITLE_SCALE_STEPS.indexOf(100).coerceAtLeast(0) }
        AlertDialog.Builder(this)
            .setTitle(R.string.player_subtitle_size)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                subtitleScalePercent = SUBTITLE_SCALE_STEPS[which]
                applySubtitleAppearance()
                dispatchLiveSync()
                showHud("${getString(R.string.player_subtitle_size)}: $subtitleScalePercent%")
                dialog.dismiss()
            }
            .show()
    }

    private fun showSubtitleFontPickerDialog() {
        val labels = arrayOf(
            getString(R.string.player_subtitle_font_vlc),
            getString(R.string.player_subtitle_font_clean),
            getString(R.string.player_subtitle_font_serif),
        )
        val checked = SUBTITLE_FONTS.indexOf(subtitleFont).coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_subtitle_style)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                subtitleFont = SUBTITLE_FONTS[which]
                applySubtitleAppearance()
                dispatchLiveSync()
                showHud(labels[which])
                dialog.dismiss()
            }
            .show()
    }

    private fun showSubtitleBgPickerDialog() {
        val labels = SUBTITLE_BG_OPACITIES.map { "${(it * 100f).roundToInt()}%" }.toTypedArray()
        val checked = SUBTITLE_BG_OPACITIES.indexOfFirst { abs(it - subtitleBgOpacity) < 0.05f }.coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.player_subtitle_bg)
            .setSingleChoiceItems(labels, checked) { dialog, which ->
                subtitleBgOpacity = SUBTITLE_BG_OPACITIES[which]
                applySubtitleAppearance()
                dispatchLiveSync()
                showHud("${getString(R.string.player_subtitle_bg)}: ${labels[which]}")
                dialog.dismiss()
            }
            .show()
    }

    private fun buildPipActions(): List<RemoteAction> {
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        val rewindIntent = PendingIntent.getBroadcast(
            this,
            PIP_CMD_REWIND,
            Intent(ACTION_PIP_CONTROL).setPackage(packageName).putExtra(EXTRA_PIP_CMD, PIP_CMD_REWIND),
            flags,
        )
        val toggleIntent = PendingIntent.getBroadcast(
            this,
            PIP_CMD_TOGGLE_PLAY,
            Intent(ACTION_PIP_CONTROL).setPackage(packageName).putExtra(EXTRA_PIP_CMD, PIP_CMD_TOGGLE_PLAY),
            flags,
        )
        val forwardIntent = PendingIntent.getBroadcast(
            this,
            PIP_CMD_FORWARD,
            Intent(ACTION_PIP_CONTROL).setPackage(packageName).putExtra(EXTRA_PIP_CMD, PIP_CMD_FORWARD),
            flags,
        )
        val isPlayingNow = player?.isPlaying == true
        val playPauseIcon = Icon.createWithResource(
            this,
            if (isPlayingNow) R.drawable.ic_player_pause else R.drawable.ic_player_play,
        )
        val playPauseLabel = getString(if (isPlayingNow) R.string.player_pip_pause else R.string.player_pip_play)
        return listOf(
            RemoteAction(
                Icon.createWithResource(this, R.drawable.ic_player_rewind),
                getString(R.string.player_pip_rewind),
                getString(R.string.player_pip_rewind),
                rewindIntent,
            ),
            RemoteAction(playPauseIcon, playPauseLabel, playPauseLabel, toggleIntent),
            RemoteAction(
                Icon.createWithResource(this, R.drawable.ic_player_forward),
                getString(R.string.player_pip_forward),
                getString(R.string.player_pip_forward),
                forwardIntent,
            ),
        )
    }

    private fun buildPipParams(): PictureInPictureParams {
        val builder = PictureInPictureParams.Builder()
            .setAspectRatio(videoAspectRatio)
            .setActions(buildPipActions())
        val rect = Rect()
        if (::binding.isInitialized && binding.playerView.getGlobalVisibleRect(rect) && !rect.isEmpty) {
            builder.setSourceRectHint(rect)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            builder.setAutoEnterEnabled(player?.isPlaying == true)
            builder.setSeamlessResizeEnabled(true)
        }
        return builder.build()
    }

    private fun updatePipParams() {
        if (packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) {
            try {
                setPictureInPictureParams(buildPipParams())
            } catch (_: Exception) {
            }
        }
    }

    private fun enterPipModeIfPossible() {
        if (!packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) return
        cancelNextCountdown()
        try {
            enterPictureInPictureMode(buildPipParams())
        } catch (_: Exception) {
        }
    }

    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        if (player?.isPlaying == true && !isFinishing) {
            enterPipModeIfPossible()
        }
    }

    override fun onPictureInPictureModeChanged(isInPictureInPictureMode: Boolean, newConfig: Configuration) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        if (isInPictureInPictureMode) {
            mediaInfoDialog?.dismiss()
            cancelNextCountdown()
            applyLayoutMode()
            binding.controlsOverlay.visibility = View.GONE
            binding.unlockOverlay.visibility = View.GONE
            binding.hudBadge.visibility = View.GONE
            updateSubtitleBottomPadding()
            MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("pip_enter", ended = false))
        } else if (!lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
            // User dismissed the floating PiP window (dragged to X / closed) — clean up task completely.
            finishWithAction("closed", ended = false, bringMainToFront = false)
        } else {
            // User expanded PiP back into the player!
            restoreFromPipOrBackground()
        }
    }

    private fun dispatchLiveSync() {
        MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("sync", ended = false))
    }

    private fun buildSyncPayloadJson(
        action: String,
        ended: Boolean,
        extraServer: String? = null,
        targetEpisodeIndex: Int? = null,
    ): String {
        val posSec = ((player?.currentPosition ?: savedResumeMs).coerceAtLeast(0L)) / 1000.0
        val durSec = ((player?.duration ?: 0L).coerceAtLeast(0L)) / 1000.0
        val watchedNow = markedWatched || ended || (durSec > 0.0 && posSec / durSec >= 0.85)
        return JSONObject()
            .put("action", action)
            .put("sessionId", config.sessionId)
            .put("taskId", config.taskId)
            .put("source", config.source)
            .put("animeUrl", config.animeUrl)
            .put("episodeNumber", config.episodeNumber)
            .put("episodeIndex", targetEpisodeIndex ?: activeEpisodeIndex)
            .put("version", config.version)
            .put("positionSeconds", posSec)
            .put("durationSeconds", durSec)
            .put("ended", ended)
            .put("watched", watchedNow)
            .put("playbackRate", currentPlaybackRate.toDouble())
            .put("quality", selectedQuality)
            .put("selectedAudio", selectedAudioKey.ifBlank { JSONObject.NULL })
            .put("selectedSubtitle", selectedSubtitleUrl ?: JSONObject.NULL)
            .put("skipIntroSeconds", skipIntroSeconds)
            .put("autoPlayNext", autoPlayNext)
            .put("subtitleScalePercent", subtitleScalePercent)
            .put("subtitleFont", subtitleFont)
            .put("subtitleBgOpacity", subtitleBgOpacity.toDouble())
            .apply {
                if (!extraServer.isNullOrBlank()) put("server", extraServer)
            }
            .toString()
    }

    private fun sendCheckpoint(final: Boolean, ended: Boolean) {
        val sessionId = config.sessionId
        if (!sessionId.matches(Regex("^[0-9a-f]{32}$"))) return
        if (!EngineHost.httpReady || EngineHost.port <= 0 || EngineHost.token.isBlank()) return
        val posSec = ((player?.currentPosition ?: savedResumeMs).coerceAtLeast(0L)) / 1000.0
        val durSec = ((player?.duration ?: 0L).coerceAtLeast(0L)) / 1000.0
        if (durSec <= 0.0) return

        val seq = ++checkpointSequence
        val payload = JSONObject()
            .put("sessionId", sessionId)
            .put("sequence", seq)
            .put("positionSeconds", posSec.coerceIn(0.0, 604800.0))
            .put("durationSeconds", durSec.coerceIn(0.0, 604800.0))
            .put(
                "selection",
                JSONObject()
                    .put("quality", selectedQuality.ifBlank { "HD" })
                    .put("server", config.selectedServer.ifBlank { "auto" })
                    .put("audio", selectedAudioKey.ifBlank { JSONObject.NULL }),
            )
            .put("final", final)
            .put("ended", ended)
            .toString()

        checkpointJob = lifecycleScope.launch(Dispatchers.IO) {
            try {
                val conn = URL("${EngineHost.baseUrl}/api/playback/checkpoint")
                    .openConnection(Proxy.NO_PROXY) as HttpURLConnection
                try {
                    conn.requestMethod = "POST"
                    conn.connectTimeout = 2_000
                    conn.readTimeout = 3_000
                    conn.doOutput = true
                    conn.setRequestProperty("Content-Type", "application/json")
                    conn.setRequestProperty("X-Animan-Session", EngineHost.token)
                    conn.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
                    conn.responseCode
                } finally {
                    conn.disconnect()
                }
            } catch (_: Exception) {
            }
        }
    }

    private fun finishWithAction(
        action: String,
        ended: Boolean = false,
        extraServer: String? = null,
        targetEpisodeIndex: Int? = null,
        bringMainToFront: Boolean = false,
    ) {
        cancelNextCountdown()
        if (!exitActionDispatched) {
            exitActionDispatched = true
            sendCheckpoint(final = true, ended = ended)
            MainActivity.dispatchNativePlaybackSync(
                buildSyncPayloadJson(action, ended, extraServer, targetEpisodeIndex),
            )
        }
        if (bringMainToFront && MainActivity.hasActiveInstance()) {
            try {
                val mainIntent = Intent(this, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                }
                startActivity(mainIntent)
            } catch (_: Exception) {
            }
        }
        finishAndRemoveTask()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putLong(STATE_POSITION_MS, player?.currentPosition?.coerceAtLeast(0L) ?: savedResumeMs)
        outState.putFloat(STATE_PLAYBACK_RATE, currentPlaybackRate)
        outState.putBoolean(STATE_LOCKED, isLocked)
        outState.putBoolean(STATE_FULLSCREEN_MODE, isFullscreenMode)
        outState.putBoolean(STATE_PLAYLIST_REVERSED, playlistReversed)
        outState.putInt(STATE_ACTIVE_EPISODE_INDEX, activeEpisodeIndex)
        outState.putInt(STATE_RESIZE_MODE, resizeModeIndex)
        outState.putBoolean(STATE_SHOW_REMAINING, showRemainingTime)
        outState.putInt(STATE_SKIP_INTRO_SEC, skipIntroSeconds)
        outState.putBoolean(STATE_AUTOPLAY_NEXT, autoPlayNext)
        outState.putInt(STATE_SUBTITLE_SCALE, subtitleScalePercent)
        outState.putString(STATE_SUBTITLE_FONT, subtitleFont)
        outState.putFloat(STATE_SUBTITLE_BG, subtitleBgOpacity)
        outState.putString(STATE_ACTIVE_URL, activeMediaUrl)
        outState.putString(STATE_SELECTED_QUALITY, selectedQuality)
        outState.putString(STATE_SELECTED_AUDIO, selectedAudioKey)
        outState.putString(STATE_SELECTED_SUBTITLE, selectedSubtitleUrl)
    }

    override fun onPause() {
        super.onPause()
        if (!isInPictureInPictureMode) {
            wasPlayingBeforeBackground = player?.isPlaying == true
            savedResumeMs = player?.currentPosition?.coerceAtLeast(0L) ?: savedResumeMs
            player?.pause()
            sendCheckpoint(final = false, ended = false)
        }
    }

    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations && !exitActionDispatched && isFinishing) {
            finishWithAction("closed", bringMainToFront = false)
        }
    }

    override fun onDestroy() {
        switchEpisodeJob?.cancel()
        mediaInfoDialog?.dismiss()
        mediaInfoDialog = null
        thumbCache.evictAll()
        if (activeRef?.get() === this) {
            activeRef = null
        }
        unregisterPipReceiver()
        cancelNextCountdown()
        uiHandler.removeCallbacksAndMessages(null)
        checkpointJob?.cancel()
        if (!isChangingConfigurations && !exitActionDispatched) {
            exitActionDispatched = true
            MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("closed", ended = false))
        }
        releasePlayerOnly()
        super.onDestroy()
    }

    // Instrumentation test hooks
    fun currentPositionMsForTest(): Long = player?.currentPosition?.coerceAtLeast(0L) ?: 0L
    fun durationMsForTest(): Long = player?.duration?.coerceAtLeast(0L) ?: 0L
    fun isPlayingForTest(): Boolean = player?.isPlaying == true
    fun isLockedForTest(): Boolean = isLocked
    fun isFullscreenForTest(): Boolean = isFullscreenMode
    fun activeEpisodeIndexForTest(): Int = activeEpisodeIndex
    fun playlistCountForTest(): Int = playlistAdapter?.itemCount ?: 0
    fun mediaInfoDialogForTest(): Dialog? = mediaInfoDialog
    fun openMediaInfoDialogWithMockForTest(mockJson: JSONObject? = null): Dialog? {
        showMediaInfoDialog()
        if (mockJson != null) {
            val dlg = mediaInfoDialog
            val card = dlg?.findViewById<View>(R.id.mediaInfoCard)
            if (dlg != null && card != null) {
                bindMediaInfoDialogViews(card, mockJson)
                calibrateMediaInfoDialogWindow(dlg)
            }
        }
        return mediaInfoDialog
    }
    fun subtitleBottomPaddingForTest(): Float = subtitleBottomPaddingFraction
    fun subtitleScalePercentForTest(): Int = subtitleScalePercent
    fun subtitleBgOpacityForTest(): Float = subtitleBgOpacity
    fun skipIntroSecondsForTest(): Int = skipIntroSeconds
    fun autoPlayNextForTest(): Boolean = autoPlayNext
    fun selectedQualityForTest(): String = selectedQuality
    fun mediaBadgeTextForTest(): String = binding.mediaBadge.text?.toString() ?: ""

    private fun parseLaunchConfig(raw: String?): PlayerLaunchConfig? {
        if (raw.isNullOrBlank()) return null
        return try {
            val json = JSONObject(raw)
            val url = json.optString("url", "").trim()
            if (url.isEmpty()) return null

            val headersMap = LinkedHashMap<String, String>()
            json.optJSONObject("headers")?.let { hdr ->
                val keys = hdr.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val value = hdr.optString(key, "").trim()
                    if (key.isNotBlank() && value.isNotBlank()) headersMap[key] = value
                }
            }

            val serversList = mutableListOf<String>()
            val serversArr = json.optJSONArray("availableServers") ?: JSONArray()
            for (i in 0 until serversArr.length()) {
                val s = serversArr.optString(i, "").trim()
                if (s.isNotEmpty() && s !in serversList) serversList += s
            }

            val qualitiesMap = LinkedHashMap<String, String>()
            json.optJSONObject("availableQualities")?.let { qObj ->
                val keys = qObj.keys()
                while (keys.hasNext()) {
                    val label = keys.next()
                    val qUrl = qObj.optString(label, "").trim()
                    if (label.isNotBlank() && qUrl.isNotBlank()) qualitiesMap[label] = qUrl
                }
            }

            val audioList = mutableListOf<AudioTrackSpec>()
            val audioArr = json.optJSONArray("audioTracks") ?: JSONArray()
            for (i in 0 until audioArr.length()) {
                val obj = audioArr.optJSONObject(i) ?: continue
                val key = obj.optString("key", "").trim()
                audioList += AudioTrackSpec(
                    key = key,
                    label = obj.optString("label", ""),
                    language = obj.optString("srclang", ""),
                    src = obj.optString("src", "").trim(),
                    audioIndex = obj.optInt("audioIndex", -1),
                    codec = obj.optString("codec", ""),
                    channels = obj.optInt("channels", 0),
                    selected = obj.optBoolean("selected", false),
                )
            }

            val subsList = mutableListOf<SubtitleSpec>()
            val subsArr = json.optJSONArray("subtitles") ?: JSONArray()
            for (i in 0 until subsArr.length()) {
                val obj = subsArr.optJSONObject(i) ?: continue
                val src = obj.optString("src", "").trim()
                if (src.isEmpty()) continue
                val mime = obj.optString("mimeType", "").trim().ifEmpty {
                    when {
                        src.endsWith(".srt", ignoreCase = true) -> MimeTypes.APPLICATION_SUBRIP
                        src.endsWith(".ass", ignoreCase = true) || src.endsWith(".ssa", ignoreCase = true) -> MimeTypes.TEXT_SSA
                        else -> MimeTypes.TEXT_VTT
                    }
                }
                subsList += SubtitleSpec(
                    url = src,
                    label = obj.optString("label", ""),
                    language = obj.optString("srclang", ""),
                    mimeType = mime,
                    selected = obj.optBoolean("selected", false),
                    embedded = obj.optBoolean("embedded", false),
                    codec = obj.optString("codec", ""),
                )
            }

            val chaptersList = mutableListOf<ChapterSpec>()
            val chapArr = json.optJSONArray("chapters") ?: JSONArray()
            for (i in 0 until chapArr.length()) {
                val obj = chapArr.optJSONObject(i) ?: continue
                val startSec = obj.optDouble("startSeconds", Double.NaN)
                val endSec = obj.optDouble("endSeconds", Double.NaN)
                if (!startSec.isFinite() || !endSec.isFinite() || endSec <= startSec) continue
                chaptersList += ChapterSpec(
                    startMs = (startSec * 1000.0).toLong().coerceAtLeast(0L),
                    endMs = (endSec * 1000.0).toLong(),
                    title = obj.optString("title", ""),
                    kind = obj.optString("kind", ""),
                )
            }

            val episodesList = mutableListOf<PlaylistItemSpec>()
            val epsArr = json.optJSONArray("episodes") ?: JSONArray()
            for (i in 0 until epsArr.length()) {
                val obj = epsArr.optJSONObject(i) ?: continue
                episodesList += PlaylistItemSpec(
                    index = obj.optInt("index", i),
                    number = obj.optString("number", ""),
                    title = obj.optString("title", ""),
                    rawTitle = obj.optString("rawTitle", ""),
                    version = obj.optString("version", ""),
                    isStandalone = obj.optBoolean("isStandalone", false),
                    isDownloaded = obj.optBoolean("isDownloaded", false),
                    isWatched = obj.optBoolean("isWatched", false),
                    downloadTaskId = obj.optString("downloadTaskId", "").trim(),
                    thumbnailUrl = obj.optString("thumbnailUrl", "").trim(),
                    durationSeconds = obj.optInt("durationSeconds", 0).coerceAtLeast(0),
                    durationMinutes = obj.optInt("durationMinutes", 0).coerceAtLeast(0),
                    playerUrl = obj.optString("playerUrl", "").trim(),
                )
            }

            val parsedTitle = json.optString("title", "")
            val parsedEpTitle = json.optString("episodeTitle", "")
            val parsedEpNum = json.optString("episodeNumber", "")
            val parsedDownloaded = json.optBoolean("isDownloaded", false)
            val parsedTaskId = json.optString("taskId", "")
            val parsedDurSec = json.optDouble("durationSeconds", 0.0).takeIf { it.isFinite() && it >= 0.0 } ?: 0.0
            if (episodesList.isEmpty()) {
                episodesList += PlaylistItemSpec(
                    index = 0,
                    number = parsedEpNum,
                    title = parsedEpTitle.ifBlank { parsedTitle },
                    rawTitle = parsedEpTitle,
                    version = json.optString("version", ""),
                    isStandalone = parsedEpNum.isBlank(),
                    isDownloaded = parsedDownloaded,
                    isWatched = false,
                    downloadTaskId = parsedTaskId,
                    thumbnailUrl = "",
                    durationSeconds = parsedDurSec.roundToInt(),
                    durationMinutes = 0,
                    playerUrl = url,
                )
            }
            val parsedCurrentIdx = json.optInt("currentEpisodeIndex", 0)
                .coerceIn(0, (episodesList.size - 1).coerceAtLeast(0))

            PlayerLaunchConfig(
                url = url,
                audioStreamUrl = json.optString("audioStreamUrl", "").trim().takeIf { it.isNotEmpty() },
                isHls = json.optBoolean("isHls", false),
                isDownloaded = parsedDownloaded,
                container = json.optString("container", "").trim(),
                serverType = json.optString("serverType", "").trim(),
                title = parsedTitle,
                seriesCoverUrl = json.optString("seriesCoverUrl", "").trim(),
                episodeTitle = parsedEpTitle,
                episodeNumber = parsedEpNum,
                currentEpisodeIndex = parsedCurrentIdx,
                episodes = episodesList,
                version = json.optString("version", ""),
                source = json.optString("source", ""),
                animeUrl = json.optString("animeUrl", ""),
                taskId = parsedTaskId,
                sessionId = json.optString("sessionId", ""),
                resumeSeconds = json.optDouble("resumeSeconds", 0.0).takeIf { it.isFinite() && it >= 0.0 } ?: 0.0,
                durationSeconds = parsedDurSec,
                exactResume = json.optBoolean("exactResume", false),
                skipIntroSeconds = json.optInt("skipIntroSeconds", 85).coerceIn(15, 300),
                playbackRate = json.optDouble("playbackRate", 1.0).toFloat().takeIf { it.isFinite() } ?: 1.0f,
                autoPlayNext = json.optBoolean("autoPlayNext", true),
                subtitleScalePercent = json.optInt("subtitleScalePercent", 100).coerceIn(60, 180),
                subtitleFont = json.optString("subtitleFont", "vlc").trim().lowercase(Locale.US)
                    .let { if (it in SUBTITLE_FONTS) it else "vlc" },
                subtitleBgOpacity = json.optDouble("subtitleBgOpacity", 0.0).toFloat()
                    .takeIf { it.isFinite() }?.coerceIn(0f, 1f) ?: 0f,
                hasPrev = json.optBoolean("hasPrev", false),
                hasNext = json.optBoolean("hasNext", false),
                nextEpisodeTitle = json.optString("nextEpisodeTitle", ""),
                nextEpisodeNumber = json.optString("nextEpisodeNumber", ""),
                canLaunchExternal = json.optBoolean("canLaunchExternal", true),
                selectedServer = json.optString("selectedServer", "auto"),
                availableServers = serversList,
                selectedQuality = json.optString("selectedQuality", "HD"),
                availableQualities = qualitiesMap,
                selectedAudio = json.optString("selectedAudio", ""),
                audioTracks = audioList,
                headers = headersMap,
                subtitles = subsList,
                chapters = chaptersList,
            )
        } catch (_: Exception) {
            null
        }
    }
}
