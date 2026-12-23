<template>
  <div class="library-container">
    <div class="page-header">
      <div>
        <h1 class="page-title">{{ $t('ui.my_library') }}</h1>
        <p class="page-sub">
          {{ $t('ui.manage_favorite_series_and_automatic_monitoring') }}
        </p>
      </div>

      <div style="display: flex; gap: 10px">
        <details v-if="favorites.length" class="library-options">
          <summary class="btn">Options</summary>
          <button type="button" class="btn btn-danger" @click="clearDialogOpen = true">
            {{ $t('ui.clear_library') }}
          </button>
        </details>
        <button class="btn btn-primary" @click="libraryStore.fetchFavorites">
          {{ $t('ui.refresh') }}
        </button>
      </div>
    </div>

    <!-- Title filter: local only, never touches the store -->
    <div class="library-filter">
      <label class="sr-only" for="library-filter-input">{{ $t('ui.filter_library_titles') }}</label>
      <input
        id="library-filter-input"
        v-model="query"
        type="search"
        class="library-filter-input"
        :placeholder="$t('ui.filter_by_title')"
        :aria-label="$t('ui.filter_library_titles')"
      />
      <button
        v-if="query"
        type="button"
        class="icon-button library-filter-clear"
        :title="$t('ui.clear_filter')"
        :aria-label="$t('ui.clear_filter')"
        @click="query = ''"
      >
        ✕
      </button>
    </div>

    <!-- Compact Metrics Bar -->
    <div class="native-summary-pills" style="margin-bottom: 18px">
      <div class="metric-pill">
        <strong>{{ tx(favorites.length) }}</strong>
        <span>{{ $t('ui.followed_series') }}</span>
      </div>
      <div class="metric-pill">
        <strong>{{ tx(autoDownloadCount) }}</strong>
        <span>{{ $t('ui.auto_download_enabled') }}</span>
      </div>
      <div class="metric-pill">
        <strong>{{ tx(distinctSourcesCount) }}</strong>
        <span>{{ $t('ui.sources_2') }}</span>
      </div>
    </div>

    <p v-if="libraryStore.favoritesError" role="alert">{{ tx(libraryStore.favoritesError) }}</p>
    <p v-if="libraryStore.isLoading && !favorites.length" role="status">
      {{ $t('ui.loading_library') }}
    </p>
    <!-- Empty State -->
    <div
      v-if="!libraryStore.isLoading && !libraryStore.favoritesError && favorites.length === 0"
      class="empty-state"
    >
      <h3>{{ $t('ui.no_anime_in_your_library') }}</h3>
      <p>
        {{ $t('ui.browse_releases_or_search_to_add_favorite_series') }}
      </p>
      <router-link to="/home" class="btn btn-primary" style="margin-top: 14px">{{
        $t('ui.discover_anime')
      }}</router-link>
      <button
        type="button"
        class="btn btn-secondary"
        style="margin-top: 12px"
        @click="startup.screen = 'theme'"
      >
        {{ $t('ui.getting_started_guide') }}
      </button>
    </div>

    <!-- No match for the current filter -->
    <div v-else-if="visibleFavorites.length === 0" class="empty-state" role="status">
      <h3>{{ $t('ui.no_series_matches_your_filter') }}</h3>
      <p>{{ $t('ui.the_library_is_unchanged_only_the_display_is_fil') }}</p>
      <button type="button" class="btn" style="margin-top: 14px" @click="query = ''">
        {{ $t('ui.clear_filter') }}
      </button>
    </div>

    <!-- Favorites Grid -->
    <div v-else class="results-grid animate-fade-in">
      <PosterCard
        v-for="fav in visibleFavorites"
        :key="fav.url"
        :title="fav.title"
        :image-url="fav.imageUrl"
        :to="{ path: '/anime', query: { url: fav.url, source: fav.source || 'french-manga' } }"
        :subtitle="fav.source || 'french-manga'"
        :favorite="true"
        :auto-download="fav.autoDownload"
        :anime-url="fav.url"
        :anime-source="fav.source || 'french-manga'"
      >
        <template #footer>
          <div style="width: 100%">
            <div
              style="display: flex; justify-content: space-between; align-items: center; gap: 8px"
            >
              <label
                class="native-switch"
                style="font-size: 12px; color: var(--muted); white-space: nowrap"
              >
                <input type="checkbox" :checked="fav.autoDownload" @change="toggleAuto(fav)" />
                <span class="native-switch-track" aria-hidden="true"></span>
                <span>Auto-DL</span>
              </label>

              <button
                class="icon-button"
                style="width: 34px; height: 34px"
                :title="$t('ui.remove_from_library')"
                :aria-label="$t('ui.remove_from_library_2', { p0: fav.title })"
                @click="removeFav(fav)"
              >
                <X :size="15" aria-hidden="true" />
              </button>
            </div>
            <AutoDownloadPreferences v-if="fav.autoDownload" :favorite="fav" />
          </div>
        </template>
      </PosterCard>
    </div>
    <ConfirmDialog
      :open="clearDialogOpen"
      :title="$t('ui.clear_the_library')"
      :confirm-label="$t('ui.clear_3')"
      :busy="clearing"
      danger
      @cancel="clearDialogOpen = false"
      @confirm="clearAll"
      ><p>
        {{ $t('ui.series_will_be_removed_from_your_library_downloa') }}
      </p></ConfirmDialog
    >
  </div>
