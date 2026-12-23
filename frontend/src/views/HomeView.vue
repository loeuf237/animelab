<template>
  <div class="home-container">
    <!-- Native Media Header & Quick Status -->
    <header class="page-header home-top-header fade-in">
      <div>
        <h1 class="page-title">{{ $t('ui.home') }}</h1>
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

    <!-- Continue / Recent Activity Shelf -->
    <section v-if="recentHistory.length > 0" class="section fade-in" style="margin-top: 0">
      <div class="home-section-head">
        <h2 class="section-title" style="margin: 0">
          <Clock :size="18" aria-hidden="true" />
          {{ $t('ui.resume_recent') }}
        </h2>
        <router-link to="/history" class="btn btn-sm">{{ $t('ui.history') }}</router-link>
      </div>

      <div class="native-shelf-row">
        <router-link
          v-for="item in recentHistory.slice(0, 8)"
          :key="`${item.id || item.animeUrl}-${item.episodeNumber}`"
          :to="
            item.animeUrl
              ? {
                  path: '/anime',
                  query: { url: item.animeUrl, source: item.source || 'french-manga' },
                }
              : '/history'
          "
          class="native-shelf-card"
        >
          <div class="shelf-card-top">
            <span class="badge badge-source">{{
              item.source ? tx(item.source) : $t('ui.anime_singular')
            }}</span>
            <span v-if="item.episodeNumber" class="ep-badge">
              {{ $t('ui.ep_2') }} {{ tx(item.episodeNumber) }}
            </span>
          </div>
          <strong class="shelf-card-title">{{
            item.animeName || item.animeTitle
              ? tx(item.animeName || item.animeTitle)
              : $t('ui.anime_singular')
          }}</strong>
          <span class="shelf-card-sub">{{ item.status ? tx(item.status) : $t('ui.recent') }}</span>
        </router-link>
      </div>
    </section>

    <!-- Quick Favorites Section -->
    <section v-if="favorites.length > 0" class="section fade-in" style="margin-top: 0">
      <div class="home-section-head">
        <h2 class="section-title" style="margin: 0">
          <Bookmark :size="18" aria-hidden="true" />
          {{ $t('ui.quick_access_to_favorites') }}
        </h2>
        <router-link to="/library" class="btn btn-sm">{{ $t('ui.view_all') }}</router-link>
      </div>
      <div class="results-grid">
        <PosterCard
          v-for="fav in favorites.slice(0, 10)"
          :key="fav.url"
          :title="fav.title"
          :image-url="fav.imageUrl"
          :to="{ path: '/anime', query: { url: fav.url, source: fav.source || 'french-manga' } }"
          :subtitle="fav.source || 'french-manga'"
          :favorite="true"
          :auto-download="fav.autoDownload"
          :anime-url="fav.url"
          :anime-source="fav.source || 'french-manga'"
        />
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
import { Bookmark, Clock, RefreshCw, Search, ShieldCheck, Sparkles } from 'lucide-vue-next'
import { language, tx } from '@/utils/locale'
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
const animeStore = useAnimeStore()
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

.shelf-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.shelf-card-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.shelf-card-sub {
  font-size: 11.5px;
  color: var(--muted);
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
