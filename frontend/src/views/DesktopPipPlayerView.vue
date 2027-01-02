<template>
  <div
    ref="stageRef"
    class="desktop-pip-shell"
    :class="{ 'controls-hidden': !controlsBarShown }"
    :style="subtitleCssVars"
    data-testid="desktop-pip-player"
    @pointermove="bumpControls"
    @pointerdown="onStagePointerDown"
    @pointerup="onStagePointerUp"
    @dblclick="onStageDoubleClick"
    @contextmenu.prevent
  >
    <div v-if="!handoff" class="pip-empty-state">
      <p>{{ $t('ui.resolving_video_stream') }}</p>
      <button type="button" class="btn btn-secondary btn-sm" @click="closePip">
        {{ $t('ui.close') }}
      </button>
    </div>

    <template v-else>
      <video
        ref="videoRef"
        class="pip-video"
        :class="{ 'aspect-cover': uxPrefs.aspectMode === 'cover' }"
        autoplay
        playsinline
        :crossorigin="videoCrossOrigin"
        @play="onPlay"
        @pause="onPause"
        @timeupdate="onTimeUpdate"
        @progress="onProgress"
        @loadedmetadata="onMetadataLoaded"
        @seeking="onSeeking"
        @ratechange="onRateChange"
        @volumechange="onVolumeChange"
        @ended="onEnded"
      >
        <track
          v-for="(sub, i) in handoff.subtitles"
          :key="sub.src || i"
          :kind="sub.kind || 'captions'"
          :label="sub.label ? tx(sub.label) : $t('ui.french_lang')"
          :srclang="sub.srclang || 'fr'"
          :src="sub.src"
          :default="selectedSubtitle === sub.src"
          @load="syncSubtitleTracks"
        />
      </video>

      <audio
        v-if="handoff.audioStreamUrl"
        ref="companionAudioRef"
        :src="handoff.audioStreamUrl"
        preload="auto"
        crossorigin="anonymous"
        style="display: none"
      />

      <PlayerSubtitlesOverlay
        v-if="Boolean(selectedSubtitle)"
        :cues="activeSubtitleCues"
        :font="uxPrefs.subtitleFont"
        :font-size-px="subtitleMetrics.fontSizePx"
        :stroke-px="subtitleMetrics.strokePx"
        :shadow-px="subtitleMetrics.shadowPx"
        :bg-opacity="uxPrefs.subtitleBgOpacity"
        :bottom-offset-px="subtitleBottomOffsetPx"
        :max-width-css="subtitleMetrics.maxWidthCss"
      />

      <div v-if="hudMessage" class="pip-hud-toast" role="status" data-testid="desktop-pip-hud">
        {{ hudMessage }}
      </div>

      <!-- Top Floating Bar -->
      <div
        class="pip-topbar"
        :class="{ 'is-visible': controlsBarShown }"
        @pointerdown.stop
        @pointermove.stop
        @pointerup.stop
        @click.stop
        @dblclick.stop
      >
        <div class="pip-title-wrap">
          <span class="pip-title">{{ tx(handoff.animeTitle) }}</span>
          <span class="pip-subtitle">
            {{ $t('ui.episode') }} {{ tx(handoff.episode?.number) }}
          </span>
        </div>
        <div class="pip-top-actions">
          <button
            type="button"
            class="pip-icon-btn"
            data-testid="desktop-pip-restore-btn"
            :title="$t('ui.player_exit_pip')"
            :aria-label="$t('ui.player_exit_pip')"
            @click="restoreToMain"
          >
            <Maximize2 :size="15" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="pip-icon-btn"
            data-testid="desktop-pip-close-btn"
            :title="$t('ui.close_escape')"
            :aria-label="$t('ui.close_escape')"
            @click="closePip"
          >
            <X :size="15" aria-hidden="true" />
          </button>
        </div>
      </div>

      <!-- Contextual Chapter Skip Pill -->
      <button
        v-if="activeSkipChapter"
        type="button"
        class="pip-chapter-skip"
        :style="{ bottom: `${chapterSkipBottomPx}px` }"
        @pointerdown.stop
        @pointerup.stop
        @click.stop="skipActiveChapter"
      >
        <FastForward :size="13" aria-hidden="true" />
        <span>{{ activeSkipChapterLabel }}</span>
      </button>

      <!-- Compact Cinema Bottom Controls -->
      <PlayerControlsBar
        ref="controlsBarRef"
        :visible="controlsBarShown"
        :is-playing="isPlaying"
        :current-time="currentTime"
        :duration="duration"
        :buffered-end="bufferedEnd"
        :volume="volume"
        :muted="muted"
        :skip-intro-seconds="uxPrefs.skipIntroSeconds"
        :has-subtitles="handoff.subtitles.length > 0"
        :subtitles-active="Boolean(selectedSubtitle)"
        :pip-supported="true"
        :is-pip="true"
        :is-fullscreen="false"
        :aspect-mode="uxPrefs.aspectMode"
        :show-remaining-time="uxPrefs.showRemainingTime"
        :chapters="handoff.chapters"
        :compact-pip="true"
        @toggle-play="togglePlayPause"
        @seek-to="seekTo"
        @seek-delta="seekBy"
        @skip-intro="skipIntro"
        @toggle-mute="toggleMute"
        @set-volume="setVolume"
        @toggle-subtitles="toggleSubtitlesQuick"
        @toggle-aspect="toggleAspectMode"
        @toggle-pip="restoreToMain"
        @toggle-fullscreen="restoreToMain"
        @toggle-remaining="toggleRemainingTime"
        @scrub-state="onScrubState"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { FastForward, Maximize2, X } from 'lucide-vue-next'
