<template>
  <div
    ref="barRef"
    class="cinema-controls"
    :class="{ 'is-visible': visible, 'is-compact-pip': compactPip }"
    @pointerdown.stop
    @pointermove.stop
    @pointerup.stop
    @click.stop
    @dblclick.stop
  >
    <!-- Interactive Scrub Timeline -->
    <div
      ref="trackRef"
      class="timeline-wrap"
      role="slider"
      tabindex="0"
      :aria-label="$t('ui.player_timeline')"
      :aria-valuemin="0"
      :aria-valuemax="Math.round(duration || 0)"
      :aria-valuenow="Math.round(currentTime || 0)"
      :aria-valuetext="`${formattedCurrent} / ${formattedDuration}`"
      data-testid="player-timeline"
      @pointerdown="onTrackPointerDown"
      @pointermove="onTrackPointerMove"
      @pointerup="onTrackPointerUp"
      @pointercancel="onTrackPointerUp"
      @pointerleave="hoverRatio = null"
      @keydown.left.prevent="$emit('seek-delta', -5)"
      @keydown.right.prevent="$emit('seek-delta', 5)"
    >
      <div
        v-if="hoverRatio !== null && duration > 0"
        class="timeline-tooltip"
        :style="{ left: `${Math.min(96, Math.max(4, hoverRatio * 100))}%` }"
      >
        <span>{{ formatPlayerTime(hoverRatio * duration) }}</span>
        <span v-if="hoverChapterTitle" class="timeline-tooltip-chapter">
          · {{ hoverChapterTitle }}
        </span>
      </div>
      <div class="timeline-rail">
        <div
          v-for="(band, idx) in chapterBands"
          :key="`band-${idx}`"
          class="timeline-chapter-band"
          :class="`kind-${band.kind}`"
          :style="{ left: `${band.left}%`, width: `${band.width}%` }"
          data-testid="player-chapter-band"
        ></div>
        <div
          v-for="(tick, idx) in chapterTicks"
          :key="`tick-${idx}`"
          class="timeline-chapter-tick"
          :style="{ left: `${tick}%` }"
        ></div>
        <div class="timeline-buffered" :style="{ width: `${bufferedPercent}%` }"></div>
        <div class="timeline-played" :style="{ width: `${playedPercent}%` }"></div>
        <div class="timeline-thumb" :style="{ left: `${playedPercent}%` }"></div>
      </div>
    </div>

    <!-- Transport & Actions Row -->
    <div class="controls-row">
      <div class="controls-left">
        <button
          type="button"
          class="ctrl-btn ctrl-play-btn"
          data-testid="player-play-toggle"
          :title="isPlaying ? $t('ui.pause') : $t('ui.player_play')"
          :aria-label="isPlaying ? $t('ui.pause') : $t('ui.player_play')"
          @click="$emit('toggle-play')"
        >
          <Pause v-if="isPlaying" :size="20" aria-hidden="true" />
          <Play v-else :size="20" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="ctrl-btn ctrl-seek-step"
          data-testid="player-seek-back"
          :title="`-10s (J)`"
          :aria-label="`-10s`"
          @click="$emit('seek-delta', -10)"
        >
          <RotateCcw :size="17" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="ctrl-btn ctrl-seek-step"
          data-testid="player-seek-forward"
          :title="`+10s (L)`"
          :aria-label="`+10s`"
          @click="$emit('seek-delta', 10)"
        >
          <RotateCw :size="17" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="ctrl-pill skip-intro-pill"
          data-testid="player-skip-intro-btn"
          :title="`${$t('ui.player_skip_intro')} (+${skipIntroSeconds}s · S)`"
          @click="$emit('skip-intro')"
        >
          <FastForward :size="14" aria-hidden="true" />
          <span>+{{ skipIntroSeconds }}s</span>
        </button>

        <div class="volume-group">
          <button
            type="button"
            class="ctrl-btn"
            data-testid="player-mute-btn"
            :title="muted || volume === 0 ? $t('ui.player_unmute') : $t('ui.player_mute')"
            :aria-label="muted || volume === 0 ? $t('ui.player_unmute') : $t('ui.player_mute')"
            @click="$emit('toggle-mute')"
          >
            <VolumeX v-if="muted || volume === 0" :size="18" aria-hidden="true" />
            <Volume1 v-else-if="volume < 0.5" :size="18" aria-hidden="true" />
            <Volume2 v-else :size="18" aria-hidden="true" />
          </button>
          <input
            type="range"
            class="volume-slider"
            min="0"
            max="1"
            step="0.05"
            :value="muted ? 0 : volume"
            :aria-label="$t('ui.player_volume')"
            @input="onVolumeInput"
          />
        </div>

        <button
          type="button"
          class="time-readout"
          data-testid="player-time-readout"
          :title="$t('ui.player_toggle_remaining')"
          @click="$emit('toggle-remaining')"
        >
          <span>{{ timePrimary }}</span>
          <span class="time-sep">/</span>
          <span class="time-total">{{ formattedDuration }}</span>
        </button>
      </div>

      <div class="controls-right">
        <button
          v-if="hasSubtitles"
          type="button"
          class="ctrl-btn"
          :class="{ 'is-active': subtitlesActive }"
          data-testid="player-cc-quick-btn"
          :title="`${$t('ui.subtitles')} (C)`"
          :aria-label="$t('ui.subtitles')"
          :aria-pressed="subtitlesActive"
          @click="$emit('toggle-subtitles')"
        >
          <Subtitles :size="18" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="ctrl-btn"
          :class="{ 'is-active': aspectMode === 'cover' }"
          data-testid="player-aspect-btn"
          :title="aspectMode === 'cover' ? $t('ui.player_aspect_fit') : $t('ui.player_aspect_fill')"
          :aria-label="
            aspectMode === 'cover' ? $t('ui.player_aspect_fit') : $t('ui.player_aspect_fill')
          "
          @click="$emit('toggle-aspect')"
        >
          <Expand :size="17" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="ctrl-btn hide-on-touch-compact"
          data-testid="player-shortcuts-btn"
          :title="`${$t('ui.player_shortcuts_title')} (?)`"
          :aria-label="$t('ui.player_shortcuts_title')"
          @click="$emit('toggle-shortcuts')"
        >
          <Keyboard :size="17" aria-hidden="true" />
        </button>

        <button
          v-if="pipSupported"
          type="button"
          class="ctrl-btn"
          :class="{ 'is-active': isPip }"
          data-testid="player-pip-btn"
          :title="`${$t('ui.player_pip')} (P)`"
          :aria-label="$t('ui.player_pip')"
          :aria-pressed="isPip"
          @click="$emit('toggle-pip')"
        >
          <PictureInPicture2 :size="18" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="ctrl-btn"
          data-testid="player-fullscreen-btn"
          :title="`${isFullscreen ? $t('ui.player_exit_fullscreen') : $t('ui.player_fullscreen')} (F)`"
          :aria-label="isFullscreen ? $t('ui.player_exit_fullscreen') : $t('ui.player_fullscreen')"
          @click="$emit('toggle-fullscreen')"
        >
          <Minimize v-if="isFullscreen" :size="18" aria-hidden="true" />
          <Maximize v-else :size="18" aria-hidden="true" />
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Expand,
  FastForward,
  Keyboard,
  Maximize,
  Minimize,
  Pause,
  PictureInPicture2,
  Play,
  RotateCcw,
  RotateCw,
  Subtitles,
  Volume1,
  Volume2,
  VolumeX,
} from 'lucide-vue-next'
import {
  findChapterAtTime,
  formatPlayerTime,
  type AspectMode,
  type MediaChapter,
} from '@/utils/playerPreferences'

