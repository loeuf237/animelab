<template>
  <div
    v-if="open"
    class="shortcuts-backdrop"
    data-testid="player-shortcuts-modal"
    @pointerdown.stop
    @pointermove.stop
    @pointerup.stop
    @dblclick.stop
    @click.self="$emit('close')"
  >
    <div
      class="shortcuts-card"
      role="dialog"
      aria-modal="true"
      :aria-label="$t('ui.player_shortcuts_title')"
      @click.stop
    >
      <header class="shortcuts-head">
        <h3>{{ $t('ui.player_shortcuts_title') }}</h3>
        <button
          type="button"
          class="shortcuts-close"
          :aria-label="$t('ui.close')"
          @click="$emit('close')"
        >
          <X :size="16" aria-hidden="true" />
        </button>
      </header>
      <div class="shortcuts-grid">
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>Space</kbd> / <kbd>K</kbd></span>
          <span>{{ $t('ui.player_play') }} / {{ $t('ui.pause') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>←</kbd> / <kbd>→</kbd></span>
          <span>-5s / +5s</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>J</kbd> / <kbd>L</kbd></span>
          <span>-10s / +10s</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>S</kbd></span>
          <span>{{ $t('ui.player_skip_intro') }} (+{{ skipIntroSeconds }}s)</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>↑</kbd> / <kbd>↓</kbd> / <kbd>M</kbd></span>
          <span>{{ $t('ui.player_volume') }} / {{ $t('ui.player_mute') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>F</kbd></span>
          <span>{{ $t('ui.player_fullscreen') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>P</kbd></span>
          <span>{{ $t('ui.player_pip') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>C</kbd></span>
          <span>{{ $t('ui.subtitles').replace(/\s*:\s*$/, '') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>−</kbd> / <kbd>+</kbd></span>
          <span>{{ $t('ui.player_subtitle_size') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>[</kbd> / <kbd>]</kbd></span>
          <span>{{ $t('ui.playback_speed') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>Shift+N</kbd> / <kbd>Shift+P</kbd></span>
          <span>{{ $t('ui.next_episode') }} / {{ $t('ui.previous_episode') }}</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>0</kbd>–<kbd>9</kbd></span>
          <span>0% – 90%</span>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-keys"><kbd>?</kbd></span>
          <span>{{ $t('ui.player_shortcuts_title') }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { X } from 'lucide-vue-next'

defineProps<{
  open: boolean
  skipIntroSeconds: number
}>()

defineEmits<{
  (e: 'close'): void
}>()
</script>

<style scoped>
.shortcuts-backdrop {
  position: absolute;
  inset: 0;
  z-index: 50;
  background: rgba(5, 8, 16, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.shortcuts-card {
  width: min(440px, 100%);
  max-height: 80dvh;
  overflow-y: auto;
  border-radius: 16px;
  background: rgba(18, 22, 36, 0.98);
  border: 1px solid rgba(255, 255, 255, 0.16);
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.75);
  color: #f8fafc;
}

.shortcuts-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.shortcuts-head h3 {
  margin: 0;
  font-size: 0.94rem;
  font-weight: 700;
}

.shortcuts-close {
  border: none;
  background: rgba(255, 255, 255, 0.08);
  color: #e2e8f0;
  width: 28px;
  height: 28px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.shortcuts-grid {
  padding: 12px 16px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.shortcut-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 0.82rem;
  color: #cbd5e1;
}

.shortcut-keys {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.shortcut-keys kbd {
  padding: 2px 7px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #ffffff;
  font-family: inherit;
  font-size: 0.76rem;
  font-weight: 700;
}
</style>
