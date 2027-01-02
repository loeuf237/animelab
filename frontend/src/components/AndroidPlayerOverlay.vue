<template>
  <!-- Stream resolution / error / verification modal on Android (zero legacy WebView video player) -->
  <div
    v-if="showBlockingDialog"
    class="android-player-backdrop"
    role="dialog"
    aria-modal="true"
    data-testid="android-player-overlay"
    @click.self="closeOverlay"
  >
    <div class="android-player-sheet">
      <div class="android-sheet-header">
        <div class="android-sheet-titles">
          <h3 class="android-sheet-title">{{ tx(playerStore.animeTitle) }}</h3>
          <p v-if="playerStore.currentEpisode" class="android-sheet-sub">
            {{ $t('ui.episode') }} {{ tx(playerStore.currentEpisode.number) }}
            <span v-if="playerStore.currentEpisode.title">
              · {{ tx(playerStore.currentEpisode.title) }}
            </span>
          </p>
        </div>
        <button
          type="button"
          class="android-sheet-close"
          :aria-label="$t('ui.close')"
          @click="closeOverlay"
        >
          <X :size="18" aria-hidden="true" />
        </button>
      </div>

      <div v-if="playerStore.isLoading" class="android-sheet-body is-loading">
        <div class="android-spinner" aria-hidden="true"></div>
        <p>{{ $t('ui.resolving_video_stream') }}</p>
      </div>

      <div v-else-if="playerStore.error" class="android-sheet-body is-error">
        <p class="android-error-text">{{ tx(playerStore.error) }}</p>
        <div v-if="playerStore.challenges.length" class="android-sheet-verification">
          <VerificationPrompt :challenges="playerStore.challenges" />
        </div>
        <div class="android-sheet-actions">
          <button type="button" class="btn btn-primary btn-sm" @click="retryStream">
            {{ $t('ui.retry') }}
          </button>
          <button
            v-if="
              playerStore.canLaunchExternal && (playerStore.videoUrl || playerStore.isDownloaded)
            "
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="playerStore.externalLaunching"
            @click="openExternal"
          >
            <ExternalLink :size="15" aria-hidden="true" />
            {{ $t('ui.open_in_external_player_2') }}
          </button>
        </div>
      </div>
    </div>
  </div>

  <!-- Non-blocking floating return-to-video pill when native Media3 PlayerActivity is in PiP -->
  <button
    v-else-if="playerStore.nativePlayerInPip"
    type="button"
    class="android-pip-return-pill"
    data-testid="android-pip-return-pill"
    @click="returnToVideo"
  >
    <Maximize2 :size="15" aria-hidden="true" />
    <span class="android-pip-pill-text">
      {{ $t('ui.player_return_to_video') }}
      <span v-if="playerStore.animeTitle" class="android-pip-pill-meta">
        · {{ tx(playerStore.animeTitle) }}
      </span>
    </span>
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { ExternalLink, Maximize2, X } from 'lucide-vue-next'
import { usePlayerStore } from '@/stores/player'
import { tx } from '@/utils/locale'
import VerificationPrompt from '@/components/VerificationPrompt.vue'

const playerStore = usePlayerStore()

const showBlockingDialog = computed(
  () =>
    playerStore.isOpen &&
    !playerStore.nativePlayerActive &&
    (playerStore.isLoading || Boolean(playerStore.error) || playerStore.challenges.length > 0),
)

function closeOverlay() {
  playerStore.closePlayer()
}

function retryStream() {
  void playerStore.resolveStream()
}

async function openExternal() {
  try {
    await playerStore.launchCurrentInExternalPlayer()
  } catch {
    /* error surfaced via store */
  }
}

function returnToVideo() {
  playerStore.returnToNativeAndroidPlayer()
}
</script>

<style scoped>
.android-player-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: rgba(6, 11, 14, 0.72);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.android-player-sheet {
  width: min(440px, 100%);
  border-radius: 20px;
  background: var(--surface-1, #122024);
  border: 1px solid var(--line, rgba(255, 255, 255, 0.12));
  color: var(--text, #e6f1f3);
  padding: 18px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55);
}

.android-sheet-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.android-sheet-titles {
  min-width: 0;
}

.android-sheet-title {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.android-sheet-sub {
  margin: 2px 0 0;
  font-size: 0.82rem;
  color: var(--muted, #9fb4b8);
}

.android-sheet-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 999px;
  border: 1px solid var(--line, rgba(255, 255, 255, 0.12));
  background: transparent;
  color: inherit;
  cursor: pointer;
  flex-shrink: 0;
}

.android-sheet-body {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  text-align: center;
}

.android-spinner {
  width: 34px;
  height: 34px;
  border-radius: 999px;
  border: 3px solid rgba(56, 189, 248, 0.25);
  border-top-color: var(--accent, #38bdf8);
  animation: androidSpin 0.85s linear infinite;
}

.android-error-text {
  margin: 0;
  font-size: 0.9rem;
  color: #fda4af;
}

.android-sheet-verification {
  width: 100%;
}

.android-sheet-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}

.android-pip-return-pill {
  position: fixed;
  left: 50%;
  bottom: calc(var(--bottom-nav-height, 68px) + env(safe-area-inset-bottom, 0px) + 12px);
  transform: translateX(-50%);
  z-index: 1100;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: calc(100vw - 32px);
  padding: 10px 16px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.5);
  background: rgba(11, 23, 28, 0.92);
  color: #e6f6fa;
  font-size: 0.84rem;
  font-weight: 700;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
  cursor: pointer;
}

.android-pip-pill-text {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.android-pip-pill-meta {
  font-weight: 500;
  color: #9dd8ef;
}

@keyframes androidSpin {
  to {
    transform: rotate(360deg);
  }
}
</style>
