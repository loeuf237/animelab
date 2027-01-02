<template>
  <article
    class="anime-card poster-card"
    :class="{ 'is-long-pressing': isHolding, 'is-in-library': isInLibrary && !favorite }"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="cancelHold"
    @pointercancel="cancelHold"
    @pointerleave="cancelHold"
    @click.capture="onLinkClick"
    @contextmenu="onContextMenu"
    @dragstart.prevent
  >
    <router-link :to="to" class="card-link">
      <div ref="mediaEl" class="poster-card-media">
        <div
          v-if="displayImageUrl && !imageBroken && !imageLoaded"
          class="poster-card-shimmer"
          aria-hidden="true"
        />
        <img
          v-if="queuedSrc && !imageBroken"
          ref="imgEl"
          :src="queuedSrc"
          :alt="tx(title)"
          :class="{ 'is-loaded': imageLoaded }"
          loading="lazy"
          decoding="async"
          fetchpriority="low"
          @load="onImageLoad"
          @error="onImageError"
        />
        <GenericCoverArtwork
          v-else-if="!displayImageUrl || imageBroken"
          :title="title"
          class="poster-card-fallback-art"
        />

        <div
          v-if="isInLibrary && !favorite"
          class="poster-in-library-badge"
          data-testid="in-library-badge"
        >
          <BookmarkCheck :size="12" aria-hidden="true" />
          <span>{{ $t('ui.in_library') }}</span>
        </div>

        <div v-if="isHolding" class="poster-hold-overlay" aria-hidden="true">
          <div class="poster-hold-ring"></div>
        </div>

        <div
          v-if="version || episodeInfo || autoDownload || $slots.badges"
          class="poster-card-scrim"
        >
          <slot name="badges">
            <span v-if="autoDownload" class="chip chip-auto">Auto-DL</span>
            <span v-if="version" class="version-badge">{{ tx(version) }}</span>
            <span v-if="episodeInfo" class="ep-badge">{{ tx(episodeInfo) }}</span>
          </slot>
        </div>
      </div>

      <div class="poster-card-body">
        <h3 class="poster-card-title" :title="tx(title)">{{ tx(title) }}</h3>
        <span v-if="subtitle" class="poster-card-sub">{{ tx(subtitle) }}</span>
      </div>
    </router-link>

    <div v-if="$slots.footer" class="poster-card-footer">
      <slot name="footer" />
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { BookmarkCheck } from 'lucide-vue-next'
import GenericCoverArtwork from '@/components/GenericCoverArtwork.vue'
import { tx } from '@/utils/locale'
import { acquireImageSlot } from '@/utils/imageQueue'
import { canFallbackToImageProxy, proxyImageUrl, resolveImageUrl } from '@/utils/media'
import { isAndroidEngineBooting, waitForAndroidEngine } from '@/utils/platform'
import { useLongPressLibraryStore } from '@/stores/longPressLibrary'

const props = defineProps<{
  title: string
  imageUrl?: string | null
  to: RouteLocationRaw
  subtitle?: string | null
  version?: string | null
  episodeInfo?: string | null
  favorite?: boolean
  autoDownload?: boolean
  animeUrl?: string | null
  animeSource?: string | null
}>()

const longPressStore = useLongPressLibraryStore()
const isInLibrary = computed(
  () =>
    Boolean(props.favorite) ||
    (Boolean(props.animeUrl) && longPressStore.isInLibrary(props.animeUrl)),
)

const LONG_PRESS_MS = 500
const isHolding = ref(false)
let holdTimeout: ReturnType<typeof setTimeout> | null = null
let holdStartX = 0
let holdStartY = 0
let suppressNextClick = false

function onPointerDown(e: PointerEvent) {
  if (!longPressStore.isActiveOnDevice || !props.animeUrl) return
  if (e.button !== 0 && e.pointerType === 'mouse') return
  cancelHold()
  holdStartX = e.clientX
  holdStartY = e.clientY
  isHolding.value = true
  holdTimeout = setTimeout(() => {
    holdTimeout = null
    isHolding.value = false
    suppressNextClick = true
    void longPressStore.handleLongPress({
      url: props.animeUrl!,
      title: props.title,
      imageUrl: props.imageUrl || '',
      source: props.animeSource || '',
    })
  }, LONG_PRESS_MS)
}

function onPointerMove(e: PointerEvent) {
  if (!holdTimeout) return
  if (Math.hypot(e.clientX - holdStartX, e.clientY - holdStartY) > 10) {
    cancelHold()
  }
}

function cancelHold() {
  if (holdTimeout) {
    clearTimeout(holdTimeout)
    holdTimeout = null
  }
  isHolding.value = false
}

function onContextMenu(e: Event) {
  if (longPressStore.isActiveOnDevice && props.animeUrl) {
    e.preventDefault()
  }
}

function onLinkClick(e: MouseEvent) {
  if (suppressNextClick) {
    suppressNextClick = false
    e.preventDefault()
    e.stopPropagation()
  }
}

