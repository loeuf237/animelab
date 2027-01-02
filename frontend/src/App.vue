<template>
  <router-view v-if="isStandalonePipRoute" />
  <template v-else>
    <StartupFlow />
    <div
      v-if="startup.screen === 'app'"
      class="app-shell"
      :class="{ 'android-no-topbar': hideTopbarOnAndroid }"
    >
      <!-- Left Navigation Sidebar -->
      <a class="skip-link" href="#main-content">{{ $t('ui.skip_to_content') }}</a>
      <AppSidebar :inert="isPaletteOpen" />

      <!-- Top Action Bar (hidden on Android top-level views; search lives in Sources) -->
      <AppTopbar v-if="!hideTopbarOnAndroid" :inert="isPaletteOpen" @open-palette="openPalette" />

      <!-- Main Content Area -->
      <main :inert="isPaletteOpen" id="main-content" class="main-content" tabindex="-1">
        <div
          v-if="startup.engineStarting"
          class="engine-boot-banner"
          role="status"
          data-testid="engine-boot-banner"
        >
          <span class="engine-boot-dot" aria-hidden="true"></span>
          <div class="engine-boot-copy">
            <strong>{{ $t('ui.starting_the_engine') }}</strong>
            <span>{{ $t('ui.the_local_engine_is_starting_in_the_background') }}</span>
          </div>
        </div>
        <div
          v-else-if="startup.error && !startup.snapshot"
          class="engine-boot-banner engine-boot-error"
          role="alert"
          data-testid="engine-boot-error"
        >
          <div class="engine-boot-copy">
            <strong>{{ startup.error }}</strong>
          </div>
          <button type="button" class="btn btn-primary btn-sm" @click="startup.initialize()">
            {{ $t('ui.retry') }}
          </button>
        </div>
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <KeepAlive include="HomeView,SourcesView,LibraryView,DownloadsView" :max="4">
              <component :is="Component" @open-palette="openPalette" />
            </KeepAlive>
          </transition>
        </router-view>
      </main>

      <!-- Mobile Bottom Navigation -->
      <AppBottomNav :inert="isPaletteOpen" />

      <!-- Universal Command Palette Modal (Ctrl + K) -->
      <CommandPaletteModal
        v-if="hasOpenedPalette"
        :is-open="isPaletteOpen"
        :initial-query="paletteQuery"
        :initial-source="paletteSource"
        @close="isPaletteOpen = false"
      />

      <!-- Global Video Streaming Modal (Desktop & Web only; Android uses native Media3 PlayerActivity exclusively) -->
      <PullToRefreshHost />
      <LongPressRemoveDialog v-if="longPressStore.pendingRemove" />
      <VideoPlayerModal v-if="playerStore.isOpen && !isAndroidNativeApp" />
      <AndroidPlayerOverlay
        v-if="isAndroidNativeApp && (playerStore.isOpen || playerStore.nativePlayerInPip)"
      />
      <ExternalWatchPrompt v-if="playerStore.pendingExternalWatch && !playerStore.isOpen" />
      <AppNotifications />
    </div>
  </template>
</template>

<script setup lang="ts">
import { tx } from '@/utils/locale'
import { hasNativeAndroidPlayer, syncNativeTitle, platformRuntime } from '@/utils/platform'
import { DESKTOP_PIP_CHANNEL_NAME, type DesktopPipSyncDetail } from '@/utils/desktopPip'
import { computed, defineAsyncComponent, ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useSearchContext } from '@/stores/searchContext'
import AppNotifications from '@/components/AppNotifications.vue'
import AppSidebar from '@/components/AppSidebar.vue'
import AppTopbar from '@/components/AppTopbar.vue'
import AppBottomNav from '@/components/AppBottomNav.vue'
import PullToRefreshHost from '@/components/PullToRefreshHost.vue'
import { useAnimeStore } from '@/stores/anime'
import { useDownloadStore } from '@/stores/downloads'
import { useI18nStore } from '@/stores/i18n'
import { useLongPressLibraryStore } from '@/stores/longPressLibrary'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore, type NativePlaybackSyncDetail } from '@/stores/player'
import { useVerificationStore } from '@/stores/verification'
import { useRoute, useRouter } from 'vue-router'
import { preloadHomeView } from '@/router'
import StartupFlow from '@/components/StartupFlow.vue'
import { useStartupStore } from '@/stores/startup'

