package com.animan.app.player

import android.app.PendingIntent
import android.app.PictureInPictureParams
import android.app.RemoteAction
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.Icon
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Rational
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.SeekBar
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
import java.text.DateFormat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import kotlin.math.abs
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

    data class PlayerLaunchConfig(
        val url: String,
        val audioStreamUrl: String?,
        val isHls: Boolean,
        val isDownloaded: Boolean,
        val container: String,
        val serverType: String,
        val title: String,
        val episodeTitle: String,
        val episodeNumber: String,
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
        const val EXTRA_RESUME_ONLY = "animelab_player_resume_only"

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
                putExtra(EXTRA_PAYLOAD_JSON, payloadJson)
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
                finishWithAction("next", ended = true)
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

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        activeRef = WeakReference(this)
        WindowCompat.setDecorFitsSystemWindows(window, isInMultiWindowMode)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE

        binding = ActivityPlayerBinding.inflate(layoutInflater)
        setContentView(binding.root)

        val rawPayload = intent.getStringExtra(EXTRA_PAYLOAD_JSON)
        val parsed = parseLaunchConfig(rawPayload)
        if (parsed == null) {
            finishAndRemoveTask()
            return
        }
        config = parsed

        val isRecreated = savedInstanceState != null
        enforceFreshResumeRules = !isRecreated && !config.exactResume

        if (savedInstanceState != null) {
            savedResumeMs = savedInstanceState.getLong(STATE_POSITION_MS, (config.resumeSeconds * 1000.0).toLong())
            currentPlaybackRate = savedInstanceState.getFloat(STATE_PLAYBACK_RATE, config.playbackRate)
            isLocked = savedInstanceState.getBoolean(STATE_LOCKED, false)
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
            applyConfigFields(config)
        }

        registerPipReceiver()
        setupSystemBars()
        setupInsets()
        setupControls()
        setupGestures()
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

        val rawPayload = intent.getStringExtra(EXTRA_PAYLOAD_JSON)
        val incoming = parseLaunchConfig(rawPayload) ?: run {
            restoreFromPipOrBackground()
            return
        }

        // If user tapped the exact same episode already loaded (e.g. while floating in PiP),
        // bring the player cleanly back to fullscreen without dropping playback position.
        if (sameMediaIdentity(config, incoming) && !incoming.exactResume) {
            restoreFromPipOrBackground()
            return
        }

        // Switching to a different episode or server/stream cleanly inside the existing PlayerActivity
        cancelNextCountdown()
        sendCheckpoint(final = true, ended = false)
        releasePlayerOnly()

        config = incoming
        enforceFreshResumeRules = !incoming.exactResume
        initialDurationChecked = false
        exitActionDispatched = false
        markedWatched = false
        applyConfigFields(incoming)
        bindConfigChrome()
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
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        setupSystemBars()
        binding.playerView.onResume()
        setControlsVisible(true)
        updatePipParams()
        MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("pip_exit", ended = false))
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
        WindowCompat.setDecorFitsSystemWindows(window, isInMultiWindowMode)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            if (isInMultiWindowMode) {
                show(WindowInsetsCompat.Type.systemBars())
            } else {
                hide(WindowInsetsCompat.Type.systemBars())
            }
        }
    }

    override fun onMultiWindowModeChanged(isInMultiWindowMode: Boolean, newConfig: Configuration) {
        super.onMultiWindowModeChanged(isInMultiWindowMode, newConfig)
        setupSystemBars()
        ViewCompat.requestApplyInsets(binding.playerRoot)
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
        val baseTopPadTop = binding.topBar.paddingTop
        val baseTopPadStart = binding.topBar.paddingStart
        val baseTopPadEnd = binding.topBar.paddingEnd
        val baseBotPadBottom = binding.bottomBar.paddingBottom
        val baseBotPadStart = binding.bottomBar.paddingStart
        val baseBotPadEnd = binding.bottomBar.paddingEnd

        ViewCompat.setOnApplyWindowInsetsListener(binding.playerRoot) { _, insets ->
            val safe = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or
                    WindowInsetsCompat.Type.captionBar(),
            )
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
            insets
        }
        ViewCompat.requestApplyInsets(binding.playerRoot)
    }

    private fun bindConfigChrome() {
        binding.titleText.text = config.title.ifBlank { getString(R.string.app_name) }
        binding.subtitleText.text = config.episodeTitle.ifBlank {
            if (config.episodeNumber.isNotBlank()) "Épisode ${config.episodeNumber}" else ""
        }
        binding.subtitleText.visibility = if (binding.subtitleText.text.isNullOrBlank()) View.GONE else View.VISIBLE

        val badgeParts = mutableListOf<String>()
        if (config.isDownloaded) {
            badgeParts += getString(R.string.player_local_badge)
            if (config.container.isNotBlank()) badgeParts += config.container.uppercase(Locale.US)
        } else {
            if (config.source.isNotBlank()) badgeParts += config.source
            if (config.serverType.isNotBlank()) badgeParts += config.serverType
        }
        if (badgeParts.isNotEmpty()) {
            binding.mediaBadge.text = badgeParts.joinToString(" · ")
            binding.mediaBadge.visibility = View.VISIBLE
        } else {
            binding.mediaBadge.visibility = View.GONE
        }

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
        binding.btnPrev.setOnClickListener { finishWithAction("prev", bringMainToFront = true) }
        binding.btnNext.setOnClickListener { finishWithAction("next", bringMainToFront = true) }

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
            finishWithAction("next", ended = true, bringMainToFront = true)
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
                    sendCheckpoint(final = true, ended = true)
                    if (autoPlayNext && config.hasNext && !isInPictureInPictureMode) {
                        startNextCountdown()
                    } else if (autoPlayNext && config.hasNext && isInPictureInPictureMode) {
                        finishWithAction("next", ended = true, bringMainToFront = false)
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
                return DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(parsed)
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

    private fun buildMediaInfoText(remote: JSONObject?): String {
        val p = player
        val vFmt = p?.videoFormat
        val aFmt = p?.audioFormat
        val lines = mutableListOf<String>()

        val name = remote?.optString("fileName", "").orEmpty().ifBlank {
            config.episodeTitle.ifBlank { config.title }
        }
        if (name.isNotBlank()) lines += "${getString(R.string.player_info_name)} : $name"

        val location = remote?.optString("location", "").orEmpty().ifBlank {
            if (!config.isDownloaded) config.serverType.ifBlank { config.source } else ""
        }
        if (location.isNotBlank()) lines += "${getString(R.string.player_info_location)} : $location"

        val createdRaw = remote?.optString("createdAt", "").orEmpty()
        val created = formatIsoDateTime(createdRaw)
        if (created.isNotBlank()) lines += "${getString(R.string.player_info_created)} : $created"

        val sizeBytes = remote?.optLong("sizeBytes", -1L) ?: -1L
        if (sizeBytes > 0L) lines += "${getString(R.string.player_info_size)} : ${formatByteSize(sizeBytes)}"

        val w = remote?.optInt("width", 0)?.takeIf { it > 0 } ?: (vFmt?.width?.takeIf { it > 0 } ?: 0)
        val h = remote?.optInt("height", 0)?.takeIf { it > 0 } ?: (vFmt?.height?.takeIf { it > 0 } ?: 0)
        val fps = remote?.optDouble("fps", 0.0)?.takeIf { it > 0.0 }
            ?: (vFmt?.frameRate?.toDouble()?.takeIf { it > 0.0 } ?: 0.0)
        if (w > 0 && h > 0) {
            val resStr = if (fps > 0.0) "${w}×${h} · ${String.format(Locale.US, "%.2f", fps)} fps" else "${w}×${h}"
            lines += "${getString(R.string.player_info_resolution)} : $resStr"
        }

        val durSec = remote?.optDouble("durationSeconds", 0.0)?.takeIf { it > 0.0 }
            ?: ((p?.duration?.takeIf { it > 0L }?.toDouble() ?: 0.0) / 1000.0)
        if (durSec > 0.0) {
            lines += "${getString(R.string.player_info_duration)} : ${formatTimeMs((durSec * 1000.0).toLong())}"
        }

        val vCodec = remote?.optString("videoCodec", "").orEmpty().ifBlank {
            prettyMediaMime(vFmt?.sampleMimeType, vFmt?.codecs)
        }
        val aCodecBase = remote?.optString("audioCodec", "").orEmpty().ifBlank {
            prettyMediaMime(aFmt?.sampleMimeType, aFmt?.codecs)
        }
        val channels = remote?.optInt("audioChannels", 0)?.takeIf { it > 0 }
            ?: (aFmt?.channelCount?.takeIf { it > 0 } ?: 0)
        val aCodec = if (aCodecBase.isNotBlank() && channels > 0) "$aCodecBase (${channels}ch)" else aCodecBase
        val container = remote?.optString("container", "").orEmpty().ifBlank { config.container.uppercase(Locale.US) }
        val codecsSummary = listOf(vCodec, aCodec, container).filter { it.isNotBlank() }.joinToString(" · ")
        if (codecsSummary.isNotBlank()) {
            lines += "${getString(R.string.player_info_codecs)} : $codecsSummary"
        }

        return lines.joinToString("\n\n")
    }

    private var mediaInfoDialog: AlertDialog? = null

    private fun showMediaInfoDialog() {
        uiHandler.removeCallbacks(hideControlsRunnable)
        mediaInfoDialog?.dismiss()
        val initialMessage = buildMediaInfoText(null)
        val dialog = AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle(getString(R.string.player_media_info))
            .setMessage(if (initialMessage.isNotBlank()) initialMessage else getString(R.string.player_info_loading))
            .setPositiveButton(android.R.string.ok, null)
            .setOnDismissListener {
                mediaInfoDialog = null
                bumpControlsTimeout()
            }
            .show()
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
                            val updated = buildMediaInfoText(infoJson)
                            if (updated.isNotBlank()) {
                                dialog.setMessage(updated)
                            }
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
            cancelNextCountdown()
            binding.controlsOverlay.visibility = View.GONE
            binding.unlockOverlay.visibility = View.GONE
            binding.hudBadge.visibility = View.GONE
            updateSubtitleBottomPadding()
            MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("pip_enter", ended = false))
        } else if (!lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
            // User dismissed the floating PiP window (dragged to X / closed) — clean up task completely.
            finishWithAction("closed", ended = false, bringMainToFront = false)
        } else {
            // User expanded PiP back to full screen!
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
        bringMainToFront: Boolean = false,
    ) {
        cancelNextCountdown()
        if (!exitActionDispatched) {
            exitActionDispatched = true
            sendCheckpoint(final = true, ended = ended)
            MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson(action, ended, extraServer))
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
        mediaInfoDialog?.dismiss()
        mediaInfoDialog = null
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

            PlayerLaunchConfig(
                url = url,
                audioStreamUrl = json.optString("audioStreamUrl", "").trim().takeIf { it.isNotEmpty() },
                isHls = json.optBoolean("isHls", false),
                isDownloaded = json.optBoolean("isDownloaded", false),
                container = json.optString("container", "").trim(),
                serverType = json.optString("serverType", "").trim(),
                title = json.optString("title", ""),
                episodeTitle = json.optString("episodeTitle", ""),
                episodeNumber = json.optString("episodeNumber", ""),
                version = json.optString("version", ""),
                source = json.optString("source", ""),
                animeUrl = json.optString("animeUrl", ""),
                taskId = json.optString("taskId", ""),
                sessionId = json.optString("sessionId", ""),
                resumeSeconds = json.optDouble("resumeSeconds", 0.0).takeIf { it.isFinite() && it >= 0.0 } ?: 0.0,
                durationSeconds = json.optDouble("durationSeconds", 0.0).takeIf { it.isFinite() && it >= 0.0 } ?: 0.0,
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
