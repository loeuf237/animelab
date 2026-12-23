<template>
  <div class="home-container">
    <!-- Native Media Header & Quick Status -->
    <header class="page-header home-top-header fade-in">
      <div>
        <h1 class="page-title home-feed-heading">
          <Rss :size="24" class="home-feed-icon" aria-hidden="true" />
          <span>{{ $t('ui.home') }}</span>
        </h1>
        <p class="page-sub">
          {{ $t('ui.your_followed_series_recent_activity_and_latest') }}
        </p>
      </div>

      <div class="home-header-tools">
        <div class="native-summary-pills">
          <router-link to="/library" class="metric-pill">
            <strong>{{ favoritesMetricLabel }}</strong>
            <span>{{ $t('ui.favorites') }}</span>
          </router-link>
          <router-link to="/sources" class="metric-pill">
            <strong>{{ tx(activeSourcesCount) }}</strong>
            <span>{{ $t('ui.sources') }}</span>
          </router-link>
          <router-link to="/downloads" class="metric-pill">
            <strong>{{ tx(downloadStore.stats.activeCount) }}</strong>
            <span>{{ $t('ui.active_2') }}</span>
          </router-link>
        </div>

        <button type="button" class="btn btn-primary" @click="emitOpenPalette">
          <Search :size="16" aria-hidden="true" />
          <span>{{ $t('ui.search') }}</span>
        </button>
      </div>
    </header>

    <!-- Compact Recent History Shelf with Episode Thumbnails -->
    <section v-if="recentHistory.length > 0" class="section fade-in" style="margin-top: 0">
      <div class="home-section-head">
        <h2 class="section-title" style="margin: 0">
          <Clock :size="18" aria-hidden="true" />
          {{ $t('ui.resume_recent') }}
        </h2>
        <router-link to="/history" class="btn btn-sm">{{ $t('ui.history') }}</router-link>
      </div>

      <div class="flux-history-strip">
        <router-link
          v-for="item in recentHistory.slice(0, 10)"
          :key="`${item.id || item.animeUrl}-${item.episodeNumber}`"
          :to="
            item.animeUrl
              ? {
                  path: '/anime',
                  query: { url: item.animeUrl, source: item.source || 'french-manga' },
                }
              : '/history'
          "
          class="flux-history-card"
        >
          <div class="flux-history-thumb">
            <img
              v-if="historyThumb(item) && !brokenThumbs.has(historyThumbKey(item))"
              :src="resolveImageUrl(historyThumb(item))"
              :alt="historyTitle(item)"
              loading="lazy"
              @error="markThumbBroken(historyThumbKey(item))"
            />
            <div v-else class="flux-history-thumb-fallback" aria-hidden="true">
              <Play :size="16" />
            </div>
            <span v-if="item.episodeNumber" class="flux-history-ep-pill">
              {{ $t('ui.ep_2') }} {{ tx(item.episodeNumber) }}
            </span>
            <span
              v-if="historyProgressPercent(item) > 0"
              class="flux-history-progress"
              aria-hidden="true"
            >
              <i :style="{ width: `${historyProgressPercent(item)}%` }"></i>
            </span>
          </div>

          <div class="flux-history-copy">
            <strong class="flux-history-title">{{ historyTitle(item) }}</strong>
            <span class="flux-history-meta">
              <span v-if="item.source">{{ tx(item.source) }}</span>
              <span v-if="item.source && historyTimeLabel(item)">•</span>
              <span v-if="historyTimeLabel(item)">{{ historyTimeLabel(item) }}</span>
            </span>
          </div>
        </router-link>
      </div>
    </section>

    <!-- Latest Releases Section with Source Chips -->
    <section class="section fade-in" style="margin-top: 0">
      <p v-if="animeStore.error" role="alert">
        {{ tx(animeStore.error) }}
        <button class="btn" @click="refreshFeed">{{ $t('ui.retry') }}</button>
      </p>

      <div class="releases-tabs-header home-releases-head">
        <h2 class="section-title">
          <Sparkles :size="18" aria-hidden="true" />
          {{ $t('ui.latest_releases') }}
        </h2>
        <div class="home-releases-controls">
          <span
            v-if="animeStore.isReleasesLoading && currentReleases.length > 0"
            class="home-refresh-hint"
            aria-live="polite"
          >
            {{ $t('ui.refreshing_or_testing') }}
          </span>
          <SourceSelector
            v-model="releaseTab"
            :sources="sourceOptions"
            :label="$t('ui.releases_from')"
            :include-all="false"
            @update:model-value="selectReleaseSource"
          />
          <button
            type="button"
            class="icon-button"
            :title="$t('ui.refresh_stream')"
            :aria-label="$t('ui.refresh_stream')"
            @click="refreshFeed"
          >
            <RefreshCw
              :size="16"
              :class="{ 'is-spinning': animeStore.isReleasesLoading }"
              aria-hidden="true"
            />
          </button>
        </div>
      </div>

      <div class="source-filter-chips" role="tablist" :aria-label="$t('ui.sources')">
        <button
          v-for="src in sourceOptions"
          :key="src.id"
          type="button"
          role="tab"
          class="source-chip-btn"
          :class="{ active: releaseTab === src.id }"
          :aria-selected="releaseTab === src.id"
          @click="selectReleaseSource(src.id)"
        >
          {{ tx(src.name) }}
        </button>
      </div>

      <div v-if="uniqueFeedChallenges.length" class="source-feed-verify" role="status">
        <div
          v-for="challenge in uniqueFeedChallenges"
          :key="challenge.domain"
          class="source-feed-verify-row"
        >
          <span class="source-feed-verify-text">
            <ShieldCheck :size="15" aria-hidden="true" />
            <span>
              {{
                verification.job?.domain === challenge.domain
                  ? $t('ui.verification_in_progress')
                  : $t('ui.this_source_requires_verification')
              }}
            </span>
          </span>
          <div class="source-feed-verify-actions">
            <template v-if="verification.job?.domain === challenge.domain">
              <button
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="verification.busy"
                @click="verification.complete()"
              >
                {{ $t('ui.done') }}
              </button>
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                :disabled="verification.busy"
                @click="verification.cancel()"
              >
                {{ $t('ui.cancel') }}
              </button>
            </template>
            <template
              v-else-if="verification.preferredMode(challenge.domain) || verification.isRefreshing"
            >
              <button
                type="button"
                class="btn btn-secondary btn-sm home-verify-btn"
                :disabled="verification.busy || !!verification.job"
                @click="startHomeVerification(challenge.domain)"
              >
                {{
                  verification.preferredMode(challenge.domain) === 'webview'
                    ? $t('ui.verify_in_webview')
                    : $t('ui.verify_access')
                }}
              </button>
            </template>
            <template v-else>
              <a
                class="btn btn-secondary btn-sm"
                :href="challengeSiteUrl(challenge)"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ $t('ui.open_website') }}
              </a>
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                :disabled="verification.busy"
                @click="verification.retry(challenge.domain)"
              >
                {{ $t('ui.retry') }}
              </button>
            </template>
          </div>
        </div>
        <p v-if="verification.error" class="source-feed-verify-error" role="alert">
          {{ tx(verification.error) }}
        </p>
      </div>
      <p v-for="warning in feedErrors" :key="warning.source" role="alert">
        {{ tx(warning.message) }}
        <template v-if="warning.url">
          <button
            v-if="verification.canOpenWebView || verification.isRefreshing"
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="verification.busy"
            @click="openWarningUrl(warning.url)"
          >
            {{ $t('ui.verify_in_webview') }}
          </button>
          <a v-else :href="warning.url" target="_blank" rel="noopener noreferrer">{{
            $t('ui.open_website')
          }}</a>
        </template>
        <button class="btn" @click="refreshFeed">{{ $t('ui.retry') }}</button>
        <ProxyRotationButton v-if="warning.domain" :domain="warning.domain" :retry="refreshFeed" />
      </p>

      <!-- Releases Content -->
      <SkeletonGrid
        v-if="isLoadingReleases"
        :count="10"
        :label="$t('ui.loading_latest_releases')"
      />

      <template v-else-if="currentReleases.length > 0">
        <div class="results-grid animate-fade-in">
          <PosterCard
            v-for="anime in visibleReleases"
            :key="anime.url"
            :title="anime.title"
            :image-url="anime.imageUrl"
            :to="{ path: '/anime', query: { url: anime.url, source: anime.source || releaseTab } }"
            :subtitle="anime.type || 'Anime'"
            :version="anime.version"
            :episode-info="anime.latestEpisode || anime.episodeInfo"
            :anime-url="anime.url"
            :anime-source="anime.source || releaseTab"
          />
        </div>
        <div v-if="hasMoreReleases" class="home-show-more-row">
          <button
            type="button"
            class="btn btn-secondary btn-sm home-show-more-btn"
            @click="visibleCount += RELEASES_PAGE_SIZE"
          >
            {{ $t('ui.show_more') }} ({{ currentReleases.length - visibleReleases.length }})
          </button>
        </div>
      </template>

      <div
        v-else-if="!feedChallenges.length && !feedErrors.length && !animeStore.error"
        class="empty-state"
      >
        <h3>{{ $t('ui.no_releases_found_for_this_source') }}</h3>
        <p>{{ $t('ui.refresh_the_feed_or_try_another_source_above') }}</p>
        <button class="btn btn-primary" style="margin-top: 12px" @click="refreshFeed">
          {{ $t('ui.refresh_stream') }}
        </button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { Clock, Play, RefreshCw, Rss, Search, ShieldCheck, Sparkles } from 'lucide-vue-next'
