<template>
  <div
    v-if="isAndroid && (pullDistance > 4 || refreshing)"
    class="ptr-indicator-wrap"
    :style="{
      transform: `translate(-50%, ${indicatorY}px)`,
      opacity: refreshing ? 1 : Math.min(1, pullDistance / THRESHOLD),
    }"
    role="status"
    aria-live="polite"
    data-testid="android-pull-to-refresh-indicator"
  >
    <div class="ptr-indicator-circle" :class="{ 'is-ready': ready || refreshing }">
      <RefreshCw
        :size="18"
        :class="{ 'ptr-spin': refreshing }"
        :style="refreshing ? undefined : { transform: `rotate(${pullRatio * 270}deg)` }"
        aria-hidden="true"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { platformRuntime, triggerHaptic } from '@/utils/platform'
import { triggerActivePullRefresh } from '@/utils/pullRefresh'
import { useDownloadStore } from '@/stores/downloads'
import { useLibraryStore } from '@/stores/library'

const THRESHOLD = 68
const MAX_PULL = 112

const isAndroid = computed(() => platformRuntime.value === 'android')
const pullDistance = ref(0)
const refreshing = ref(false)
const ready = computed(() => pullDistance.value >= THRESHOLD)
const pullRatio = computed(() => Math.min(1, pullDistance.value / THRESHOLD))
const indicatorY = computed(() => (refreshing.value ? 18 : Math.max(-44, pullDistance.value - 42)))

const libraryStore = useLibraryStore()
const downloadStore = useDownloadStore()

let startY: number | null = null
let startX: number | null = null
let hapticFired = false

function isAtTop(): boolean {
  if (document.querySelector('.dialog-overlay')) return false
  const main = document.getElementById('main-content')
  const mainTop = main ? main.scrollTop : 0
  const docTop = window.scrollY || document.documentElement.scrollTop || 0
  return mainTop <= 1 && docTop <= 1
}

function onTouchStart(e: TouchEvent) {
  if (!isAndroid.value || refreshing.value || e.touches.length !== 1) return
  if (!isAtTop()) {
    startY = null
    return
  }
  const t = e.touches[0]!
  startY = t.clientY
  startX = t.clientX
  hapticFired = false
}

function onTouchMove(e: TouchEvent) {
  if (!isAndroid.value || refreshing.value || startY === null || e.touches.length !== 1) return
  const t = e.touches[0]!
  const dy = t.clientY - startY
  const dx = Math.abs(t.clientX - (startX ?? t.clientX))

  if (dy <= 0 || dx > dy) {
    if (pullDistance.value > 0) pullDistance.value = 0
    if (dy < -8) startY = null
    return
  }

  if (!isAtTop()) {
    startY = null
    pullDistance.value = 0
    return
  }

  const damped = Math.min(MAX_PULL, dy * 0.55)
  if (damped > 8) {
    pullDistance.value = damped
    if (damped >= THRESHOLD && !hapticFired) {
      hapticFired = true
      triggerHaptic('selection')
    }
  }
}

async function onTouchEnd() {
  if (startY === null) return
  startY = null
  startX = null
  if (pullDistance.value >= THRESHOLD && !refreshing.value) {
    pullDistance.value = 0
    refreshing.value = true
    try {
      await Promise.race([
        triggerActivePullRefresh().catch(() => undefined),
        new Promise((resolve) => setTimeout(resolve, 10_000)),
      ])
      void libraryStore.fetchFavorites()
      void downloadStore.fetchTasks()
    } finally {
      setTimeout(() => {
        refreshing.value = false
      }, 220)
    }
  } else {
    pullDistance.value = 0
  }
}

onMounted(() => {
  window.addEventListener('touchstart', onTouchStart, { passive: true })
  window.addEventListener('touchmove', onTouchMove, { passive: true })
  window.addEventListener('touchend', onTouchEnd, { passive: true })
  window.addEventListener('touchcancel', onTouchEnd, { passive: true })
})

onUnmounted(() => {
  window.removeEventListener('touchstart', onTouchStart)
  window.removeEventListener('touchmove', onTouchMove)
  window.removeEventListener('touchend', onTouchEnd)
  window.removeEventListener('touchcancel', onTouchEnd)
})
</script>

<style scoped>
.ptr-indicator-wrap {
  position: fixed;
  top: calc(env(safe-area-inset-top, 0px) + 56px);
  left: 50%;
  z-index: 1100;
  pointer-events: none;
  transition:
    transform 0.16s ease,
    opacity 0.16s ease;
}
.ptr-indicator-circle {
  width: 40px;
  height: 40px;
  border-radius: 9999px;
  background: var(--panel-strong);
  border: 1px solid var(--line-strong);
  color: var(--muted);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.35);
}
.ptr-indicator-circle.is-ready {
  color: var(--accent);
  border-color: var(--accent);
}
.ptr-spin {
  animation: ptrSpin 0.8s linear infinite;
}
@keyframes ptrSpin {
  to {
    transform: rotate(360deg);
  }
}
</style>
