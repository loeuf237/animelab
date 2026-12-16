<template>
  <article class="anime-card poster-card">
    <router-link :to="to" class="card-link">
      <div class="poster-card-media">
        <div
          v-if="displayImageUrl && !imageBroken && !imageLoaded"
          class="poster-card-shimmer"
          aria-hidden="true"
        />
        <img
          v-if="displayImageUrl && !imageBroken"
          ref="imgEl"
          :src="displayImageUrl"
          :alt="tx(title)"
          :class="{ 'is-loaded': imageLoaded }"
          loading="lazy"
          @load="imageLoaded = true"
          @error="onImageError"
        />
        <div v-else class="poster-card-fallback" aria-hidden="true">
          <Film :size="28" />
        </div>

        <div
          v-if="version || episodeInfo || favorite || autoDownload || $slots.badges"
          class="poster-card-scrim"
        >
          <slot name="badges">
            <span v-if="favorite" class="fav-badge">{{ $t('ui.favorite') }}</span>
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
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { Film } from 'lucide-vue-next'
import { tx } from '@/utils/locale'
import { canFallbackToImageProxy, proxyImageUrl, resolveImageUrl } from '@/utils/media'

const props = defineProps<{
  title: string
  imageUrl?: string | null
  to: RouteLocationRaw
  subtitle?: string | null
  version?: string | null
  episodeInfo?: string | null
  favorite?: boolean
  autoDownload?: boolean
}>()

const imageBroken = ref(false)
const imageLoaded = ref(false)
const useProxyFallback = ref(false)
const imgEl = ref<HTMLImageElement | null>(null)
const displayImageUrl = computed(() =>
  props.favorite || useProxyFallback.value
    ? proxyImageUrl(props.imageUrl)
    : resolveImageUrl(props.imageUrl),
)

function onImageError() {
  if (!useProxyFallback.value && canFallbackToImageProxy(props.imageUrl, displayImageUrl.value)) {
    useProxyFallback.value = true
    imageLoaded.value = false
    return
  }
  imageBroken.value = true
}

function syncCompleteState() {
  if (imgEl.value?.complete && imgEl.value.naturalWidth > 0) {
    imageLoaded.value = true
  }
}

onMounted(syncCompleteState)
watch(
  () => props.imageUrl,
  () => {
    imageBroken.value = false
    imageLoaded.value = false
    useProxyFallback.value = false
    void nextTick(syncCompleteState)
  },
)
</script>

<style scoped>
.poster-card {
  animation: posterReveal 0.24s cubic-bezier(0.2, 0, 0, 1) both;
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