import type Hls from 'hls.js'
import { api } from '@/api/client'
import { tx } from '@/utils/locale'
import { closeDesktopPipWindow, restoreDesktopPipWindow } from '@/utils/platform'
import {
  clearDesktopPipHandoff,
  postDesktopPipChannel,
  readDesktopPipHandoff,
  type DesktopPipHandoff,
  type DesktopPipSyncDetail,
} from '@/utils/desktopPip'
import {
  PLAYBACK_SPEED_STEPS,
  clampSeekTime,
  computeResponsiveSubtitleMetrics,
  findActiveSkipChapter,
  formatPlayerTime,
  isPlayerShortcutEditableTarget,
  readPlayerUxPreferences,
  writePlayerUxPreferences,
} from '@/utils/playerPreferences'
import PlayerControlsBar from '@/components/player/PlayerControlsBar.vue'
import PlayerSubtitlesOverlay from '@/components/player/PlayerSubtitlesOverlay.vue'

const route = useRoute()
const { t: tUi } = useI18n()

const stageRef = ref<HTMLElement | null>(null)
const videoRef = ref<HTMLVideoElement | null>(null)
const companionAudioRef = ref<HTMLAudioElement | null>(null)
const controlsBarRef = ref<{
  barRef?: HTMLElement | null
  trackRef?: HTMLElement | null
} | null>(null)

const handoff = ref<DesktopPipHandoff | null>(null)
const uxPrefs = reactive(readPlayerUxPreferences())
const selectedSubtitle = ref<string | null>(null)
const selectedAudio = ref<string | null>(null)
const playbackRate = ref(1.0)
const isPlaying = ref(false)
const isScrubbing = ref(false)
const controlsVisible = ref(true)
const currentTime = ref(0)
const duration = ref(0)
const bufferedEnd = ref(0)
const volume = ref(1)
const muted = ref(false)
const hudMessage = ref('')
const activeSubtitleCues = ref<string[]>([])

const stageWidth = ref(480)
const stageHeight = ref(270)
const videoAspect = ref(16 / 9)
const controlsBarHeight = ref(68)

let hlsInstance: Hls | null = null
let trackedCueTrack: TextTrack | null = null
let stageResizeObserver: ResizeObserver | null = null
let controlsTimer: ReturnType<typeof setTimeout> | null = null
let hudTimer: ReturnType<typeof setTimeout> | null = null
let lastSubtitleSrc: string | null = null
let checkpointSequence = 1000
let lastCheckpointAt = 0
let markedWatched = false
let initialSeekDone = false
let syncedOnExit = false
let stagePointerActive = false

const controlsBarShown = computed(
  () => controlsVisible.value || !isPlaying.value || isScrubbing.value,
)