</template>

<script setup lang="ts">
import { X } from 'lucide-vue-next'
import { tx } from '@/utils/locale'
import { useStartupStore } from '@/stores/startup'
const startup = useStartupStore()
import { ref, computed, onMounted, onActivated } from 'vue'
import { useLibraryStore } from '@/stores/library'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import AutoDownloadPreferences from '@/components/AutoDownloadPreferences.vue'
import PosterCard from '@/components/PosterCard.vue'
import { useNotifications } from '@/stores/notifications'
import { usePullToRefresh } from '@/utils/pullRefresh'
import type { FavoriteItem } from '@/types'

defineOptions({ name: 'LibraryView' })
const libraryStore = useLibraryStore(),
  notifications = useNotifications()
const clearDialogOpen = ref(false),
  clearing = ref(false)
let firstActivation = true
onActivated(() => {
  if (firstActivation) firstActivation = false
  else void libraryStore.fetchFavorites()
})

onMounted(() => {
  libraryStore.fetchFavorites()
})
usePullToRefresh(() => libraryStore.fetchFavorites())

const favorites = computed<FavoriteItem[]>(() => {
  return libraryStore.favorites
})

const query = ref('')

// Fold both sides so "soma" finds "Sōma" and "pokemon" finds "Pokémon": the
// filter must never make an accented title unreachable from a plain keyboard.
function foldTitle(value: string) {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

const visibleFavorites = computed<FavoriteItem[]>(() => {
  const needle = foldTitle(query.value.trim())
  if (!needle) return favorites.value
  return favorites.value.filter((fav) => foldTitle(fav.title).includes(needle))
})

const autoDownloadCount = computed(() => {
  return favorites.value.filter((f) => f.autoDownload).length
})

const distinctSourcesCount = computed(() => {
  const s = new Set(favorites.value.map((f) => f.source))
  return s.size
})

function toggleAuto(fav: FavoriteItem) {
  void libraryStore.toggleAutoDownload(fav.url, fav.autoDownload).catch(() => {})
}

function removeFav(fav: FavoriteItem) {
  void libraryStore
    .toggleFavorite({
      url: fav.url,
      title: fav.title,
      imageUrl: fav.imageUrl,
      source: fav.source,
    })
    .catch((error) =>
      notifications.notify(error.message || 'Impossible de retirer cette série.', 'error'),
    )
}

async function clearAll() {
  clearing.value = true
  try {
    await libraryStore.clearAllFavorites()
    clearDialogOpen.value = false
  } catch (error) {
    notifications.notify(
      error instanceof Error ? error.message : 'Impossible de vider la bibliothèque.',
      'error',
    )
  } finally {
    clearing.value = false
  }
}
</script>

<style scoped>
.library-container {
  display: flex;
  flex-direction: column;
}

.library-filter {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}

.library-filter-input {
  flex: 1;
  max-width: 420px;
  padding: 10px 14px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  color: var(--text);
}

.library-filter-input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.library-filter-clear {
  width: 32px;
  height: 32px;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  color: var(--muted);
  text-align: center;
}
</style>