import { language, tx } from '@/utils/locale'
import { useI18n } from 'vue-i18n'
import { resolveImageUrl } from '@/utils/media'
import { ref, computed, watch, onMounted, onActivated } from 'vue'
import { usePullToRefresh } from '@/utils/pullRefresh'
import { useSourcePreferences } from '@/stores/sourcePreferences'
import { useDownloadStore } from '@/stores/downloads'
import { useLibraryStore } from '@/stores/library'
import { useVerificationStore } from '@/stores/verification'
import SourceSelector from '@/components/SourceSelector.vue'
import ProxyRotationButton from '@/components/ProxyRotationButton.vue'
import PosterCard from '@/components/PosterCard.vue'
import SkeletonGrid from '@/components/SkeletonGrid.vue'
import { useAnimeStore } from '@/stores/anime'
import type { AnimeResult, FavoriteItem, HistoryItem, SourceChallenge } from '@/types'

defineOptions({ name: 'HomeView' })
const { t } = useI18n()
const animeStore = useAnimeStore()
const brokenThumbs = ref(new Set<string>())

function historyThumbKey(item: HistoryItem): string {
  return `${item.id || item.animeUrl || ''}-${item.episodeNumber || ''}`
}

function markThumbBroken(key: string) {
  brokenThumbs.value = new Set([...brokenThumbs.value, key])
}