const videoCrossOrigin = computed(() =>
  handoff.value && (handoff.value.videoUrl.startsWith('/') || handoff.value.subtitles.length > 0)
    ? 'anonymous'
    : undefined,
)

const subtitleMetrics = computed(() =>
  computeResponsiveSubtitleMetrics(
    stageWidth.value,
    stageHeight.value,
    uxPrefs.subtitleScalePercent,
    videoAspect.value,
  ),
)

const subtitleBottomOffsetPx = computed(() => {
  if (controlsBarShown.value) {
    return Math.max(controlsBarHeight.value + 6, subtitleMetrics.value.bottomMarginPx)
  }
  return subtitleMetrics.value.bottomMarginPx
})

const chapterSkipBottomPx = computed(() =>
  controlsBarShown.value
    ? Math.max(74, controlsBarHeight.value + 10)
    : Math.max(14, subtitleMetrics.value.bottomMarginPx),
)

const subtitleCssVars = computed(() => ({
  '--cue-font-size': `${subtitleMetrics.value.fontSizePx}px`,
  '--cue-bg-color': `rgba(8, 11, 20, ${uxPrefs.subtitleBgOpacity})`,
}))

const activeSkipChapter = computed(() =>
  findActiveSkipChapter(handoff.value?.chapters, currentTime.value),
)

const activeSkipChapterLabel = computed(() => {
  const kind = activeSkipChapter.value?.kind
  if (kind === 'outro') return tUi('ui.player_skip_outro')
  if (kind === 'recap') return tUi('ui.player_skip_recap')
  return tUi('ui.player_skip_intro')
})

function showHud(text: string) {
  hudMessage.value = text
  if (hudTimer) clearTimeout(hudTimer)
  hudTimer = setTimeout(() => {
    hudMessage.value = ''
  }, 900)
}

function bumpControls() {
  controlsVisible.value = true
  if (controlsTimer) clearTimeout(controlsTimer)
  if (isPlaying.value && !isScrubbing.value) {
    controlsTimer = setTimeout(() => {
      if (isPlaying.value && !isScrubbing.value) controlsVisible.value = false
    }, 2400)
  }
}

function measureStageBox() {
  const stage = stageRef.value
  if (!stage || typeof stage.getBoundingClientRect !== 'function') return
  const rect = stage.getBoundingClientRect()
  if (rect.width > 0 && rect.height > 0) {
    stageWidth.value = rect.width
    stageHeight.value = rect.height
  }
  const track = controlsBarRef.value?.trackRef
  const bar = controlsBarRef.value?.barRef
  if (track && typeof track.getBoundingClientRect === 'function') {
    const dist = Math.round(rect.bottom - track.getBoundingClientRect().top)
    if (dist > 20) controlsBarHeight.value = dist
  } else if (bar && typeof bar.getBoundingClientRect === 'function') {
    const h = bar.getBoundingClientRect().height
    if (h > 20) controlsBarHeight.value = Math.max(44, Math.round(h - 14))
  }
}

function syncCompanionAudio(forceSeek = false) {
  const video = videoRef.value
  const audio = companionAudioRef.value
  if (!video || !audio || !handoff.value?.audioStreamUrl) return
  audio.volume = video.volume
  audio.muted = video.muted
  if (Number.isFinite(video.playbackRate) && video.playbackRate > 0) {
    audio.playbackRate = video.playbackRate
  }
  if (forceSeek || Math.abs((audio.currentTime || 0) - (video.currentTime || 0)) > 0.35) {
    try {
      audio.currentTime = video.currentTime
    } catch {
      /* ignore before metadata */
    }
  }
}

function buildSyncDetail(
  action: DesktopPipSyncDetail['action'],
  ended = false,
): DesktopPipSyncDetail {
  const v = videoRef.value
  const pos = v && Number.isFinite(v.currentTime) ? v.currentTime : currentTime.value
  const dur = v && Number.isFinite(v.duration) && v.duration > 0 ? v.duration : duration.value
  const h = handoff.value
  return {
    action,
    handoffId: h?.id,
    positionSeconds: ended ? 0 : pos,
    durationSeconds: dur,
    playbackRate: playbackRate.value,
    volume: volume.value,
    muted: muted.value,
    paused: Boolean(v ? v.paused : !isPlaying.value),
    ended,
    watched: markedWatched || ended || (dur > 0 && pos / dur >= 0.85),
    selectedSubtitle: selectedSubtitle.value,
    selectedAudio: selectedAudio.value,
    animeUrl: h?.animeUrl,
    animeTitle: h?.animeTitle,
    episodeNumber: h?.episode?.number,
    version: h?.episode?.version || '',
  }
}