const imageBroken = ref(false)
const imageLoaded = ref(false)
const useProxyFallback = ref(false)
const imgEl = ref<HTMLImageElement | null>(null)
const mediaEl = ref<HTMLElement | null>(null)
const inViewport = ref(typeof IntersectionObserver === 'undefined')
const queuedSrc = ref('')
let releaseSlot: (() => void) | null = null
let loadTicket = 0
let observer: IntersectionObserver | null = null

const displayImageUrl = computed(() =>
  props.favorite || useProxyFallback.value
    ? proxyImageUrl(props.imageUrl)
    : resolveImageUrl(props.imageUrl),
)

function releaseCurrentSlot() {
  const fn = releaseSlot
  releaseSlot = null
  fn?.()
}

function scheduleImageLoad() {
  loadTicket += 1
  const ticket = loadTicket
  releaseCurrentSlot()
  const target = displayImageUrl.value
  if (!target || imageBroken.value) {
    queuedSrc.value = ''
    return
  }
  if (!inViewport.value) {
    return
  }
  const startFetch = () => {
    void acquireImageSlot().then((release) => {
      if (
        ticket !== loadTicket ||
        !inViewport.value ||
        imageBroken.value ||
        displayImageUrl.value !== target
      ) {
        release()
        return
      }
      releaseSlot = release
      queuedSrc.value = target
      void nextTick(syncCompleteState)
    })
  }
  if (target.startsWith('/api/') && isAndroidEngineBooting()) {
    void waitForAndroidEngine().then((state) => {
      if (ticket !== loadTicket || !state.ready) return
      startFetch()
    })
    return
  }
  startFetch()
}

function onImageLoad() {
  imageLoaded.value = true
  releaseCurrentSlot()
}

function onImageError() {
  releaseCurrentSlot()
  if (!useProxyFallback.value && canFallbackToImageProxy(props.imageUrl, displayImageUrl.value)) {
    useProxyFallback.value = true
    imageLoaded.value = false
    scheduleImageLoad()
    return
  }
  imageBroken.value = true
}

function syncCompleteState() {
  if (imgEl.value?.complete && imgEl.value.naturalWidth > 0) {
    imageLoaded.value = true
    releaseCurrentSlot()
  }
}

onMounted(() => {
  if (typeof IntersectionObserver !== 'undefined' && mediaEl.value) {
    observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          inViewport.value = true
          observer?.disconnect()
          observer = null
          scheduleImageLoad()
        }
      },
      { rootMargin: '180px' },
    )
    observer.observe(mediaEl.value)
  } else {
    inViewport.value = true
    scheduleImageLoad()
  }
  syncCompleteState()
})

onUnmounted(() => {
  cancelHold()
  loadTicket += 1
  observer?.disconnect()
  observer = null
  releaseCurrentSlot()
})

watch(
  () => props.imageUrl,
  () => {
    imageBroken.value = false
    imageLoaded.value = false
    useProxyFallback.value = false
    queuedSrc.value = ''
    scheduleImageLoad()
  },
)
</script>

<style scoped>
.poster-card {
  content-visibility: auto;
  contain-intrinsic-size: auto 280px;
  animation: posterReveal 0.24s cubic-bezier(0.2, 0, 0, 1) both;
}
.poster-card.is-long-pressing {
  transform: scale(0.96);
  transition: transform 0.14s ease;
}
.poster-card.is-in-library .poster-card-media img.is-loaded {
  opacity: 0.52;
  filter: saturate(0.75);
}
.poster-in-library-badge {
  position: absolute;
  top: 6px;
  left: 6px;
  z-index: 3;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: calc(100% - 12px);
  padding: 3px 7px;
  border-radius: 7px;
  background: var(--accent);
  color: var(--accent-ink, #0b1020);
  font-size: 11px;
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: 0.01em;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.42);
  pointer-events: none;
}
.poster-in-library-badge span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.poster-hold-overlay {
  position: absolute;
  inset: 0;
  z-index: 4;
  background: rgba(0, 0, 0, 0.42);
  display: flex;
  align-items: center;
  justify-content: center;
  pointer-events: none;
}
.poster-hold-ring {
  width: 38px;
  height: 38px;
  border-radius: 9999px;
  border: 3px solid rgba(255, 255, 255, 0.25);
  border-top-color: var(--accent);
  animation: posterHoldSpin 0.5s linear forwards;
}
@keyframes posterHoldSpin {
  from {
    transform: rotate(0deg) scale(0.85);
  }
  to {
    transform: rotate(360deg) scale(1);
  }
}

.poster-card-shimmer {
  position: absolute;
  inset: 0;
  background: linear-gradient(
    105deg,
    var(--surface-3) 20%,
    var(--surface-4) 50%,
    var(--surface-3) 80%
  );
  animation: posterImgShimmer 1.35s ease-in-out infinite;
}

.poster-card-media img {
  opacity: 0;
  transform: scale(1.02);
  transition:
    opacity 0.28s ease,
    transform 0.32s ease;
}

.poster-card-media img.is-loaded {
  opacity: 1;
  transform: scale(1);
}

@keyframes posterReveal {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes posterImgShimmer {
  0%,
  100% {
    opacity: 0.55;
  }
  50% {
    opacity: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .poster-card,
  .poster-card-shimmer {
    animation: none;
  }
  .poster-card-media img {
    opacity: 1;
    transform: none;
    transition: none;
  }
}
</style>