const props = defineProps<{
  visible: boolean
  isPlaying: boolean
  currentTime: number
  duration: number
  bufferedEnd: number
  volume: number
  muted: boolean
  skipIntroSeconds: number
  hasSubtitles: boolean
  subtitlesActive: boolean
  pipSupported: boolean
  isPip: boolean
  isFullscreen: boolean
  aspectMode: AspectMode
  showRemainingTime: boolean
  chapters?: MediaChapter[]
  compactPip?: boolean
}>()

const emit = defineEmits<{
  (e: 'toggle-play'): void
  (e: 'seek-to', seconds: number): void
  (e: 'seek-delta', delta: number): void
  (e: 'skip-intro'): void
  (e: 'toggle-mute'): void
  (e: 'set-volume', volume: number): void
  (e: 'toggle-subtitles'): void
  (e: 'toggle-aspect'): void
  (e: 'toggle-shortcuts'): void
  (e: 'toggle-pip'): void
  (e: 'toggle-fullscreen'): void
  (e: 'toggle-remaining'): void
  (e: 'scrub-state', dragging: boolean): void
}>()

const barRef = ref<HTMLElement | null>(null)
const trackRef = ref<HTMLElement | null>(null)
const hoverRatio = ref<number | null>(null)
let isScrubbing = false

defineExpose({
  barRef,
  trackRef,
})

const playedPercent = computed(() => {
  if (!props.duration || props.duration <= 0) return 0
  return Math.max(0, Math.min(100, (props.currentTime / props.duration) * 100))
})