function historyThumb(item: HistoryItem): string {
  return item.thumbnailUrl || item.animeImageUrl || ''
}

function historyTitle(item: HistoryItem): string {
  const raw = item.animeName || item.animeTitle
  return raw ? tx(raw) : t('ui.anime_singular')
}

function historyProgressPercent(item: HistoryItem): number {
  const pos = Number(item.lastPosition || 0)
  const dur = Number(item.duration || 0)
  if (pos <= 0 || dur <= 0) return 0
  return Math.min(100, Math.max(4, Math.round((pos / dur) * 100)))
}

function historyTimeLabel(item: HistoryItem): string {
  const iso = item.updatedAt || item.createdAt
  if (!iso) return ''
  try {
    const d = new Date(iso)
    const now = new Date()
    const sameDay =
      d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate()
    if (sameDay) {
      return d.toLocaleTimeString(language.value, { hour: '2-digit', minute: '2-digit' })
    }
    return d.toLocaleDateString(language.value, { day: '2-digit', month: '2-digit' })
  } catch {
    return ''
  }
}
const downloadStore = useDownloadStore()
const libraryStore = useLibraryStore()
const verification = useVerificationStore()
let firstActivation = true
onActivated(() => {
  if (firstActivation) firstActivation = false
  else {
    if (!animeStore.homeSummary) void animeStore.fetchHomeSummary()
    if (!animeStore.loadedFeedSources.has(releaseTab.value) && !animeStore.homeFeed) {
      void animeStore.fetchHomeFeedForSource(releaseTab.value)
    }
  }
})

const RELEASES_PAGE_SIZE = 12
const visibleCount = ref(RELEASES_PAGE_SIZE)
const preferences = useSourcePreferences()
const selectedSource = ref(preferences.defaultSource)
const releaseTab = ref(
  preferences.defaultSource === 'all'
    ? language.value === 'en'
      ? 'animepahe'
      : 'french-manga'
    : preferences.defaultSource,
)
watch(
  () => preferences.defaultSource,
  (source) => {
    selectedSource.value = source
    if (source !== 'all' && source !== releaseTab.value) {
      releaseTab.value = source
      visibleCount.value = RELEASES_PAGE_SIZE
      if (!animeStore.loadedFeedSources.has(source)) {
        void animeStore.fetchHomeFeedForSource(source)
      }
    }
  },
)