function persistCheckpoint(final = false, ended = false) {
  const h = handoff.value
  const v = videoRef.value
  if (!h || !v) return
  const pos = Number.isFinite(v.currentTime) ? v.currentTime : currentTime.value
  const dur = Number.isFinite(v.duration) && v.duration > 0 ? v.duration : duration.value
  if (dur <= 0) return
  const now = Date.now()
  if (!final && !ended && now - lastCheckpointAt < 5000) return
  lastCheckpointAt = now
  if (h.sessionId && /^[0-9a-f]{32}$/.test(h.sessionId) && api.savePlaybackCheckpoint) {
    void api
      .savePlaybackCheckpoint({
        sessionId: h.sessionId,
        sequence: ++checkpointSequence,
        positionSeconds: Math.min(pos, dur, 604800),
        durationSeconds: Math.min(dur, 604800),
        selection: {
          quality: h.selectedQuality || 'HD',
          server: h.selectedServer || 'auto',
          subtitle: selectedSubtitle.value ? 'auto' : null,
          audio: selectedAudio.value,
        },
        final,
        ended,
      })
      .catch(() => undefined)
  }
}

async function restoreToMain() {
  if (syncedOnExit) return
  syncedOnExit = true
  const v = videoRef.value
  if (v && !v.paused) v.pause()
  persistCheckpoint(false, false)
  const detail = buildSyncDetail('restore', false)
  postDesktopPipChannel(detail)
  const ok = await restoreDesktopPipWindow(detail)
  if (!ok && typeof window !== 'undefined') {
    window.close()
  }
}

async function closePip() {
  if (syncedOnExit) return
  syncedOnExit = true
  const v = videoRef.value
  const ended = Boolean(v && v.ended)
  if (v && !v.paused) v.pause()
  persistCheckpoint(true, ended)
  const detail = buildSyncDetail('closed', ended)
  postDesktopPipChannel(detail)
  clearDesktopPipHandoff(handoff.value?.id)
  const ok = await closeDesktopPipWindow(detail)
  if (!ok && typeof window !== 'undefined') {
    window.close()
  }
}

function detachCueTrack() {
  if (trackedCueTrack) {
    trackedCueTrack.removeEventListener('cuechange', onCueChange)
    trackedCueTrack = null
  }
}

function updateCues(track: TextTrack | null) {
  if (!track || !track.activeCues) {
    activeSubtitleCues.value = []
    return
  }
  const list: string[] = []
  for (let i = 0; i < track.activeCues.length; i++) {
    const cue = track.activeCues[i] as TextTrackCue & { text?: unknown }
    if (typeof cue?.text === 'string' && cue.text.trim()) list.push(cue.text)
  }
  activeSubtitleCues.value = list
}

function onCueChange() {
  updateCues(trackedCueTrack)
}

function syncSubtitleTracks() {
  detachCueTrack()
  const video = videoRef.value
  const h = handoff.value
  if (!video || !h || !selectedSubtitle.value) {
    activeSubtitleCues.value = []
    if (video) {
      for (let i = 0; i < video.textTracks.length; i++) video.textTracks[i].mode = 'disabled'
    }
    return
  }
  const trackEls =
    typeof video.querySelectorAll === 'function' ? Array.from(video.querySelectorAll('track')) : []
  const idx = h.subtitles.findIndex((s) => s.src === selectedSubtitle.value)
  const active =
    (idx >= 0 && trackEls[idx]?.track) || (idx >= 0 ? video.textTracks[idx] : null) || null
  for (let i = 0; i < video.textTracks.length; i++) {
    video.textTracks[i].mode = active && video.textTracks[i] === active ? 'hidden' : 'disabled'
  }
  if (active) {
    trackedCueTrack = active
    active.addEventListener('cuechange', onCueChange)
    updateCues(active)
  }
}

