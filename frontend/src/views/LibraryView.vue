<template>
  <div class="library-container">
    <!-- Anikku Clean Topbar -->
    <header class="anikku-lib-header">
      <div v-if="!searchOpen" class="anikku-lib-title-wrap">
        <h1 class="anikku-lib-title">{{ $t('ui.library_title') }}</h1>
        <span v-if="favorites.length" class="anikku-lib-count">{{ tx(favorites.length) }}</span>
      </div>

      <div v-else class="anikku-lib-search-inline">
        <label class="sr-only" for="library-filter-input">{{
          $t('ui.filter_library_titles')
        }}</label>
        <input
          id="library-filter-input"
          ref="searchInputEl"
          v-model="query"
          type="search"
          class="anikku-lib-search-field"
          :placeholder="$t('ui.filter_by_title')"
          :aria-label="$t('ui.filter_library_titles')"
        />
        <button
          type="button"
          class="anikku-lib-icon-btn"
          :title="$t('ui.clear_filter')"
          :aria-label="$t('ui.clear_filter')"
          @click="closeSearch"
        >
          <X :size="18" aria-hidden="true" />
        </button>
      </div>

      <div class="anikku-lib-actions">
        <button
          v-if="!searchOpen"
          type="button"
          class="anikku-lib-icon-btn"
          :class="{ active: Boolean(query) }"
          :title="$t('ui.filter_library_titles')"
          :aria-label="$t('ui.filter_library_titles')"
          data-testid="library-search-toggle"
          @click="openSearch"
        >
          <Search :size="20" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="anikku-lib-icon-btn"
          :class="{ active: hasActiveLibraryFilters }"
          :title="$t('ui.filter')"
          :aria-label="$t('ui.filter')"
          data-testid="library-filter-sheet-btn"
          @click="isFilterSheetOpen = true"
        >
          <ListFilter :size="20" aria-hidden="true" />
        </button>

        <div ref="overflowWrapRef" class="anikku-lib-overflow-wrap">
          <button
            type="button"
            class="anikku-lib-icon-btn"
            :title="$t('ui.more_options')"
            :aria-label="$t('ui.more_options')"
            :aria-expanded="overflowOpen"
            aria-haspopup="menu"
            data-testid="library-overflow-btn"
            @click="overflowOpen = !overflowOpen"
          >
            <MoreVertical :size="20" aria-hidden="true" />
          </button>
          <div
            v-if="overflowOpen"
            class="anikku-lib-menu"
            role="menu"
            data-testid="library-overflow-menu"
          >
            <button
              type="button"
              class="anikku-lib-menu-item"
              role="menuitem"
              @click="onRefreshLibrary"
            >
              <span>{{ $t('ui.refresh') }}</span>
            </button>
            <button
              v-if="canImportLocalFolder"
              type="button"
              class="anikku-lib-menu-item"
              role="menuitem"
              data-testid="library-import-folder-btn"
              :disabled="importingFolder"
              @click="onImportLocalFolder"
            >
              <FolderPlus :size="16" aria-hidden="true" />
              <span>{{ $t('ui.library_import_local_folder') }}</span>
            </button>
            <button
              v-if="favorites.length"
              type="button"
              class="anikku-lib-menu-item danger"
              role="menuitem"
              @click="openClearLibraryDialog"
            >
              <span>{{ $t('ui.clear_library') }}</span>
            </button>
          </div>
        </div>
      </div>
    </header>

    <p v-if="libraryStore.isOffline && favorites.length" role="status" class="lib-offline-banner">
      {{ $t('ui.offline_saved_locally') }}
    </p>
    <p v-if="libraryStore.favoritesError" role="alert" class="lib-alert">
      {{ tx(libraryStore.favoritesError) }}
    </p>
    <p v-if="libraryStore.isLoading && !favorites.length" role="status" class="lib-status">
      {{ $t('ui.loading_library') }}
    </p>

    <!-- Empty Library -->
    <div
      v-if="!libraryStore.isLoading && !libraryStore.favoritesError && favorites.length === 0"
      class="empty-state"
    >
      <h3>{{ $t('ui.no_anime_in_your_library') }}</h3>
      <p>{{ $t('ui.browse_releases_or_search_to_add_favorite_series') }}</p>
      <router-link to="/home" class="btn btn-primary" style="margin-top: 14px">{{
        $t('ui.discover_anime')
      }}</router-link>
      <button
        type="button"
        class="btn btn-secondary"
        style="margin-top: 10px"
        @click="startup.screen = 'theme'"
      >
        {{ $t('ui.getting_started_guide') }}
      </button>
    </div>

    <!-- No Match for Filter -->
    <div v-else-if="visibleFavorites.length === 0" class="empty-state" role="status">
      <h3>{{ $t('ui.no_series_matches_your_filter') }}</h3>
      <p>{{ $t('ui.the_library_is_unchanged_only_the_display_is_fil') }}</p>
      <button
        type="button"
        class="btn btn-secondary"
        style="margin-top: 14px"
        @click="clearAllFilters"
      >
        {{ $t('ui.clear_filter') }}
      </button>
    </div>

    <!-- Grouped or Flat Library Display -->
    <div v-else class="lib-groups animate-fade-in">
      <section v-for="group in groupedFavorites" :key="group.key" class="lib-group-section">
        <div v-if="group.label" class="lib-group-head">
          <h2>{{ tx(group.label) }}</h2>
          <span>{{ tx(group.items.length) }}</span>
        </div>

        <!-- List Mode -->
        <div v-if="displayMode === 'list'" class="lib-list">
          <article
            v-for="fav in group.items"
            :key="fav.url"
            class="anime-card lib-list-row"
            @pointerdown="onCardPointerDown($event, fav)"
            @pointermove="onCardPointerMove"
            @pointerup="cancelCardHold"
            @pointercancel="cancelCardHold"
            @pointerleave="cancelCardHold"
            @contextmenu="onCardContextMenu"
          >
            <router-link
              :to="{
                path: '/anime',
                query: { url: fav.url, source: fav.source || '' },
              }"
              class="lib-list-link"
              @click="onCardLinkClick"
            >
              <div class="lib-list-cover">
                <img
                  v-if="fav.imageUrl && !brokenCovers.has(fav.url)"
                  :src="proxyImageUrl(fav.imageUrl)"
                  :alt="tx(fav.title)"
                  loading="lazy"
                  @error="brokenCovers.add(fav.url)"
                />
                <GenericCoverArtwork v-else :title="fav.title" compact />
              </div>
              <div class="lib-list-info">
                <h3 class="lib-list-title">{{ tx(fav.title) }}</h3>
                <div class="lib-list-meta">
                  <span v-if="showLangBadge">{{ sourceLangInfo(fav.source).flag }}</span>
                  <span v-if="showSourceBadge">{{ tx(sourceDisplayName(fav.source)) }}</span>
                  <span
                    v-if="showDownloadedBadge && downloadedCountFor(fav) > 0"
                    class="lib-inline-pill dl"
                  >
                    {{ tx(downloadedCountFor(fav)) }}
                  </span>
                  <span
                    v-if="showUnwatchedBadge && unwatchedCountFor(fav) > 0"
                    class="lib-inline-pill"
                  >
                    {{ tx(unwatchedCountFor(fav)) }}
                  </span>
                </div>
              </div>
            </router-link>

            <div class="lib-list-controls" @click.stop>
              <label
                v-if="fav.source !== 'local'"
                class="native-switch lib-mini-switch"
                :title="$t('ui.auto_download')"
              >
                <input type="checkbox" :checked="fav.autoDownload" @change="toggleAuto(fav)" />
                <span class="native-switch-track" aria-hidden="true"></span>
              </label>
              <button
                type="button"
                class="anikku-lib-icon-btn lib-remove-btn"
                :title="$t('ui.remove_from_library')"
                :aria-label="$t('ui.remove_from_library_2', { p0: fav.title })"
                @click="removeFav(fav)"
              >
                <X :size="16" aria-hidden="true" />
              </button>
            </div>
          </article>
        </div>

        <!-- Grid Modes: Compact / Comfortable / Cover Only -->
        <div
          v-else
          class="lib-grid"
          :class="[`mode-${displayMode}`, itemsPerRow > 0 ? 'has-fixed-cols' : '']"
          :style="itemsPerRow > 0 ? { '--lib-cols': String(itemsPerRow) } : undefined"
        >
          <article
            v-for="fav in group.items"
            :key="fav.url"
            class="anime-card lib-card"
            :class="`lib-card-${displayMode}`"
            @pointerdown="onCardPointerDown($event, fav)"
            @pointermove="onCardPointerMove"
            @pointerup="cancelCardHold"
            @pointercancel="cancelCardHold"
            @pointerleave="cancelCardHold"
            @contextmenu="onCardContextMenu"
          >
            <router-link
              :to="{
                path: '/anime',
                query: { url: fav.url, source: fav.source || '' },
              }"
              class="lib-card-link"
              @click="onCardLinkClick"
            >
              <div class="lib-card-media">
                <img
                  v-if="fav.imageUrl && !brokenCovers.has(fav.url)"
                  :src="proxyImageUrl(fav.imageUrl)"
                  :alt="tx(fav.title)"
                  loading="lazy"
                  decoding="async"
                  @error="brokenCovers.add(fav.url)"
                />
                <GenericCoverArtwork v-else :title="fav.title" />

                <!-- Top-left numeric badges (Downloaded / Unwatched) -->
                <div
                  v-if="
                    (showDownloadedBadge && downloadedCountFor(fav) > 0) ||
                    (showUnwatchedBadge && unwatchedCountFor(fav) > 0)
                  "
                  class="lib-badges-tl"
                >
                  <span
                    v-if="showDownloadedBadge && downloadedCountFor(fav) > 0"
                    class="lib-badge-pill is-dl"
                    :title="$t('ui.downloaded_episodes_badge')"
                  >
                    {{ tx(downloadedCountFor(fav)) }}
                  </span>
                  <span
                    v-if="showUnwatchedBadge && unwatchedCountFor(fav) > 0"
                    class="lib-badge-pill is-unwatched"
                    :title="$t('ui.unwatched_episodes_badge')"
                  >
                    {{ tx(unwatchedCountFor(fav)) }}
                  </span>
                </div>

                <!-- Top-right Language & Source badges (Anikku style) -->
                <div v-if="showLangBadge || showSourceBadge" class="lib-badges-tr">
                  <span
                    v-if="showLangBadge"
                    class="lib-flag-pill"
                    :title="sourceLangInfo(fav.source).label"
                  >
                    {{ sourceLangInfo(fav.source).flag }}
                  </span>
                  <span
                    v-if="showSourceBadge"
                    class="lib-source-pill"
                    :title="sourceDisplayName(fav.source)"
                  >
                    {{ sourceShortTag(fav.source) }}
                  </span>
                </div>

                <!-- Compact Grid Overlay Title -->
                <div v-if="displayMode === 'compact'" class="lib-compact-scrim">
                  <h3 class="lib-compact-title" :title="tx(fav.title)">{{ tx(fav.title) }}</h3>
                </div>
              </div>

              <!-- Comfortable Grid Below-Cover Title -->
              <div v-if="displayMode === 'comfortable'" class="lib-comfortable-body">
                <h3 class="lib-comfortable-title" :title="tx(fav.title)">{{ tx(fav.title) }}</h3>
              </div>
            </router-link>

            <!-- Comfortable Grid Compact Controls -->
            <div v-if="displayMode === 'comfortable'" class="lib-comfortable-footer" @click.stop>
              <label v-if="fav.source !== 'local'" class="native-switch lib-mini-switch">
                <input type="checkbox" :checked="fav.autoDownload" @change="toggleAuto(fav)" />
                <span class="native-switch-track" aria-hidden="true"></span>
                <span>Auto-DL</span>
              </label>
              <button
                type="button"
                class="anikku-lib-icon-btn lib-remove-btn"
                :title="$t('ui.remove_from_library')"
                :aria-label="$t('ui.remove_from_library_2', { p0: fav.title })"
                @click="removeFav(fav)"
              >
                <X :size="15" aria-hidden="true" />
              </button>
              <AutoDownloadPreferences
                v-if="fav.source !== 'local' && fav.autoDownload"
                :favorite="fav"
              />
            </div>
          </article>
        </div>
      </section>
    </div>

    <!-- Anikku 4-Tab Library Filter / Sort / Display / Group Bottom Sheet -->
    <Teleport to="body">
      <div
        v-if="isFilterSheetOpen"
        class="anikku-sheet-backdrop"
        role="dialog"
        aria-modal="true"
        :aria-label="$t('ui.filter')"
        @click.self="isFilterSheetOpen = false"
      >
        <div
          class="anikku-sheet"
          :style="sheetSwipe.swipeStyle.value"
          @touchstart.passive="sheetSwipe.onTouchStart"
          @touchmove.passive="sheetSwipe.onTouchMove"
          @touchend="sheetSwipe.onTouchEnd"
          @touchcancel="sheetSwipe.onTouchCancel"
        >
          <div class="anikku-sheet-handle" aria-hidden="true"></div>
          <div class="anikku-sheet-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: sheetTab === 'filter' }"
              :aria-selected="sheetTab === 'filter'"
              @click="sheetTab = 'filter'"
            >
              {{ $t('ui.filter') }}
            </button>
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: sheetTab === 'sort' }"
              :aria-selected="sheetTab === 'sort'"
              @click="sheetTab = 'sort'"
            >
              {{ $t('ui.sort') }}
            </button>
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: sheetTab === 'display' }"
              :aria-selected="sheetTab === 'display'"
              @click="sheetTab = 'display'"
            >
              {{ $t('ui.display') }}
            </button>
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: sheetTab === 'group' }"
              :aria-selected="sheetTab === 'group'"
              @click="sheetTab = 'group'"
            >
              {{ $t('ui.group') }}
            </button>
          </div>

          <div class="anikku-sheet-body">
            <!-- Tab 1: Filtre -->
            <div v-if="sheetTab === 'filter'" class="anikku-sheet-list">
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterDownloaded" />
                <span>{{ $t('ui.downloaded') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterUnwatched" />
                <span>{{ $t('ui.unwatched') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterStarted" />
                <span>{{ $t('ui.started') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterAutoDownload" />
                <span>{{ $t('ui.auto_download') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterNsfw" />
                <span>{{ $t('ui.filter_nsfw_18') }}</span>
              </label>
            </div>

            <!-- Tab 2: Trier -->
            <div v-else-if="sheetTab === 'sort'" class="anikku-sheet-list">
              <button
                v-for="opt in sortOptions"
                :key="opt.id"
                type="button"
                class="anikku-sheet-sort-row"
                :class="{ active: sortBy === opt.id }"
                @click="selectSort(opt.id)"
              >
                <span class="anikku-sort-arrow">
                  <template v-if="sortBy === opt.id">
                    <ArrowDown v-if="sortDir === 'desc'" :size="18" aria-hidden="true" />
                    <ArrowUp v-else :size="18" aria-hidden="true" />
                  </template>
                </span>
                <span>{{ $t(opt.labelKey) }}</span>
              </button>
            </div>

            <!-- Tab 3: Affichage -->
            <div v-else-if="sheetTab === 'display'" class="anikku-sheet-display">
              <div class="anikku-sheet-section-label">{{ $t('ui.display_mode') }}</div>
              <div class="anikku-display-chips">
                <button
                  type="button"
                  class="anikku-mode-chip"
                  :class="{ active: displayMode === 'compact' }"
                  @click="displayMode = 'compact'"
                >
                  {{ $t('ui.compact_grid') }}
                </button>
                <button
                  type="button"
                  class="anikku-mode-chip"
                  :class="{ active: displayMode === 'comfortable' }"
                  @click="displayMode = 'comfortable'"
                >
                  {{ $t('ui.comfortable_grid') }}
                </button>
                <button
                  type="button"
                  class="anikku-mode-chip"
                  :class="{ active: displayMode === 'list' }"
                  @click="displayMode = 'list'"
                >
                  {{ $t('ui.list_view') }}
                </button>
                <button
                  type="button"
                  class="anikku-mode-chip"
                  :class="{ active: displayMode === 'cover' }"
                  @click="displayMode = 'cover'"
                >
                  {{ $t('ui.cover_only_grid') }}
                </button>
              </div>

              <div class="anikku-slider-head">
                <span class="anikku-sheet-section-label">{{ $t('ui.items_per_row') }}</span>
                <span class="anikku-slider-pill">{{
                  itemsPerRow === 0 ? 'Auto' : tx(itemsPerRow)
                }}</span>
              </div>
              <input
                v-model.number="sliderIndex"
                type="range"
                min="0"
                max="5"
                step="1"
                class="anikku-range-slider"
                :aria-label="$t('ui.items_per_row')"
              />

              <div class="anikku-sheet-section-label" style="margin-top: 14px">
                {{ $t('ui.overlay_badges') }}
              </div>
              <div class="anikku-sheet-list">
                <label class="anikku-sheet-check-row">
                  <input type="checkbox" v-model="showDownloadedBadge" />
                  <span>{{ $t('ui.downloaded_episodes_badge') }}</span>
                </label>
                <label class="anikku-sheet-check-row">
                  <input type="checkbox" v-model="showUnwatchedBadge" />
                  <span>{{ $t('ui.unwatched_episodes_badge') }}</span>
                </label>
                <label class="anikku-sheet-check-row">
                  <input type="checkbox" v-model="showSourceBadge" />
                  <span>{{ $t('ui.source_badge') }}</span>
                </label>
                <label class="anikku-sheet-check-row">
                  <input type="checkbox" v-model="showLangBadge" />
                  <span>{{ $t('ui.language_badge') }}</span>
                </label>
              </div>
            </div>

            <!-- Tab 4: Groupe -->
            <div v-else class="anikku-sheet-list">
              <button
                type="button"
                class="anikku-sheet-group-row"
                :class="{ active: groupBy === 'none' }"
                @click="groupBy = 'none'"
              >
                <LayoutGrid :size="18" aria-hidden="true" />
                <span>{{ $t('ui.group_none') }}</span>
              </button>
              <button
                type="button"
                class="anikku-sheet-group-row"
                :class="{ active: groupBy === 'source' }"
                @click="groupBy = 'source'"
              >
                <Compass :size="18" aria-hidden="true" />
                <span>{{ $t('ui.sources') }}</span>
              </button>
              <button
                type="button"
                class="anikku-sheet-group-row"
                :class="{ active: groupBy === 'status' }"
                @click="groupBy = 'status'"
              >
                <Clock :size="18" aria-hidden="true" />
                <span>{{ $t('ui.status_label') }}</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </Teleport>

    <ConfirmDialog
      :open="clearDialogOpen"
      :title="$t('ui.clear_the_library')"
      :confirm-label="$t('ui.clear_3')"
      :busy="clearing"
      danger
      @cancel="clearDialogOpen = false"
      @confirm="clearAll"
    >
      <p>{{ $t('ui.series_will_be_removed_from_your_library_downloa') }}</p>
    </ConfirmDialog>

    <LocalFolderImportModal
      :open="importModalOpen"
      @close="importModalOpen = false"
      @imported="onFolderImportedFromModal"
    />
  </div>
</template>

<script setup lang="ts">
import {
  ArrowDown,
  ArrowUp,
  Clock,
  Compass,
  FolderPlus,
  LayoutGrid,
  ListFilter,
  MoreVertical,
  Search,
  X,
} from 'lucide-vue-next'
import { computed, nextTick, onActivated, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { api } from '@/api/client'
import { tx } from '@/utils/locale'
import { proxyImageUrl } from '@/utils/media'
import { getLanguageInfo } from '@/utils/languages'
import { hasNativeLocalFolderPicker, pickNativeLocalFolder } from '@/utils/platform'
import { useStartupStore } from '@/stores/startup'
import { useLibraryStore } from '@/stores/library'
import { useDownloadStore } from '@/stores/downloads'
import { useNotifications } from '@/stores/notifications'
import { useLongPressLibraryStore } from '@/stores/longPressLibrary'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import AutoDownloadPreferences from '@/components/AutoDownloadPreferences.vue'
import GenericCoverArtwork from '@/components/GenericCoverArtwork.vue'
import LocalFolderImportModal from '@/components/LocalFolderImportModal.vue'
import { usePullToRefresh } from '@/utils/pullRefresh'
import { useSwipeDismiss } from '@/utils/swipeDismiss'
import { useClickOutside, useEscapeKey } from '@/utils/clickOutside'
import type { FavoriteItem } from '@/types'

defineOptions({ name: 'LibraryView' })

const { t: tUi } = useI18n()
const router = useRouter()
const startup = useStartupStore()
const libraryStore = useLibraryStore()
const downloadStore = useDownloadStore()
const notifications = useNotifications()
const longPressStore = useLongPressLibraryStore()

const clearDialogOpen = ref(false)
const clearing = ref(false)
const overflowOpen = ref(false)
const overflowWrapRef = ref<HTMLElement | null>(null)
const importModalOpen = ref(false)
const importingFolder = ref(false)
const localFoldersEditable = ref(false)
const nativePickerAvailable = ref(hasNativeLocalFolderPicker())
const canImportLocalFolder = computed(
  () => nativePickerAvailable.value || localFoldersEditable.value,
)
let enrichPollTimer: ReturnType<typeof setInterval> | null = null
let enrichAutoTriggered = false
let lastEnrichProcessed = 0
const searchOpen = ref(false)
const searchInputEl = ref<HTMLInputElement | null>(null)
const isFilterSheetOpen = ref(false)
const sheetTab = ref<'filter' | 'sort' | 'display' | 'group'>('filter')
useClickOutside(overflowWrapRef, overflowOpen, () => {
  overflowOpen.value = false
})
useEscapeKey(isFilterSheetOpen, () => {
  isFilterSheetOpen.value = false
})
const brokenCovers = reactive(new Set<string>())
const query = ref('')

function readPref(key: string, fallback: string): string {
  try {
    return globalThis.localStorage?.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}
function writePref(key: string, value: string): void {
  try {
    globalThis.localStorage?.setItem(key, value)
  } catch {
    /* ignore */
  }
}

// Filters
const filterDownloaded = ref(false)
const filterUnwatched = ref(false)
const filterStarted = ref(false)
const filterAutoDownload = ref(false)
const filterNsfw = ref(false)

// Sort
type SortKey = 'alpha' | 'episodes' | 'lastWatched' | 'unwatched' | 'dateAdded'
const sortOptions: { id: SortKey; labelKey: string }[] = [
  { id: 'alpha', labelKey: 'ui.sort_alphabetically' },
  { id: 'episodes', labelKey: 'ui.sort_episode_count' },
  { id: 'lastWatched', labelKey: 'ui.sort_last_watched' },
  { id: 'unwatched', labelKey: 'ui.sort_unwatched_count' },
  { id: 'dateAdded', labelKey: 'ui.sort_date_added' },
]
const savedSort = readPref('animelab_lib_sort', 'alpha') as SortKey
const sortBy = ref<SortKey>(
  ['alpha', 'episodes', 'lastWatched', 'unwatched', 'dateAdded'].includes(savedSort)
    ? savedSort
    : 'alpha',
)
const sortDir = ref<'asc' | 'desc'>(
  readPref('animelab_lib_sort_dir', 'asc') === 'desc' ? 'desc' : 'asc',
)

// Display
type DisplayMode = 'compact' | 'comfortable' | 'list' | 'cover'
const savedMode = readPref('animelab_lib_display_mode', 'compact') as DisplayMode
const displayMode = ref<DisplayMode>(
  ['compact', 'comfortable', 'list', 'cover'].includes(savedMode) ? savedMode : 'compact',
)
const ROW_STEPS = [0, 2, 3, 4, 5, 6]
const savedStep = Number(readPref('animelab_lib_cols_step', '0'))
const sliderIndex = ref(
  Number.isInteger(savedStep) && savedStep >= 0 && savedStep < ROW_STEPS.length ? savedStep : 0,
)
const itemsPerRow = computed(() => ROW_STEPS[sliderIndex.value] ?? 0)

const showDownloadedBadge = ref(readPref('animelab_lib_badge_dl', '1') !== '0')
const showUnwatchedBadge = ref(readPref('animelab_lib_badge_unwatched', '1') !== '0')
const showSourceBadge = ref(readPref('animelab_lib_badge_source', '1') !== '0')
const showLangBadge = ref(readPref('animelab_lib_badge_lang', '1') !== '0')

// Group
type GroupMode = 'none' | 'source' | 'status'
const savedGroup = readPref('animelab_lib_group', 'none') as GroupMode
const groupBy = ref<GroupMode>(
  ['none', 'source', 'status'].includes(savedGroup) ? savedGroup : 'none',
)

watch(sortBy, (v) => writePref('animelab_lib_sort', v))
watch(sortDir, (v) => writePref('animelab_lib_sort_dir', v))
watch(displayMode, (v) => writePref('animelab_lib_display_mode', v))
watch(sliderIndex, (v) => writePref('animelab_lib_cols_step', String(v)))
watch(showDownloadedBadge, (v) => writePref('animelab_lib_badge_dl', v ? '1' : '0'))
watch(showUnwatchedBadge, (v) => writePref('animelab_lib_badge_unwatched', v ? '1' : '0'))
watch(showSourceBadge, (v) => writePref('animelab_lib_badge_source', v ? '1' : '0'))
watch(showLangBadge, (v) => writePref('animelab_lib_badge_lang', v ? '1' : '0'))
watch(groupBy, (v) => writePref('animelab_lib_group', v))

const hasActiveLibraryFilters = computed(
  () =>
    filterDownloaded.value ||
    filterUnwatched.value ||
    filterStarted.value ||
    filterAutoDownload.value ||
    filterNsfw.value ||
    groupBy.value !== 'none',
)

function selectSort(key: SortKey) {
  if (sortBy.value === key) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortBy.value = key
    sortDir.value = key === 'alpha' ? 'asc' : 'desc'
  }
}

function openSearch() {
  searchOpen.value = true
  void nextTick(() => searchInputEl.value?.focus())
}

function closeSearch() {
  query.value = ''
  searchOpen.value = false
}

function clearAllFilters() {
  query.value = ''
  filterDownloaded.value = false
  filterUnwatched.value = false
  filterStarted.value = false
  filterAutoDownload.value = false
  filterNsfw.value = false
}

function stopEnrichPolling() {
  if (enrichPollTimer) {
    clearInterval(enrichPollTimer)
    enrichPollTimer = null
  }
}

function startEnrichPolling() {
  stopEnrichPolling()
  let ticks = 0
  enrichPollTimer = setInterval(() => {
    ticks += 1
    if (ticks > 36) {
      stopEnrichPolling()
      return
    }
    void api
      .getLocalMetadataEnrichmentStatus()
      .then((st) => {
        const processed = Number(st.processed || 0)
        if (
          processed > lastEnrichProcessed &&
          (processed - lastEnrichProcessed >= 3 || !st.running)
        ) {
          lastEnrichProcessed = processed
          brokenCovers.clear()
          void libraryStore.fetchFavorites()
        }
        if (!st.running) {
          stopEnrichPolling()
        }
      })
      .catch(() => {
        stopEnrichPolling()
      })
  }, 2500)
}

async function maybeTriggerLocalMetadataEnrichment(force = false) {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return
  const hasLocalSeries = libraryStore.favorites.some((f) => f.source === 'local')
  if (!force && !hasLocalSeries) return
  try {
    const res = await api.triggerLocalMetadataEnrichment({ force })
    if (res.started || res.status?.running) {
      lastEnrichProcessed = Number(res.status?.processed || 0)
      startEnrichPolling()
    }
  } catch {
    /* ignore optional background enrichment error */
  }
}

async function onRefreshLibrary() {
  overflowOpen.value = false
  brokenCovers.clear()
  await libraryStore.fetchFavorites()
  void maybeTriggerLocalMetadataEnrichment(false)
}

async function onImportLocalFolder() {
  overflowOpen.value = false
  if (importingFolder.value) return
  nativePickerAvailable.value = hasNativeLocalFolderPicker()
  if (nativePickerAvailable.value) {
    importingFolder.value = true
    try {
      const selectedPath = await pickNativeLocalFolder()
      if (!selectedPath) return
      const res = await api.addLocalWatchFolder(selectedPath)
      brokenCovers.clear()
      await libraryStore.fetchFavorites().catch(() => {})
      notifications.notify(
        tUi('ui.local_folders_scan_done', {
          series: res.scan.seriesCount,
          episodes: res.scan.episodeCount,
        }),
        'success',
      )
      startEnrichPolling()
    } catch (err) {
      notifications.notify(
        err instanceof Error ? err.message : tUi('ui.local_folders_add'),
        'error',
      )
    } finally {
      importingFolder.value = false
    }
    return
  }

  if (localFoldersEditable.value) {
    importModalOpen.value = true
    return
  }
  void router.push('/settings')
}

async function onFolderImportedFromModal(result: {
  seriesCount: number
  episodeCount: number
  path: string
}) {
  brokenCovers.clear()
  await libraryStore.fetchFavorites().catch(() => {})
  notifications.notify(
    tUi('ui.local_folders_scan_done', {
      series: result.seriesCount,
      episodes: result.episodeCount,
    }),
    'success',
  )
  startEnrichPolling()
}

function openClearLibraryDialog() {
  overflowOpen.value = false
  clearDialogOpen.value = true
}

function onPyWebViewReady() {
  nativePickerAvailable.value = hasNativeLocalFolderPicker()
}

let firstActivation = true
onActivated(() => {
  if (firstActivation) firstActivation = false
  else void libraryStore.fetchFavorites()
})

onMounted(() => {
  nativePickerAvailable.value = hasNativeLocalFolderPicker()
  window.addEventListener('pywebviewready', onPyWebViewReady)
  void api
    .getLocalWatchFolders()
    .then((res) => {
      localFoldersEditable.value = Boolean(res.editable)
    })
    .catch(() => {})
  void libraryStore.fetchFavorites().then(() => {
    if (!enrichAutoTriggered) {
      enrichAutoTriggered = true
      void maybeTriggerLocalMetadataEnrichment(false)
    }
  })
})

onUnmounted(() => {
  window.removeEventListener('pywebviewready', onPyWebViewReady)
  stopEnrichPolling()
})
usePullToRefresh(() => libraryStore.fetchFavorites())

const favorites = computed<FavoriteItem[]>(() => libraryStore.favorites)

// Completed downloads per anime URL/title (zero extra API calls)
const downloadedCountMap = computed(() => {
  const byUrl = new Map<string, number>()
  const byTitle = new Map<string, number>()
  for (const task of downloadStore.tasks || []) {
    const st = String(task.rawStatus || task.status || '').toUpperCase()
    if (st !== 'COMPLETED') continue
    if (task.animeUrl) {
      const key = task.animeUrl.trim().replace(/\/+$/, '')
      byUrl.set(key, (byUrl.get(key) || 0) + 1)
    }
    if (task.animeName) {
      const tkey = task.animeName.trim().toLowerCase()
      byTitle.set(tkey, (byTitle.get(tkey) || 0) + 1)
    }
  }
  return { byUrl, byTitle }
})

const historyByUrl = computed(() => {
  const map = new Map<string, number>()
  for (const h of libraryStore.history || []) {
    const key = (h.animeUrl || '').trim().replace(/\/+$/, '')
    if (!key) continue
    const ts = Date.parse(h.updatedAt || h.createdAt || '') || 0
    const prev = map.get(key) || 0
    if (ts >= prev) map.set(key, ts || 1)
  }
  return map
})

function downloadedCountFor(fav: FavoriteItem): number {
  const key = fav.url.trim().replace(/\/+$/, '')
  return (
    downloadedCountMap.value.byUrl.get(key) ??
    downloadedCountMap.value.byTitle.get(fav.title.trim().toLowerCase()) ??
    0
  )
}

function unwatchedCountFor(fav: FavoriteItem): number {
  return Number(fav.newEpisodesCount || 0)
}

function lastWatchedTs(fav: FavoriteItem): number {
  const key = fav.url.trim().replace(/\/+$/, '')
  return historyByUrl.value.get(key) || 0
}

function inferSourceLang(source?: string | null): string {
  const raw = (source || '').trim().toLowerCase()
  const pkgMatch = raw.match(/animeextension\.([a-z]{2}(?:-[a-z0-9]+)?|all)\./)
  if (pkgMatch?.[1]) return pkgMatch[1]
  if (raw.includes('french')) return 'fr'
  return 'all'
}

function sourceLangInfo(source?: string | null) {
  return getLanguageInfo(inferSourceLang(source))
}

function sourceDisplayName(source?: string | null): string {
  const raw = (source || '').trim()
  const parts = raw.split('.')
  if (parts.length >= 4 && raw.includes('animeextension')) {
    const slug = parts[parts.length - 1] || raw
    return slug.charAt(0).toUpperCase() + slug.slice(1)
  }
  return raw || '—'
}

function sourceShortTag(source?: string | null): string {
  const name = sourceDisplayName(source)
  return name.slice(0, 3).toUpperCase()
}

function isLikelyNsfw(fav: FavoriteItem): boolean {
  const raw = `${fav.source || ''} ${fav.title || ''}`.toLowerCase()
  return raw.includes('18+') || raw.includes('nsfw') || raw.includes('adult')
}

function foldTitle(value: string) {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

const visibleFavorites = computed<FavoriteItem[]>(() => {
  const needle = foldTitle(query.value.trim())
  const list = favorites.value.filter((fav) => {
    if (needle && !foldTitle(fav.title).includes(needle)) return false
    if (filterDownloaded.value && downloadedCountFor(fav) === 0) return false
    if (filterUnwatched.value && unwatchedCountFor(fav) === 0) return false
    if (filterStarted.value && lastWatchedTs(fav) === 0) return false
    if (filterAutoDownload.value && !fav.autoDownload) return false
    if (filterNsfw.value && !isLikelyNsfw(fav)) return false
    return true
  })

  const mul = sortDir.value === 'desc' ? -1 : 1
  return [...list].sort((a, b) => {
    if (sortBy.value === 'episodes') {
      const ea = downloadedCountFor(a) + unwatchedCountFor(a)
      const eb = downloadedCountFor(b) + unwatchedCountFor(b)
      if (ea !== eb) return (ea - eb) * mul
    } else if (sortBy.value === 'lastWatched') {
      const ta = lastWatchedTs(a)
      const tb = lastWatchedTs(b)
      if (ta !== tb) return (ta - tb) * mul
    } else if (sortBy.value === 'unwatched') {
      const ua = unwatchedCountFor(a)
      const ub = unwatchedCountFor(b)
      if (ua !== ub) return (ua - ub) * mul
    } else if (sortBy.value === 'dateAdded') {
      const da = Date.parse(a.createdAt || '') || 0
      const db = Date.parse(b.createdAt || '') || 0
      if (da !== db) return (da - db) * mul
    }
    return a.title.localeCompare(b.title, undefined, { sensitivity: 'base' }) * mul
  })
})

const groupedFavorites = computed(() => {
  if (groupBy.value === 'none') {
    return [{ key: 'all', label: '', items: visibleFavorites.value }]
  }
  const groups = new Map<string, { key: string; label: string; items: FavoriteItem[] }>()
  for (const fav of visibleFavorites.value) {
    let key = 'other'
    let label = ''
    if (groupBy.value === 'source') {
      key = fav.source || 'unknown'
      label = sourceDisplayName(fav.source)
    } else if (groupBy.value === 'status') {
      if (fav.autoDownload) {
        key = 'auto'
        label = tUi('ui.auto_download')
      } else if (downloadedCountFor(fav) > 0) {
        key = 'downloaded'
        label = tUi('ui.downloaded')
      } else {
        key = 'library'
        label = tUi('ui.library_title')
      }
    }
    const bucket = groups.get(key) || { key, label, items: [] }
    bucket.items.push(fav)
    groups.set(key, bucket)
  }
  return [...groups.values()]
})

// Swipe down to dismiss bottom sheet
const sheetSwipe = useSwipeDismiss(() => {
  isFilterSheetOpen.value = false
})

// 0.5s Android Long-press to remove from library
const LONG_PRESS_MS = 500
let holdTimeout: ReturnType<typeof setTimeout> | null = null
let holdStartX = 0
let holdStartY = 0
let suppressNextClick = false

function onCardPointerDown(e: PointerEvent, fav: FavoriteItem) {
  if (!longPressStore.isActiveOnDevice) return
  if (e.button !== 0 && e.pointerType === 'mouse') return
  cancelCardHold()
  holdStartX = e.clientX
  holdStartY = e.clientY
  holdTimeout = setTimeout(() => {
    holdTimeout = null
    suppressNextClick = true
    void longPressStore.handleLongPress({
      url: fav.url,
      title: fav.title,
      imageUrl: fav.imageUrl || '',
      source: fav.source || '',
    })
  }, LONG_PRESS_MS)
}

function onCardPointerMove(e: PointerEvent) {
  if (!holdTimeout) return
  if (Math.hypot(e.clientX - holdStartX, e.clientY - holdStartY) > 10) {
    cancelCardHold()
  }
}

function cancelCardHold() {
  if (holdTimeout) {
    clearTimeout(holdTimeout)
    holdTimeout = null
  }
}

function onCardContextMenu(e: Event) {
  if (longPressStore.isActiveOnDevice) e.preventDefault()
}

function onCardLinkClick(e: MouseEvent) {
  if (suppressNextClick) {
    suppressNextClick = false
    e.preventDefault()
    e.stopPropagation()
  }
}

onUnmounted(() => {
  cancelCardHold()
})

function toggleAuto(fav: FavoriteItem) {
  if (fav.source === 'local') return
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
  width: 100%;
  min-width: 0;
}

.anikku-lib-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 44px;
  margin-bottom: 12px;
}

.anikku-lib-title-wrap {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.anikku-lib-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: var(--text);
  line-height: 1.2;
}

.anikku-lib-count {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}

.anikku-lib-search-inline {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.anikku-lib-search-field {
  flex: 1 1 auto;
  min-width: 0;
  height: 36px;
  padding: 0 12px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--panel);
  color: var(--text);
  font-size: 14px;
}

.anikku-lib-search-field:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.anikku-lib-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.anikku-lib-icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition:
    background 0.15s ease,
    color 0.15s ease;
}

.anikku-lib-icon-btn:hover {
  background: color-mix(in srgb, var(--text) 8%, transparent);
}

.anikku-lib-icon-btn.active {
  color: var(--accent);
}

.anikku-lib-overflow-wrap {
  position: relative;
}

.anikku-lib-menu {
  position: absolute;
  top: calc(100% + 4px);
  right: 0;
  min-width: 256px;
  background: var(--panel-strong, var(--panel));
  border: 1px solid var(--line-strong, var(--line));
  border-radius: 12px;
  box-shadow: var(--shadow);
  padding: 6px;
  z-index: 120;
}

.anikku-lib-menu-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 9px;
  white-space: nowrap;
  border: none;
  background: transparent;
  color: var(--text);
  text-align: left;
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 14px;
  cursor: pointer;
}

.anikku-lib-menu-item:hover {
  background: var(--panel-subtle);
}

.anikku-lib-menu-item.danger {
  color: var(--danger, #f87171);
}

.lib-offline-banner {
  margin: 0 0 10px;
  padding: 7px 12px;
  border-radius: 10px;
  background: color-mix(in srgb, var(--accent) 12%, var(--panel));
  border: 1px solid color-mix(in srgb, var(--accent) 32%, var(--line));
  color: var(--text);
  font-size: 12.5px;
  font-weight: 500;
}

.lib-groups {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.lib-group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  padding: 0 2px;
}

.lib-group-head h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
}

.lib-group-head span {
  font-size: 12.5px;
  color: var(--muted);
}

/* Grid layout */
.lib-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(154px, 1fr));
  gap: 10px;
}

.lib-grid.has-fixed-cols {
  grid-template-columns: repeat(var(--lib-cols, 2), minmax(0, 1fr));
}

@media (max-width: 640px) {
  .lib-grid:not(.has-fixed-cols) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
}

/* Anikku Poster Cards */
.lib-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  border-radius: 10px;
  overflow: hidden;
  background: transparent;
  border: none;
  box-shadow: none;
}

.lib-card-link {
  display: flex;
  flex-direction: column;
  text-decoration: none;
  color: var(--text);
  min-width: 0;
}

.lib-card-media {
  position: relative;
  width: 100%;
  aspect-ratio: 2 / 3;
  border-radius: 10px;
  overflow: hidden;
  background: var(--panel-strong);
}

.lib-card-media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.lib-cover-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  background: var(--panel-subtle);
}

/* Badges top-left & top-right */
.lib-badges-tl {
  position: absolute;
  top: 6px;
  left: 6px;
  display: flex;
  align-items: center;
  border-radius: 6px;
  overflow: hidden;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
}

.lib-badge-pill {
  padding: 2px 6px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.25;
}

.lib-badge-pill.is-unwatched {
  background: var(--accent);
  color: var(--accent-ink, #0b1020);
}

.lib-badge-pill.is-dl {
  background: #10b981;
  color: #06281c;
}

.lib-badges-tr {
  position: absolute;
  top: 6px;
  right: 6px;
  display: inline-flex;
  align-items: center;
  border-radius: 6px;
  overflow: hidden;
  background: rgba(12, 16, 28, 0.78);
  backdrop-filter: blur(4px);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
}

.lib-flag-pill {
  padding: 2px 5px;
  font-size: 12px;
  line-height: 1.1;
}

.lib-source-pill {
  padding: 2px 5px;
  font-size: 10px;
  font-weight: 800;
  color: #f8fafc;
  letter-spacing: 0.03em;
  border-left: 1px solid rgba(255, 255, 255, 0.14);
}

/* Compact mode scrim + overlaid title */
.lib-compact-scrim {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 26px 8px 8px;
  background: linear-gradient(180deg, transparent 0%, rgba(0, 0, 0, 0.84) 100%);
}

.lib-compact-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.25;
  color: #fff;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.7);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* Comfortable mode below-cover body & controls */
.lib-comfortable-body {
  padding: 6px 2px 4px;
}

.lib-comfortable-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.25;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.lib-comfortable-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 2px 2px 4px;
}

.lib-mini-switch {
  font-size: 11.5px;
  color: var(--muted);
}

.lib-remove-btn {
  width: 28px;
  height: 28px;
  color: var(--muted);
}

.lib-comfortable-footer .lib-remove-btn {
  margin-left: auto;
}

/* List mode */
.lib-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.lib-list-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 8px;
  border-radius: 10px;
  background: transparent;
  border: 1px solid transparent;
}

.lib-list-row:hover {
  background: color-mix(in srgb, var(--text) 5%, transparent);
}

.lib-list-link {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  text-decoration: none;
  color: var(--text);
}

.lib-list-cover {
  width: 44px;
  height: 64px;
  border-radius: 7px;
  overflow: hidden;
  flex-shrink: 0;
  background: var(--panel-strong);
}

.lib-list-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.lib-list-info {
  flex: 1 1 0;
  min-width: 0;
}

.lib-list-title {
  margin: 0 0 4px;
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.lib-list-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--muted);
}

.lib-inline-pill {
  padding: 1px 6px;
  border-radius: 6px;
  background: var(--accent);
  color: var(--accent-ink, #0b1020);
  font-size: 11px;
  font-weight: 700;
}

.lib-inline-pill.dl {
  background: #10b981;
  color: #06281c;
}

.lib-list-controls {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

/* Anikku 4-Tab Bottom Sheet */
.anikku-sheet-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1250;
  background: rgba(0, 0, 0, 0.52);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.anikku-sheet {
  width: 100%;
  max-width: 520px;
  background: var(--panel-strong, var(--panel));
  border-top-left-radius: 22px;
  border-top-right-radius: 22px;
  border: 1px solid var(--line);
  border-bottom: none;
  padding: 8px 0 calc(16px + env(safe-area-inset-bottom, 0px));
  box-shadow: 0 -10px 34px rgba(0, 0, 0, 0.45);
  transition: transform 0.16s ease;
}

.anikku-sheet-handle {
  width: 38px;
  height: 4px;
  border-radius: 999px;
  background: var(--line-strong, var(--line));
  margin: 0 auto 8px;
}

.anikku-sheet-tabs {
  display: flex;
  align-items: center;
  border-bottom: 1px solid var(--line);
  padding: 0 6px;
}

.anikku-sheet-tab {
  flex: 1;
  position: relative;
  border: none;
  background: transparent;
  color: var(--muted);
  font-size: 13.5px;
  font-weight: 600;
  padding: 12px 4px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.anikku-sheet-tab.active {
  color: var(--accent);
}

.anikku-sheet-tab.active::after {
  content: '';
  position: absolute;
  left: 18%;
  right: 18%;
  bottom: 0;
  height: 3px;
  border-radius: 3px 3px 0 0;
  background: var(--accent);
}

.anikku-sheet-body {
  padding: 12px 18px 8px;
  max-height: 66dvh;
  overflow-y: auto;
}

.anikku-sheet-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.anikku-sheet-check-row,
.anikku-sheet-sort-row,
.anikku-sheet-group-row {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 46px;
  padding: 6px 4px;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: 15px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  width: 100%;
}

.anikku-sheet-check-row input {
  width: 18px;
  height: 18px;
  accent-color: var(--accent);
  margin: 0;
  cursor: pointer;
}

.anikku-sort-arrow {
  width: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--accent);
  flex-shrink: 0;
}

.anikku-sheet-group-row.active,
.anikku-sheet-sort-row.active {
  color: var(--accent);
  font-weight: 600;
}

.anikku-sheet-section-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 10px;
}

.anikku-display-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 18px;
}

.anikku-mode-chip {
  padding: 8px 14px;
  border-radius: 10px;
  border: 1px solid var(--line-strong, var(--line));
  background: transparent;
  color: var(--text);
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
}

.anikku-mode-chip.active {
  border-color: var(--accent);
  background: var(--accent);
  color: var(--accent-ink, #0b1020);
  font-weight: 600;
}

.anikku-slider-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.anikku-slider-head .anikku-sheet-section-label {
  margin-bottom: 0;
}

.anikku-slider-pill {
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--panel-subtle);
  border: 1px solid var(--line);
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text);
}

.anikku-range-slider {
  width: 100%;
  accent-color: var(--accent);
  cursor: pointer;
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
  padding: 64px 20px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  color: var(--muted);
  text-align: center;
}
</style>