const emit = defineEmits<{
  (e: 'open-palette', q?: string, source?: string): void
}>()

onMounted(() => {
  if (!verification.options && !verification.isRefreshing) {
    void verification.refresh()
  }
  void animeStore.fetchHomeSummary()
  void animeStore.fetchHomeFeedForSource(releaseTab.value)
})

const enabledExtensions = computed(() => {
  return animeStore.homeFeed?.enabledExtensions ?? animeStore.homeSummary?.enabledExtensions ?? []
})

const DEFAULT_NATIVE_SOURCE_OPTIONS = [
  { id: 'french-manga', name: 'French-Manga' },
  { id: 'french-stream', name: 'French-Stream' },
  { id: 'voir-anime', name: 'VoirAnime' },
  { id: 'animepahe', name: 'AnimePahe' },
]

const enabledNativeSources = computed(() => {
  const configured =
    animeStore.homeFeed?.enabledNativeSources ?? animeStore.homeSummary?.enabledNativeSources
  if (configured !== undefined) {
    return configured.map((src) => ({ id: String(src.id || src.pkg), name: src.name }))
  }
  return DEFAULT_NATIVE_SOURCE_OPTIONS
})

const favorites = computed<FavoriteItem[]>(() => {
  if (libraryStore.hasLoadedFavorites) {
    return libraryStore.favorites
  }
  return animeStore.homeSummary?.favorites || animeStore.homeFeed?.favorites || []
})

const recentHistory = computed<HistoryItem[]>(() => {
  return (
    animeStore.homeSummary?.recentHistory ||
    animeStore.homeFeed?.recentHistory ||
    libraryStore.history ||
    []
  )
})

const favoritesCount = computed(() => {
  return favorites.value.length
})

const hasFavoritesSnapshot = computed(() => {
  return Boolean(libraryStore.hasLoadedFavorites || animeStore.homeSummary || animeStore.homeFeed)
})

const favoritesMetricLabel = computed(() => {
  return hasFavoritesSnapshot.value ? tx(favoritesCount.value) : '…'
})

const activeSourcesCount = computed(() => {
  return enabledNativeSources.value.length + enabledExtensions.value.length
})

const feedChallenges = computed(() =>
  (animeStore.homeFeed?.challenges || []).filter((c) => c.source === releaseTab.value),
)
const uniqueFeedChallenges = computed(() =>
  feedChallenges.value.filter((c, i, all) => all.findIndex((x) => x.domain === c.domain) === i),
)
watch(
  uniqueFeedChallenges,
  (list) => {
    if (list.length && !verification.options) void verification.refresh()
  },
  { immediate: true },
)
const feedErrors = computed(() =>
  (animeStore.homeFeed?.errors || []).filter((c) => c.source === releaseTab.value),
)
const currentReleases = computed<AnimeResult[]>(() => {
  const feed = animeStore.homeFeed
  if (feed) {
    if (feed.latestReleases && feed.latestReleases[releaseTab.value]) {
      return feed.latestReleases[releaseTab.value]
    }
    if (releaseTab.value === 'french-manga') {
      return feed.latestFrenchManga || []
    }
    if (releaseTab.value === 'french-stream') {
      return feed.latestFrenchStream || []
    }
    if (releaseTab.value === 'voir-anime') {
      return feed.latestVoirAnime || []
    }
    if (releaseTab.value === 'animepahe') {
      return feed.latestAnimePahe || []
    }
    if (feed.extensionsReleases && feed.extensionsReleases[releaseTab.value]) {
      return feed.extensionsReleases[releaseTab.value].releases || []
    }
    return []
  }

  return animeStore.homeSummary?.cachedReleases?.[releaseTab.value] || []
})

const visibleReleases = computed(() => currentReleases.value.slice(0, visibleCount.value))
const hasMoreReleases = computed(() => currentReleases.value.length > visibleReleases.value.length)

const isLoadingReleases = computed(() => {
  return animeStore.isReleasesLoading && currentReleases.value.length === 0
})

