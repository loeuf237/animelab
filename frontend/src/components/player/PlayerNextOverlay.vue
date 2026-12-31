<template>
  <div
    v-if="visible"
    class="next-episode-card"
    role="region"
    :aria-label="$t('ui.player_up_next')"
    data-testid="player-next-overlay"
    @pointerdown.stop
    @pointermove.stop
    @pointerup.stop
    @click.stop
    @dblclick.stop
  >
    <div class="next-ring-wrap" aria-hidden="true">
      <svg viewBox="0 0 36 36" class="next-ring-svg">
        <circle cx="18" cy="18" r="15.5" class="next-ring-track" />
        <circle
          cx="18"
          cy="18"
          r="15.5"
          class="next-ring-progress"
          :stroke-dasharray="CIRCUMFERENCE"
          :stroke-dashoffset="dashOffset"
        />
      </svg>
      <span class="next-countdown-num">{{ secondsLeft }}</span>
    </div>

    <div class="next-meta">
      <span class="next-eyebrow">{{ $t('ui.player_up_next') }}</span>
      <strong class="next-title">
        {{ $t('ui.episode') }} {{ nextEpisodeNumber }}
        <span v-if="nextEpisodeTitle"> — {{ nextEpisodeTitle }}</span>
      </strong>
      <div class="next-actions">
        <button
          type="button"
          class="btn btn-primary btn-sm"
          data-testid="player-next-now-btn"
          @click="$emit('play-now')"
        >
          <Play :size="14" aria-hidden="true" />
          {{ $t('ui.player_play_now') }}
        </button>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          data-testid="player-next-cancel-btn"
          @click="$emit('cancel')"
        >
          {{ $t('ui.cancel') }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Play } from 'lucide-vue-next'

const CIRCUMFERENCE = 2 * Math.PI * 15.5

const props = defineProps<{
  visible: boolean
  secondsLeft: number
  totalSeconds: number
  nextEpisodeNumber: string | number
  nextEpisodeTitle?: string
}>()

defineEmits<{
  (e: 'play-now'): void
  (e: 'cancel'): void
}>()

const dashOffset = computed(() => {
  const total = Math.max(1, props.totalSeconds)
  const ratio = Math.max(0, Math.min(1, props.secondsLeft / total))
  return CIRCUMFERENCE * (1 - ratio)
})
</script>

<style scoped>
.next-episode-card {
  position: absolute;
  right: 18px;
  bottom: 84px;
  z-index: 30;
  width: min(340px, calc(100% - 28px));
  padding: 14px;
  border-radius: 14px;
  background: rgba(14, 18, 30, 0.96);
  border: 1px solid rgba(var(--accent-rgb, 56, 189, 248), 0.45);
  box-shadow: 0 14px 36px rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  gap: 14px;
  color: #f8fafc;
}

.next-ring-wrap {
  position: relative;
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
}

.next-ring-svg {
  width: 44px;
  height: 44px;
  transform: rotate(-90deg);
}

.next-ring-track {
  fill: none;
  stroke: rgba(255, 255, 255, 0.16);
  stroke-width: 3;
}

.next-ring-progress {
  fill: none;
  stroke: var(--accent, #38bdf8);
  stroke-width: 3;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.9s linear;
}

.next-countdown-num {
  position: absolute;
  font-size: 0.95rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.next-meta {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  flex: 1;
}

.next-eyebrow {
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--accent, #38bdf8);
}

.next-title {
  font-size: 0.88rem;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.next-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