const CommandPaletteModal = defineAsyncComponent(
  () => import('@/components/CommandPaletteModal.vue'),
)
const LongPressRemoveDialog = defineAsyncComponent(
  () => import('@/components/LongPressRemoveDialog.vue'),
)
const VideoPlayerModal = defineAsyncComponent(() => import('@/components/VideoPlayerModal.vue'))
const AndroidPlayerOverlay = defineAsyncComponent(
  () => import('@/components/AndroidPlayerOverlay.vue'),
)
const ExternalWatchPrompt = defineAsyncComponent(
  () => import('@/components/ExternalWatchPrompt.vue'),
)

const startup = useStartupStore()
const animeStore = useAnimeStore()
const longPressStore = useLongPressLibraryStore()

const searchContext = useSearchContext()
const route = useRoute()
const router = useRouter()
const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()

const isStandalonePipRoute = computed(() => Boolean(route.meta?.isStandalonePip))
const isAndroidNativeApp = computed(() => hasNativeAndroidPlayer())

function onNativePlaybackSync(event: Event) {
  const detail = (event as CustomEvent<NativePlaybackSyncDetail>)?.detail
  if (!detail || typeof detail !== 'object') return
  if (detail.watched && detail.animeUrl && detail.episodeNumber != null) {
    void libraryStore.markWatched(
      detail.animeUrl,
      detail.episodeNumber,
      true,
      detail.version || '',
      playerStore.animeTitle || '',
    )
  }
  playerStore.handleNativePlaybackSync(detail)
}

function applyDesktopPipSync(detail: DesktopPipSyncDetail | null | undefined) {
  if (!detail || typeof detail !== 'object') return
  if (detail.watched && detail.animeUrl && detail.episodeNumber != null) {
    void libraryStore.markWatched(
      detail.animeUrl,
      detail.episodeNumber,
      true,
      detail.version || '',
      detail.animeTitle || playerStore.animeTitle || '',
    )
  }
  playerStore.handleDesktopPipSync(detail)
}

function onDesktopPipSyncEvent(event: Event) {
  applyDesktopPipSync((event as CustomEvent<DesktopPipSyncDetail>)?.detail)
}

let desktopPipChannel: BroadcastChannel | null = null
const hideTopbarOnAndroid = computed(
  () =>
    platformRuntime.value === 'android' &&
    !(route.path === '/settings' && Boolean(route.query?.tab)),
)
watch(
  () => searchContext.restoreSequence,
  async () => {
    await nextTick()
    openPalette()
  },
)
const downloadStore = useDownloadStore()
let bookmarkPending = true
let cancelSecondaryBoot: (() => void) | null = null
let cancelHomePrefetch: (() => void) | null = null

function scheduleIdle(fn: () => void, fallbackMs: number): () => void {
  if (typeof window !== 'undefined' && typeof window.requestIdleCallback === 'function') {
    const id = window.requestIdleCallback(fn, { timeout: fallbackMs })
    return () => window.cancelIdleCallback(id)
  }
  const id = setTimeout(fn, fallbackMs)
  return () => clearTimeout(id)
}

function clearScheduledStartupWork() {
  cancelSecondaryBoot?.()
  cancelSecondaryBoot = null
  cancelHomePrefetch?.()
  cancelHomePrefetch = null
}

watch(
  [
    () => startup.screen,
    () => startup.engineStarting,
    () => Boolean(startup.error && !startup.snapshot),
  ],
  async ([screen, booting, blockedByError]) => {
    if (screen === 'app' && !booting && !blockedByError) {
      clearScheduledStartupWork()
      cancelSecondaryBoot = scheduleIdle(() => {
        downloadStore.startSSE()
        void downloadStore.fetchTasks()
        void playerStore.loadExternalPlayerConfig()
        void useVerificationStore().refresh()
      }, 120)
      cancelHomePrefetch = scheduleIdle(() => {
        if (
          route.path !== '/home' &&
          (typeof navigator === 'undefined' || navigator.onLine !== false)
        ) {
          void preloadHomeView().catch(() => undefined)
          void animeStore.prefetchHomeInBackground()
        }
      }, 900)
      if (bookmarkPending) {
        bookmarkPending = false
        // Mount the palette before opening it so its open watcher can restore
        // a legacy bookmark's query and source after startup completes.
        await nextTick()
        if (route.query.search === '1' || typeof route.query.q === 'string') {
          openPalette(
            typeof route.query.q === 'string' ? route.query.q : '',
            typeof route.query.source === 'string' ? route.query.source : undefined,
          )
        }
      }
    } else if (screen !== 'app') {
      clearScheduledStartupWork()
      downloadStore.stopSSE()
    } else {
      clearScheduledStartupWork()
    }
  },
  { immediate: true },
)
const i18nStore = useI18nStore()
const hasOpenedPalette = ref(false)
const isPaletteOpen = ref(false)
const paletteQuery = ref<string | undefined>()
const paletteSource = ref<string | undefined>()
function openPalette(query?: string, source?: string) {
  hasOpenedPalette.value = true
  paletteQuery.value = query
  paletteSource.value = source
  isPaletteOpen.value = true
}