function togglePlayPause() {
  const v = videoRef.value
  if (!v) return
  if (v.paused) {
    v.play().catch(() => {})
    showHud(tUi('ui.player_play'))
  } else {
    v.pause()
    showHud(tUi('ui.pause'))
  }
  bumpControls()
}

function seekTo(seconds: number) {
  const v = videoRef.value
  if (!v) return
  const target = clampSeekTime(seconds, 0, v.duration || duration.value)
  v.currentTime = target
  currentTime.value = target
  syncCompanionAudio(true)
  bumpControls()
}

function seekBy(delta: number) {
  const v = videoRef.value
  if (!v) return
  const target = clampSeekTime(v.currentTime || 0, delta, v.duration || duration.value)
  v.currentTime = target
  currentTime.value = target
  syncCompanionAudio(true)
  showHud(delta > 0 ? `+${delta}s` : `${delta}s`)
  bumpControls()
}

function skipActiveChapter() {
  const ch = activeSkipChapter.value
  if (!ch) return
  seekTo(ch.endSeconds)
  showHud(`${activeSkipChapterLabel.value} · ${formatPlayerTime(ch.endSeconds)}`)
}

function skipIntro() {
  if (activeSkipChapter.value) {
    skipActiveChapter()
    return
  }
  seekBy(uxPrefs.skipIntroSeconds)
}

function toggleMute() {
  const v = videoRef.value
  if (!v) return
  v.muted = !v.muted
  muted.value = v.muted
  syncCompanionAudio(false)
}

function setVolume(val: number) {
  const v = videoRef.value
  const clamped = Math.max(0, Math.min(1, val))
  volume.value = clamped
  if (v) {
    v.volume = clamped
    if (clamped > 0 && v.muted) v.muted = false
  }
  muted.value = clamped === 0
  syncCompanionAudio(false)
}

function toggleSubtitlesQuick() {
  const subs = handoff.value?.subtitles || []
  if (!subs.length) return
  if (selectedSubtitle.value) {
    lastSubtitleSrc = selectedSubtitle.value
    selectedSubtitle.value = null
  } else {
    selectedSubtitle.value =
      (lastSubtitleSrc && subs.find((s) => s.src === lastSubtitleSrc)?.src) || subs[0]?.src || null
  }
  syncSubtitleTracks()
}

function toggleAspectMode() {
  uxPrefs.aspectMode = uxPrefs.aspectMode === 'cover' ? 'contain' : 'cover'
  writePlayerUxPreferences({ ...uxPrefs })
}

function toggleRemainingTime() {
  uxPrefs.showRemainingTime = !uxPrefs.showRemainingTime
  writePlayerUxPreferences({ ...uxPrefs })
}

function onScrubState(dragging: boolean) {
  isScrubbing.value = dragging
  bumpControls()
}

function isInteractiveTarget(target: EventTarget | null): boolean {
  if (typeof Element === 'undefined' || !(target instanceof Element)) return false
  return Boolean(
    target.closest(
      '.cinema-controls, .pip-topbar, .pip-chapter-skip, button, a, input, select, [role="slider"]',
    ),
  )
}

function onStagePointerDown(e: PointerEvent) {
  if (e.button !== 0 && e.pointerType === 'mouse') return
  stagePointerActive = !isInteractiveTarget(e.target)
}

function onStagePointerUp(e: PointerEvent) {
  const active = stagePointerActive
  stagePointerActive = false
  if (!active || isInteractiveTarget(e.target)) return
  togglePlayPause()
}

function onStageDoubleClick(e: MouseEvent) {
  if (isInteractiveTarget(e.target)) return
  void restoreToMain()
}

function onPlay() {
  isPlaying.value = true
  bumpControls()
  const audio = companionAudioRef.value
  if (audio && handoff.value?.audioStreamUrl) {
    syncCompanionAudio(true)
    audio.play().catch(() => {})
  }
}

function onPause() {
  isPlaying.value = false
  controlsVisible.value = true
  if (controlsTimer) clearTimeout(controlsTimer)
  const audio = companionAudioRef.value
  if (audio && !audio.paused) audio.pause()
  persistCheckpoint(false, false)
}