const sourceOptions = computed(() => [
  ...enabledNativeSources.value,
  ...enabledExtensions.value
    .filter((ext) => ext.supportsLatest !== false)
    .map((ext) => ({ id: String(ext.id || ext.pkg), name: ext.name.replace(/^Aniyomi:\s*/i, '') })),
])

watch(
  sourceOptions,
  (opts) => {
    if (opts.length && !opts.some((opt) => opt.id === releaseTab.value)) {
      releaseTab.value = opts[0]!.id
      visibleCount.value = RELEASES_PAGE_SIZE
      if (!animeStore.loadedFeedSources.has(releaseTab.value)) {
        void animeStore.fetchHomeFeedForSource(releaseTab.value)
      }
    }
  },
  { immediate: true },
)

function selectReleaseSource(id: string) {
  releaseTab.value = id
  visibleCount.value = RELEASES_PAGE_SIZE
  preferences.setDefault(id)
  if (!animeStore.loadedFeedSources.has(id)) {
    void animeStore.fetchHomeFeedForSource(id)
  }
}

function emitOpenPalette() {
  emit('open-palette', '', selectedSource.value)
}

usePullToRefresh(() => refreshFeed())

async function refreshFeed() {
  await Promise.all([
    animeStore.fetchHomeSummary(true),
    animeStore.fetchHomeFeedForSource(releaseTab.value, true),
  ])
}

function startHomeVerification(domain: string) {
  void verification.start(domain, verification.preferredMode(domain) || 'auto')
}

function openWarningUrl(url: string) {
  void verification.openWebView(url)
}

function challengeSiteUrl(challenge: SourceChallenge) {
  try {
    const parsed = new URL(challenge.url || `https://${challenge.domain}/`)
    if (
      ['http:', 'https:'].includes(parsed.protocol) &&
      parsed.hostname === challenge.domain &&
      !parsed.username &&
      !parsed.password
    ) {
      return parsed.href
    }
  } catch {
    /* Fall back to the verified challenge domain. */
  }
  return `https://${challenge.domain}/`
}
</script>

<style scoped>
.home-container {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.home-top-header {
  margin-bottom: 0;
  flex-wrap: wrap;
}

.home-header-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.home-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.home-releases-head {
  margin-bottom: 12px;
}

.home-releases-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.home-refresh-hint {
  font-size: 12px;
  color: var(--muted);
}

.is-spinning {
  animation: home-spin 1s linear infinite;
}

@keyframes home-spin {
  to {
    transform: rotate(360deg);
  }
}

.home-show-more-row {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}

.home-show-more-btn {
  min-width: 180px;
}

.home-feed-heading {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.home-feed-icon {
  color: var(--accent);
  flex-shrink: 0;
}

.flux-history-strip {
  display: flex;
  gap: 10px;
  overflow-x: auto;
  padding-bottom: 4px;
  scrollbar-width: thin;
  -webkit-overflow-scrolling: touch;
}

.flux-history-card {
  flex: 0 0 236px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  border-radius: 14px;
  background: var(--panel);
  border: 1px solid var(--line);
  text-decoration: none;
  color: var(--text);
  transition:
    border-color var(--transition),
    background var(--transition);
}

.flux-history-card:hover {
  border-color: var(--accent);
  background: var(--panel-strong);
}

.flux-history-thumb {
  position: relative;
  width: 78px;
  height: 52px;
  border-radius: 9px;
  overflow: hidden;
  flex-shrink: 0;
  background: var(--surface);
  border: 1px solid var(--line);
}

.flux-history-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.flux-history-thumb-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--accent);
  background: var(--accent-container);
}

.flux-history-ep-pill {
  position: absolute;
  right: 4px;
  bottom: 5px;
  padding: 1px 5px;
  border-radius: 5px;
  background: rgba(12, 14, 18, 0.82);
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.3;
}

.flux-history-progress {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: rgba(255, 255, 255, 0.22);
}

.flux-history-progress i {
  display: block;
  height: 100%;
  background: var(--accent);
}

.flux-history-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.flux-history-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.25;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.flux-history-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.source-feed-verify {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 14px;
  margin-bottom: 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel);
  color: var(--muted);
  font-size: 13px;
}

.source-feed-verify-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 12px;
}

.source-feed-verify-text {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.source-feed-verify-actions {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.home-verify-btn {
  opacity: 0.92;
}

.source-feed-verify-error {
  margin: 0;
  font-size: 12px;
  color: var(--danger, #f87171);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 20px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  color: var(--muted);
  text-align: center;
}
</style>