const bufferedPercent = computed(() => {
  if (!props.duration || props.duration <= 0) return 0
  return Math.max(0, Math.min(100, (props.bufferedEnd / props.duration) * 100))
})

const chapterBands = computed(() => {
  const dur = props.duration
  const list = props.chapters
  if (!dur || dur <= 0 || !Array.isArray(list) || !list.length) return []
  return list
    .filter((ch) => ch.kind === 'intro' || ch.kind === 'outro' || ch.kind === 'recap')
    .map((ch) => {
      const start = Math.max(0, Math.min(dur, ch.startSeconds))
      const end = Math.max(start, Math.min(dur, ch.endSeconds))
      return {
        left: (start / dur) * 100,
        width: ((end - start) / dur) * 100,
        kind: ch.kind || 'intro',
      }
    })
    .filter((b) => b.width > 0.2)
})

const chapterTicks = computed(() => {
  const dur = props.duration
  const list = props.chapters
  if (!dur || dur <= 0 || !Array.isArray(list) || list.length < 2) return []
  return list.map((ch) => (ch.startSeconds / dur) * 100).filter((pct) => pct > 0.5 && pct < 99.5)
})

const hoverChapterTitle = computed(() => {
  if (hoverRatio.value === null || !props.duration || props.duration <= 0) return ''
  const ch = findChapterAtTime(props.chapters, hoverRatio.value * props.duration)
  return ch?.title?.trim() || ''
})

const formattedCurrent = computed(() => formatPlayerTime(props.currentTime))
const formattedDuration = computed(() => formatPlayerTime(props.duration))
const timePrimary = computed(() => {
  if (props.showRemainingTime && props.duration > 0) {
    return `-${formatPlayerTime(Math.max(0, props.duration - props.currentTime))}`
  }
  return formattedCurrent.value
})

function ratioFromPointer(e: PointerEvent): number {
  const rect = trackRef.value?.getBoundingClientRect()
  if (!rect || rect.width <= 0) return 0
  return Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
}

function onTrackPointerDown(e: PointerEvent) {
  if (e.button !== 0 && e.pointerType === 'mouse') return
  isScrubbing = true
  emit('scrub-state', true)
  try {
    trackRef.value?.setPointerCapture(e.pointerId)
  } catch {
    /* ignore synthetic test pointers */
  }
  const ratio = ratioFromPointer(e)
  hoverRatio.value = ratio
  if (props.duration > 0) emit('seek-to', ratio * props.duration)
}

function onTrackPointerMove(e: PointerEvent) {
  const ratio = ratioFromPointer(e)
  hoverRatio.value = ratio
  if (isScrubbing && props.duration > 0) {
    emit('seek-to', ratio * props.duration)
  }
}

function onTrackPointerUp(e: PointerEvent) {
  if (e.pointerType !== 'mouse') {
    hoverRatio.value = null
  }
  if (!isScrubbing) return
  isScrubbing = false
  emit('scrub-state', false)
  try {
    trackRef.value?.releasePointerCapture(e.pointerId)
  } catch {
    /* ignore */
  }
}

function onVolumeInput(e: Event) {
  const value = Number((e.target as HTMLInputElement).value)
  if (Number.isFinite(value)) emit('set-volume', Math.max(0, Math.min(1, value)))
}
</script>

<style scoped>
.cinema-controls {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 20;
  padding: 28px 16px 12px;
  background: linear-gradient(
    to top,
    rgba(6, 9, 16, 0.94) 0%,
    rgba(6, 9, 16, 0.65) 55%,
    rgba(6, 9, 16, 0) 100%
  );
  display: flex;
  flex-direction: column;
  gap: 8px;
  opacity: 0;
  transform: translateY(6px);
  pointer-events: none;
  transition:
    opacity 0.2s ease,
    transform 0.2s ease;
}

.cinema-controls.is-visible {
  opacity: 1;
  transform: translateY(0);
  pointer-events: auto;
}

.cinema-controls.is-compact-pip {
  padding: 18px 10px 8px;
  gap: 4px;
}

.cinema-controls.is-compact-pip .ctrl-seek-step,
.cinema-controls.is-compact-pip .volume-slider,
.cinema-controls.is-compact-pip .hide-on-touch-compact,
.cinema-controls.is-compact-pip [data-testid='player-aspect-btn'],
.cinema-controls.is-compact-pip [data-testid='player-fullscreen-btn'] {
  display: none;
}

.cinema-controls.is-compact-pip .ctrl-btn {
  width: 32px;
  height: 32px;
}

.cinema-controls.is-compact-pip .ctrl-pill {
  height: 28px;
  padding: 0 8px;
  font-size: 0.72rem;
}