function onMetadataLoaded() {
  const v = videoRef.value
  const h = handoff.value
  if (!v || !h) return
  if (Number.isFinite(v.duration) && v.duration > 0) duration.value = v.duration
  if (v.videoWidth > 0 && v.videoHeight > 0) videoAspect.value = v.videoWidth / v.videoHeight
  measureStageBox()
  if (!initialSeekDone) {
    initialSeekDone = true
    if (h.positionSeconds > 0 && (!duration.value || h.positionSeconds < duration.value - 1)) {
      v.currentTime = h.positionSeconds
      currentTime.value = h.positionSeconds
    }
    v.playbackRate = playbackRate.value
    v.volume = volume.value
    v.muted = muted.value
    if (h.paused) {
      v.pause()
    } else {
      v.play().catch(() => {})
    }
  }
  syncSubtitleTracks()
}

function onTimeUpdate() {
  const v = videoRef.value
  if (!v) return
  if (Number.isFinite(v.currentTime)) currentTime.value = v.currentTime
  if (Number.isFinite(v.duration) && v.duration > 0) duration.value = v.duration
  updateCues(trackedCueTrack)
  if (!markedWatched && duration.value > 0 && currentTime.value / duration.value >= 0.85) {
    markedWatched = true
  }
  persistCheckpoint(false, false)
}

function onProgress() {
  const v = videoRef.value
  if (!v || !v.buffered || !v.buffered.length) return
  try {
    bufferedEnd.value = v.buffered.end(v.buffered.length - 1)
  } catch {
    /* ignore */
  }
}

function onSeeking() {
  syncCompanionAudio(true)
  updateCues(trackedCueTrack)
}

function onRateChange() {
  if (videoRef.value && Number.isFinite(videoRef.value.playbackRate)) {
    playbackRate.value = videoRef.value.playbackRate
  }
  syncCompanionAudio(false)
}

function onVolumeChange() {
  if (videoRef.value) {
    volume.value = videoRef.value.volume
    muted.value = videoRef.value.muted
  }
  syncCompanionAudio(false)
}

function onEnded() {
  isPlaying.value = false
  controlsVisible.value = true
  markedWatched = true
  persistCheckpoint(true, true)
  postDesktopPipChannel(buildSyncDetail('sync', true))
}

function onKeyDown(e: KeyboardEvent) {
  if (isPlayerShortcutEditableTarget(e.target) || e.ctrlKey || e.metaKey || e.altKey) return
  const key = e.key
  const lower = key.toLowerCase()
  if (key === 'Escape') {
    e.preventDefault()
    void restoreToMain()
  } else if (key === ' ' || lower === 'k') {
    e.preventDefault()
    togglePlayPause()
  } else if (lower === 'j') {
    e.preventDefault()
    seekBy(-10)
  } else if (lower === 'l') {
    e.preventDefault()
    seekBy(10)
  } else if (key === 'ArrowLeft') {
    e.preventDefault()
    seekBy(-5)
  } else if (key === 'ArrowRight') {
    e.preventDefault()
    seekBy(5)
  } else if (lower === 'm') {
    e.preventDefault()
    toggleMute()
  } else if (lower === 'c') {
    e.preventDefault()
    toggleSubtitlesQuick()
  } else if (lower === 's') {
    e.preventDefault()
    skipIntro()
  } else if (lower === 'p') {
    e.preventDefault()
    void restoreToMain()
  } else if (key === '[' || key === ']') {
    e.preventDefault()
    const idx = PLAYBACK_SPEED_STEPS.findIndex((s) => Math.abs(s - playbackRate.value) < 0.05)
    const nextIdx = Math.max(
      0,
      Math.min(PLAYBACK_SPEED_STEPS.length - 1, (idx < 0 ? 2 : idx) + (key === ']' ? 1 : -1)),
    )
    playbackRate.value = PLAYBACK_SPEED_STEPS[nextIdx]
    if (videoRef.value) videoRef.value.playbackRate = playbackRate.value
    showHud(`${playbackRate.value}×`)
  }
}