watch(
  [() => route.fullPath, () => i18nStore.currentLang],
  () => {
    if (isStandalonePipRoute.value) return
    const key = typeof route.meta?.titleKey === 'string' ? route.meta.titleKey : ''
    const title = key ? `AnimeLab — ${tx(key)}` : 'AnimeLab'
    syncNativeTitle(title)
  },
  { immediate: true },
)

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable
}

function handleBackAction(): boolean {
  if (playerStore.isOpen) {
    playerStore.closePlayer()
    return true
  }
  if (isPaletteOpen.value) {
    isPaletteOpen.value = false
    return true
  }
  const dialogCancel = document.querySelector<HTMLButtonElement>(
    '.dialog-overlay .confirmation-actions button',
  )
  if (dialogCancel) {
    dialogCancel.click()
    return true
  }
  if (window.history.length > 1 && route.path !== '/library') {
    router.back()
    return true
  }
  return false
}

function onKeyDown(e: KeyboardEvent) {
  if (startup.screen !== 'app') return
  const mod = e.ctrlKey || e.metaKey
  if (mod && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (e.repeat || document.querySelector('.dialog-overlay')) return
    if (isPaletteOpen.value) isPaletteOpen.value = false
    else openPalette()
    return
  }
  if (
    playerStore.isOpen ||
    isEditableTarget(e.target) ||
    isPaletteOpen.value ||
    document.querySelector('.dialog-overlay')
  )
    return
  if ((e.altKey && e.key === 'ArrowLeft') || (e.metaKey && e.key === '[')) {
    e.preventDefault()
    router.back()
  } else if ((e.altKey && e.key === 'ArrowRight') || (e.metaKey && e.key === ']')) {
    e.preventDefault()
    router.forward()
  } else if (mod && e.key === ',') {
    e.preventDefault()
    void router.push('/settings')
  } else if (mod && ['1', '2', '3', '4', '5'].includes(e.key)) {
    e.preventDefault()
    const paths = ['/library', '/home', '/sources', '/downloads', '/settings']
    void router.push(paths[Number(e.key) - 1])
  }
}

type BackWindow = Window & { __animelabHandleBack?: () => boolean }

onMounted(() => {
  // Initialize i18n
  i18nStore.init()

  // Listen for desktop keyboard shortcuts & Android/Desktop PiP bridges
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('animelab:native-playback-sync', onNativePlaybackSync)
  window.addEventListener('animelab:desktop-pip-sync', onDesktopPipSyncEvent)
  if (!isStandalonePipRoute.value && typeof BroadcastChannel === 'function') {
    try {
      desktopPipChannel = new BroadcastChannel(DESKTOP_PIP_CHANNEL_NAME)
      desktopPipChannel.onmessage = (ev: MessageEvent<DesktopPipSyncDetail>) => {
        applyDesktopPipSync(ev.data)
      }
    } catch {
      desktopPipChannel = null
    }
  }
  ;(window as BackWindow).__animelabHandleBack = handleBackAction
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('animelab:native-playback-sync', onNativePlaybackSync)
  window.removeEventListener('animelab:desktop-pip-sync', onDesktopPipSyncEvent)
  if (desktopPipChannel) {
    desktopPipChannel.close()
    desktopPipChannel = null
  }
  delete (window as BackWindow).__animelabHandleBack
  clearScheduledStartupWork()
  downloadStore.stopSSE()
})
</script>

<style>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.15s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.engine-boot-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 0 0 14px;
  padding: 10px 14px;
  border-radius: var(--radius-sm, 10px);
  background: var(--surface-2, rgba(255, 255, 255, 0.05));
  border: 1px solid var(--line, rgba(255, 255, 255, 0.12));
  color: var(--text);
  font-size: 0.85rem;
}

.engine-boot-banner.engine-boot-error {
  border-color: rgba(244, 63, 94, 0.45);
  background: rgba(244, 63, 94, 0.12);
}

.engine-boot-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--accent, #38bdf8);
  animation: engineBootPulse 1.2s ease-in-out infinite;
}

.engine-boot-copy {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px 10px;
  min-width: 0;
  flex: 1;
}

.engine-boot-copy span {
  color: var(--muted);
  font-size: 0.8rem;
}

@keyframes engineBootPulse {
  0%,
  100% {
    opacity: 0.35;
    transform: scale(0.9);
  }
  50% {
    opacity: 1;
    transform: scale(1.1);
  }
}
</style>
