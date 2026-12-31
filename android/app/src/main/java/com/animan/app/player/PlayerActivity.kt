package com.animan.app.player

import android.app.PictureInPictureParams
import android.content.Context
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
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
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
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
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.util.Locale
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
        val title: String,
        val episodeTitle: String,
        val episodeNumber: String,
        val version: String,
        val source: String,
        val animeUrl: String,
        val taskId: String,
        val sessionId: String,
        val resumeSeconds: Double,
        val skipIntroSeconds: Int,
        val playbackRate: Float,
        val autoPlayNext: Boolean,
        val subtitleScalePercent: Int,
        val subtitleFont: String,
        val subtitleBgOpacity: Float,
        val hasPrev: Boolean,
        val hasNext: Boolean,
        val nextEpisodeTitle: String,
        val headers: Map<String, String>,
        val subtitles: List<SubtitleSpec>,
        val chapters: List<ChapterSpec>,
    )

    companion object {
        const val EXTRA_PAYLOAD_JSON = "animelab_player_payload_json"
        private const val STATE_POSITION_MS = "state_position_ms"
        private const val STATE_PLAYBACK_RATE = "state_playback_rate"
        private const val STATE_LOCKED = "state_locked"
        private const val STATE_RESIZE_MODE = "state_resize_mode"
        private const val STATE_SHOW_REMAINING = "state_show_remaining"
        private const val STATE_SUBTITLE_SCALE = "state_subtitle_scale"
        private const val STATE_SUBTITLE_FONT = "state_subtitle_font"

        private val SPEED_STEPS = floatArrayOf(0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 1.75f, 2.0f)
        private val SUBTITLE_SCALE_STEPS = intArrayOf(70, 85, 100, 115, 130, 150)
        private val SUBTITLE_FONTS = arrayOf("vlc", "clean", "serif")
        private val RESIZE_MODES = intArrayOf(
            AspectRatioFrameLayout.RESIZE_MODE_FIT,
            AspectRatioFrameLayout.RESIZE_MODE_ZOOM,
            AspectRatioFrameLayout.RESIZE_MODE_FILL,
        )

        fun createIntent(context: Context, payloadJson: String): Intent =
            Intent(context, PlayerActivity::class.java).apply {
                putExtra(EXTRA_PAYLOAD_JSON, payloadJson)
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

    private val uiHandler = Handler(Looper.getMainLooper())
    private var isScrubbing = false
    private var controlsVisible = true
    private var isLocked = false
    private var showRemainingTime = false
    private var resizeModeIndex = 0
    private var currentPlaybackRate = 1.0f
    private var subtitleScalePercent = 100
    private var subtitleFont = "vlc"
    private var subtitleBgOpacity = 0.0f
    private var subtitleBottomPaddingFraction = 0.28f
    private var savedResumeMs = 0L
    private var checkpointSequence = 0
    private var lastCheckpointMs = 0L
    private var exitActionDispatched = false
    private var markedWatched = false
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
        WindowCompat.setDecorFitsSystemWindows(window, isInMultiWindowMode)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE

        binding = ActivityPlayerBinding.inflate(layoutInflater)
        setContentView(binding.root)

        val rawPayload = intent.getStringExtra(EXTRA_PAYLOAD_JSON)
        val parsed = parseLaunchConfig(rawPayload)
        if (parsed == null) {
            finish()
            return
        }
        config = parsed

        if (savedInstanceState != null) {
            savedResumeMs = savedInstanceState.getLong(STATE_POSITION_MS, (config.resumeSeconds * 1000.0).toLong())
            currentPlaybackRate = savedInstanceState.getFloat(STATE_PLAYBACK_RATE, config.playbackRate)
            isLocked = savedInstanceState.getBoolean(STATE_LOCKED, false)
            resizeModeIndex = savedInstanceState.getInt(STATE_RESIZE_MODE, 0).coerceIn(0, RESIZE_MODES.lastIndex)
            showRemainingTime = savedInstanceState.getBoolean(STATE_SHOW_REMAINING, false)
            subtitleScalePercent = savedInstanceState.getInt(STATE_SUBTITLE_SCALE, config.subtitleScalePercent).coerceIn(60, 180)
            subtitleFont = savedInstanceState.getString(STATE_SUBTITLE_FONT, config.subtitleFont) ?: config.subtitleFont
            subtitleBgOpacity = config.subtitleBgOpacity
        } else {
            savedResumeMs = (config.resumeSeconds * 1000.0).toLong().coerceAtLeast(0L)
            currentPlaybackRate = config.playbackRate.coerceIn(0.25f, 4.0f)
            subtitleScalePercent = config.subtitleScalePercent.coerceIn(60, 180)
            subtitleFont = config.subtitleFont
            subtitleBgOpacity = config.subtitleBgOpacity
        }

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
                finishWithAction("closed")
            }
        })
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

    override fun onResume() {
        super.onResume()
        if (!isInPictureInPictureMode) {
            setupSystemBars()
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

    private fun setupControls() {
        binding.titleText.text = config.title.ifBlank { getString(R.string.app_name) }
        binding.subtitleText.text = config.episodeTitle.ifBlank {
            if (config.episodeNumber.isNotBlank()) "Épisode ${config.episodeNumber}" else ""
        }
        binding.subtitleText.visibility = if (binding.subtitleText.text.isNullOrBlank()) View.GONE else View.VISIBLE

        binding.btnPrev.visibility = if (config.hasPrev) View.VISIBLE else View.GONE
        binding.btnNext.visibility = if (config.hasNext) View.VISIBLE else View.GONE
        val pipSupported = packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)
        binding.btnPip.visibility = if (pipSupported) View.VISIBLE else View.GONE

        binding.btnBack.setOnClickListener { finishWithAction("closed") }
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
        binding.btnPrev.setOnClickListener { finishWithAction("prev") }
        binding.btnNext.setOnClickListener { finishWithAction("next") }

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

        binding.btnErrorRetry.setOnClickListener {
            binding.errorOverlay.visibility = View.GONE
            player?.prepare()
            player?.play()
        }
        binding.btnErrorWebFallback.setOnClickListener {
            finishWithAction("fallback_web")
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

        applyResizeModeUi()
        applySpeedUi()
        updateSkipButtonUi()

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

    private fun initPlayer() {
        val selector = DefaultTrackSelector(this).apply {
            setParameters(buildUponParameters().setPreferredTextLanguage(Locale.getDefault().language))
        }
        trackSelector = selector

        val resolvedMediaUri = resolvePlayableUri(config.url)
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
        val mediaSourceFactory = DefaultMediaSourceFactory(dataSourceFactory)

        val audioAttrs = AudioAttributes.Builder()
            .setUsage(C.USAGE_MEDIA)
            .setContentType(C.AUDIO_CONTENT_TYPE_MOVIE)
            .build()

        val exo = ExoPlayer.Builder(this)
            .setTrackSelector(selector)
            .setMediaSourceFactory(mediaSourceFactory)
            .setAudioAttributes(audioAttrs, true)
            .setHandleAudioBecomingNoisy(true)
            .build()

        player = exo
        binding.playerView.player = exo
        applySubtitleAppearance()
        binding.playerView.resizeMode = RESIZE_MODES[resizeModeIndex]

        val subtitleConfigs = config.subtitles.mapNotNull { sub ->
            val subUri = resolvePlayableUri(sub.url) ?: return@mapNotNull null
            MediaItem.SubtitleConfiguration.Builder(subUri)
                .setMimeType(sub.mimeType)
                .setLanguage(sub.language.ifBlank { null })
                .setLabel(sub.label.ifBlank { sub.language.uppercase(Locale.US) })
                .setSelectionFlags(if (sub.selected) C.SELECTION_FLAG_DEFAULT else 0)
                .build()
        }

        val mediaItemBuilder = MediaItem.Builder()
            .setUri(resolvedMediaUri)
            .setSubtitleConfigurations(subtitleConfigs)
        if (config.isHls || resolvedMediaUri.toString().contains(".m3u8", ignoreCase = true)) {
            mediaItemBuilder.setMimeType(MimeTypes.APPLICATION_M3U8)
        }
        val mainItem = mediaItemBuilder.build()

        val companionAudioUri = config.audioStreamUrl?.let { resolvePlayableUri(it) }
        if (companionAudioUri != null) {
            val videoSource = mediaSourceFactory.createMediaSource(mainItem)
            val audioSource = mediaSourceFactory.createMediaSource(MediaItem.fromUri(companionAudioUri))
            exo.setMediaSource(MergingMediaSource(videoSource, audioSource))
        } else {
            exo.setMediaItem(mainItem)
        }

        exo.setPlaybackParameters(PlaybackParameters(currentPlaybackRate))
        if (savedResumeMs > 1_000L) {
            exo.seekTo(savedResumeMs)
        }

        exo.addListener(object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                binding.loadingSpinner.visibility =
                    if (playbackState == Player.STATE_BUFFERING) View.VISIBLE else View.GONE
                updatePlayPauseIcon()
                updateTimelineUi()
                if (playbackState == Player.STATE_READY) {
                    binding.errorOverlay.visibility = View.GONE
                    updatePipParams()
                } else if (playbackState == Player.STATE_ENDED) {
                    markedWatched = true
                    sendCheckpoint(final = true, ended = true)
                    if (config.autoPlayNext && config.hasNext) {
                        finishWithAction("next", ended = true)
                    } else {
                        setControlsVisible(true)
                    }
                }
            }

            override fun onIsPlayingChanged(isPlaying: Boolean) {
                updatePlayPauseIcon()
                updatePipParams()
                if (isPlaying) {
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

        exo.prepare()
        exo.playWhenReady = true
        lastCheckpointMs = SystemClock.elapsedRealtime()
        uiHandler.post(progressTicker)
        bumpControlsTimeout()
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
            (chapter.kind == "intro" || chapter.kind == "outro") &&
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
                if (chapter.kind == "outro") getString(R.string.player_skip_chapter_outro)
                else getString(R.string.player_skip_chapter_intro),
            )
            updateTimelineUi()
        } else {
            seekBySeconds(config.skipIntroSeconds, showRipple = false)
        }
    }

    private fun updateSkipButtonUi() {
        val pos = player?.currentPosition?.coerceAtLeast(0L) ?: 0L
        val chapter = activeChapterAt(pos)
        binding.btnSkipIntro.text = when (chapter?.kind) {
            "intro" -> getString(R.string.player_skip_chapter_intro)
            "outro" -> getString(R.string.player_skip_chapter_outro)
            else -> "+${config.skipIntroSeconds}s"
        }
    }

    private fun cyclePlaybackSpeed() {
        val idx = SPEED_STEPS.indexOfFirst { abs(it - currentPlaybackRate) < 0.05f }
        currentPlaybackRate = SPEED_STEPS[(idx + 1) % SPEED_STEPS.size]
        player?.setPlaybackParameters(PlaybackParameters(currentPlaybackRate))
        applySpeedUi()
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

    private fun showTracksAndSettingsDialog() {
        val p = player ?: return
        val items = mutableListOf<String>()
        val actions = mutableListOf<() -> Unit>()

        // Audio tracks
        val audioGroups = p.currentTracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }
        if (audioGroups.isNotEmpty()) {
            items += "${getString(R.string.player_audio_tracks)} (${audioGroups.size})"
            actions += { showTrackPickerDialog(C.TRACK_TYPE_AUDIO, getString(R.string.player_audio_tracks), allowOff = false) }
        }

        // Subtitles
        val textGroups = p.currentTracks.groups.filter { it.type == C.TRACK_TYPE_TEXT }
        if (textGroups.isNotEmpty()) {
            items += "${getString(R.string.player_subtitles)} (${textGroups.size})"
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
        }

        // Speed
        items += "${getString(R.string.player_playback_speed)}: ${formatRate(currentPlaybackRate)}×"
        actions += { showSpeedPickerDialog() }

        // Web player fallback
        items += getString(R.string.player_open_web_fallback)
        actions += { finishWithAction("fallback_web") }

        // External player
        items += getString(R.string.player_open_external)
        actions += { finishWithAction("open_external") }

        AlertDialog.Builder(this)
            .setTitle(R.string.player_tracks)
            .setItems(items.toTypedArray()) { _, which ->
                actions.getOrNull(which)?.invoke()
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
                val label = fmt.label?.takeIf { it.isNotBlank() }
                    ?: fmt.language?.takeIf { it.isNotBlank() }?.uppercase(Locale.US)
                    ?: "#${labels.size + 1}"
                if (group.isTrackSelected(i)) {
                    checked = labels.size
                }
                labels += label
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
                } else {
                    builder.setTrackTypeDisabled(trackType, false)
                    builder.setOverrideForType(TrackSelectionOverride(choice.first.mediaTrackGroup, choice.second))
                }
                selector.setParameters(builder)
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
                showHud(labels[which])
                dialog.dismiss()
            }
            .show()
    }

    private fun buildPipParams(): PictureInPictureParams {
        val builder = PictureInPictureParams.Builder()
            .setAspectRatio(Rational(16, 9))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            builder.setAutoEnterEnabled(player?.isPlaying == true)
        }
        return builder.build()
    }

    private fun updatePipParams() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
            packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)
        ) {
            try {
                setPictureInPictureParams(buildPipParams())
            } catch (_: Exception) {
            }
        }
    }

    private fun enterPipModeIfPossible() {
        if (!packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) return
        try {
            enterPictureInPictureMode(buildPipParams())
        } catch (_: Exception) {
        }
    }

    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        if (player?.isPlaying == true) {
            enterPipModeIfPossible()
        }
    }

    override fun onPictureInPictureModeChanged(isInPictureInPictureMode: Boolean, newConfig: Configuration) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        if (isInPictureInPictureMode) {
            binding.controlsOverlay.visibility = View.GONE
            binding.unlockOverlay.visibility = View.GONE
            binding.hudBadge.visibility = View.GONE
            updateSubtitleBottomPadding()
        } else {
            setupSystemBars()
            setControlsVisible(true)
        }
    }

    private fun buildSyncPayloadJson(action: String, ended: Boolean): String {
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
                    .put("quality", "HD")
                    .put("server", "auto"),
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

    private fun finishWithAction(action: String, ended: Boolean = false) {
        if (!exitActionDispatched) {
            exitActionDispatched = true
            sendCheckpoint(final = true, ended = ended)
            MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson(action, ended))
        }
        finish()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putLong(STATE_POSITION_MS, player?.currentPosition?.coerceAtLeast(0L) ?: savedResumeMs)
        outState.putFloat(STATE_PLAYBACK_RATE, currentPlaybackRate)
        outState.putBoolean(STATE_LOCKED, isLocked)
        outState.putInt(STATE_RESIZE_MODE, resizeModeIndex)
        outState.putBoolean(STATE_SHOW_REMAINING, showRemainingTime)
        outState.putInt(STATE_SUBTITLE_SCALE, subtitleScalePercent)
        outState.putString(STATE_SUBTITLE_FONT, subtitleFont)
    }

    override fun onPause() {
        super.onPause()
        if (!isInPictureInPictureMode) {
            savedResumeMs = player?.currentPosition?.coerceAtLeast(0L) ?: savedResumeMs
            player?.pause()
            sendCheckpoint(final = false, ended = false)
        }
    }

    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations && !exitActionDispatched && isFinishing) {
            finishWithAction("closed")
        }
    }

    override fun onDestroy() {
        uiHandler.removeCallbacksAndMessages(null)
        checkpointJob?.cancel()
        if (!isChangingConfigurations && !exitActionDispatched) {
            exitActionDispatched = true
            MainActivity.dispatchNativePlaybackSync(buildSyncPayloadJson("closed", ended = false))
        }
        mediaSession?.release()
        mediaSession = null
        binding.playerView.player = null
        player?.release()
        player = null
        super.onDestroy()
    }

    // Instrumentation test hooks
    fun currentPositionMsForTest(): Long = player?.currentPosition?.coerceAtLeast(0L) ?: 0L
    fun durationMsForTest(): Long = player?.duration?.coerceAtLeast(0L) ?: 0L
    fun isPlayingForTest(): Boolean = player?.isPlaying == true
    fun isLockedForTest(): Boolean = isLocked
    fun subtitleBottomPaddingForTest(): Float = subtitleBottomPaddingFraction
    fun subtitleScalePercentForTest(): Int = subtitleScalePercent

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
                title = json.optString("title", ""),
                episodeTitle = json.optString("episodeTitle", ""),
                episodeNumber = json.optString("episodeNumber", ""),
                version = json.optString("version", ""),
                source = json.optString("source", ""),
                animeUrl = json.optString("animeUrl", ""),
                taskId = json.optString("taskId", ""),
                sessionId = json.optString("sessionId", ""),
                resumeSeconds = json.optDouble("resumeSeconds", 0.0).takeIf { it.isFinite() && it >= 0.0 } ?: 0.0,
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
                headers = headersMap,
                subtitles = subsList,
                chapters = chaptersList,
            )
        } catch (_: Exception) {
            null
        }
    }
}