async function attachMedia(h: DesktopPipHandoff) {
  const v = videoRef.value
  if (!v) return
  initialSeekDone = false
  if (hlsInstance) {
    hlsInstance.destroy()
    hlsInstance = null
  }
  const isHls = h.isHls || h.videoUrl.includes('.m3u8')
  if (isHls) {
    const HlsCtor = (await import('hls.js')).default
    if (HlsCtor.isSupported()) {
      hlsInstance = new HlsCtor({ enableWorker: true, lowLatencyMode: true })
      hlsInstance.loadSource(h.videoUrl)
      hlsInstance.attachMedia(v)
      hlsInstance.on(HlsCtor.Events.MANIFEST_PARSED, () => {
        if (!h.paused) v.play().catch(() => {})
        syncSubtitleTracks()
      })
      return
    }
  }
  v.src = h.videoUrl
  v.load()
  if (!h.paused) v.play().catch(() => {})
}

function handlePageHide() {
  if (syncedOnExit) return
  syncedOnExit = true
  persistCheckpoint(true, Boolean(videoRef.value?.ended))
  postDesktopPipChannel(buildSyncDetail('closed', Boolean(videoRef.value?.ended)))
}

onMounted(() => {
  const handoffId = typeof route.query.handoff === 'string' ? route.query.handoff : null
  const loaded = readDesktopPipHandoff(handoffId) || readDesktopPipHandoff()
  if (loaded) {
    handoff.value = loaded
    selectedSubtitle.value = loaded.selectedSubtitle
    selectedAudio.value = loaded.selectedAudio
    playbackRate.value = loaded.playbackRate || 1
    volume.value = Number.isFinite(loaded.volume) ? loaded.volume : 1
    muted.value = Boolean(loaded.muted)
    currentTime.value = loaded.positionSeconds || 0
    duration.value = loaded.durationSeconds || 0
    document.title = `${loaded.animeTitle} — PiP`
  }

  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('resize', measureStageBox)
  window.addEventListener('pagehide', handlePageHide)

  if (typeof ResizeObserver !== 'undefined' && stageRef.value instanceof Element) {
    stageResizeObserver = new ResizeObserver(() => measureStageBox())
    stageResizeObserver.observe(stageRef.value)
  }
  measureStageBox()
})

watch(
  [videoRef, handoff],
  ([v, h]) => {
    if (v && h) void attachMedia(h)
  },
  { flush: 'post', immediate: true },
)

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('resize', measureStageBox)
  window.removeEventListener('pagehide', handlePageHide)
  detachCueTrack()
  if (stageResizeObserver) {
    stageResizeObserver.disconnect()
    stageResizeObserver = null
  }
  if (controlsTimer) clearTimeout(controlsTimer)
  if (hudTimer) clearTimeout(hudTimer)
  if (hlsInstance) {
    hlsInstance.destroy()
    hlsInstance = null
  }
})
</script>

<style scoped>
.desktop-pip-shell {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  background: #000;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
  -webkit-user-select: none;
}

.desktop-pip-shell.controls-hidden {
  cursor: none;
}

.pip-video {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #000;
}

.pip-video.aspect-cover {
  object-fit: cover;
}

.pip-empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: rgba(255, 255, 255, 0.85);
}

.pip-topbar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 25;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px 18px;
  background: linear-gradient(180deg, rgba(6, 10, 14, 0.84) 0%, rgba(6, 10, 14, 0) 100%);
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.18s ease;
}

.pip-topbar.is-visible {
  opacity: 1;
  pointer-events: auto;
}

.pip-title-wrap {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.pip-title {
  color: #fff;
  font-size: 0.78rem;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pip-subtitle {
  color: rgba(255, 255, 255, 0.74);
  font-size: 0.68rem;
}

.pip-top-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.pip-icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background: rgba(12, 18, 24, 0.78);
  color: #fff;
  cursor: pointer;
}

.pip-icon-btn:hover {
  background: rgba(56, 189, 248, 0.28);
  border-color: rgba(56, 189, 248, 0.65);
}

.pip-hud-toast {
  position: absolute;
  top: 44px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 26;
  padding: 4px 12px;
  border-radius: 999px;
  background: rgba(8, 12, 18, 0.86);
  color: #fff;
  font-size: 0.74rem;
  font-weight: 700;
  pointer-events: none;
}

.pip-chapter-skip {
  position: absolute;
  right: 10px;
  z-index: 24;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.55);
  background: rgba(10, 18, 26, 0.86);
  color: #7dd3fc;
  font-size: 0.72rem;
  font-weight: 700;
  cursor: pointer;
}
</style>