.timeline-wrap {
  position: relative;
  padding: 8px 0;
  cursor: pointer;
  touch-action: none;
  outline: none;
}

.timeline-rail {
  position: relative;
  height: 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.22);
  transition: height 0.14s ease;
}

.timeline-wrap:hover .timeline-rail,
.timeline-wrap:focus-visible .timeline-rail {
  height: 7px;
}

.timeline-buffered {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.34);
}

.timeline-chapter-band {
  position: absolute;
  top: -1px;
  bottom: -1px;
  z-index: 2;
  border-radius: 999px;
  background: rgba(128, 211, 220, 0.55);
  pointer-events: none;
}

.timeline-chapter-band.kind-outro {
  background: rgba(167, 139, 250, 0.55);
}

.timeline-chapter-tick {
  position: absolute;
  top: -1px;
  bottom: -1px;
  width: 2px;
  z-index: 3;
  background: rgba(6, 9, 16, 0.85);
  pointer-events: none;
}

.timeline-tooltip-chapter {
  color: rgba(226, 232, 240, 0.85);
  font-weight: 500;
  margin-left: 4px;
}

.timeline-played {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: 999px;
  background: var(--accent, #38bdf8);
}

.timeline-thumb {
  position: absolute;
  top: 50%;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #ffffff;
  border: 2px solid var(--accent, #38bdf8);
  transform: translate(-50%, -50%) scale(0.85);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.55);
  transition: transform 0.14s ease;
}

.timeline-wrap:hover .timeline-thumb,
.timeline-wrap:focus-visible .timeline-thumb {
  transform: translate(-50%, -50%) scale(1.1);
}

.timeline-tooltip {
  position: absolute;
  bottom: 22px;
  transform: translateX(-50%);
  padding: 3px 7px;
  border-radius: 6px;
  background: rgba(12, 16, 28, 0.94);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #f8fafc;
  font-size: 0.75rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  pointer-events: none;
  white-space: nowrap;
}

.controls-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.controls-left,
.controls-right {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.ctrl-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: transparent;
  color: #f1f5f9;
  cursor: pointer;
  touch-action: manipulation;
  transition:
    background 0.14s ease,
    color 0.14s ease,
    border-color 0.14s ease;
}

.ctrl-btn:hover {
  background: rgba(255, 255, 255, 0.14);
}

.ctrl-btn.is-active {
  background: rgba(var(--accent-rgb, 56, 189, 248), 0.22);
  border-color: rgba(var(--accent-rgb, 56, 189, 248), 0.45);
  color: #ffffff;
}

.ctrl-play-btn {
  background: rgba(255, 255, 255, 0.12);
}

.ctrl-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 32px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid rgba(var(--accent-rgb, 56, 189, 248), 0.45);
  background: rgba(var(--accent-rgb, 56, 189, 248), 0.18);
  color: #f8fafc;
  font-size: 0.78rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
  white-space: nowrap;
  touch-action: manipulation;
}

.ctrl-pill:hover {
  background: rgba(var(--accent-rgb, 56, 189, 248), 0.32);
}

.volume-group {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.volume-slider {
  width: 72px;
  height: 4px;
  accent-color: var(--accent, #38bdf8);
  cursor: pointer;
}

.time-readout {
  border: none;
  background: transparent;
  color: #e2e8f0;
  font-size: 0.8rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  padding: 4px 8px;
  border-radius: 8px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.time-readout:hover {
  background: rgba(255, 255, 255, 0.1);
}

.time-sep,
.time-total {
  color: #94a3b8;
}

@media (max-width: 768px) {
  .cinema-controls {
    padding: 18px 8px 8px;
    gap: 6px;
  }

  .controls-row {
    gap: 4px;
  }

  .controls-left,
  .controls-right {
    gap: 2px;
  }

  .ctrl-btn {
    width: 34px;
    height: 34px;
    flex-shrink: 0;
  }

  .ctrl-pill {
    height: 30px;
    padding: 0 8px;
    font-size: 0.72rem;
    gap: 4px;
    flex-shrink: 0;
  }

  .ctrl-seek-step,
  .volume-slider,
  .hide-on-touch-compact {
    display: none;
  }

  .time-readout {
    font-size: 0.72rem;
    padding: 4px 4px;
    flex-shrink: 0;
    touch-action: manipulation;
  }
}

@media (max-width: 430px) {
  .ctrl-btn {
    width: 32px;
    height: 32px;
  }

  .ctrl-pill {
    padding: 0 7px;
    font-size: 0.7rem;
  }

  .time-sep,
  .time-total {
    display: none;
  }
}
</style>
