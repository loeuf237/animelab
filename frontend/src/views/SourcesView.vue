<template>
  <div class="sources-view">
    <template v-if="!sourceId">
      <!-- En-tête Explore unifié (identique à Extensions, style Anikku) -->
      <header class="anikku-ext-topbar">
        <div class="anikku-ext-heading">
          <h1 class="page-title">{{ $t('ui.explore') }}</h1>
          <p class="page-sub">{{ $t('ui.browse_catalogs_and_installed_extensions') }}</p>
        </div>
        <div class="anikku-ext-topbar-actions">
          <button
            type="button"
            class="anikku-topbar-icon-btn"
            :title="$t('ui.open_search')"
            :aria-label="$t('ui.open_search')"
            data-testid="sources-global-search-btn"
            @click="emit('open-palette')"
          >
            <Search :size="19" aria-hidden="true" />
          </button>

          <button
            type="button"
            class="anikku-nsfw-btn"
            :class="{ active: extensionFilters.showNsfw }"
            :aria-pressed="extensionFilters.showNsfw"
            :title="$t('ui.show_nsfw_extensions')"
            data-testid="sources-nsfw-toggle"
            @click="extensionFilters.toggleNsfw()"
          >
            18
          </button>

          <div ref="topMenuWrapRef" class="anikku-overflow-wrap">
            <button
              type="button"
              class="anikku-topbar-icon-btn"
              :aria-label="$t('ui.more_options')"
              :title="$t('ui.more_options')"
              :aria-expanded="isTopMenuOpen"
              aria-haspopup="menu"
              data-testid="sources-overflow-btn"
              @click="isTopMenuOpen = !isTopMenuOpen"
            >
              <MoreVertical :size="19" aria-hidden="true" />
            </button>

            <div
              v-if="isTopMenuOpen"
              class="anikku-overflow-menu"
              role="menu"
              data-testid="sources-overflow-menu"
            >
              <button
                type="button"
                role="menuitem"
                class="anikku-overflow-item"
                :disabled="listLoading"
                @click="handleTopRefresh"
              >
                {{ $t('ui.refresh') }}
              </button>
              <button
                type="button"
                role="menuitem"
                class="anikku-overflow-item"
                data-testid="sources-lang-filter-btn"
                @click="openFilterDialog"
              >
                {{ $t('ui.filter') }}
              </button>
            </div>
          </div>
        </div>
      </header>
      <ExplorerNavigation active="sources" />
      <input
        v-model="sourceQuery"
        class="input"
        type="search"
        :placeholder="$t('ui.filter_sources_by_name_or_language')"
        :aria-label="$t('ui.filter_sources')"
      />
      <p v-if="listError" role="alert">
        {{ tx(listError) }}
        <button class="btn btn-secondary" @click="loadSources">{{ $t('ui.retry') }}</button>
      </p>
      <p v-if="listLoading" role="status">{{ $t('ui.loading_sources') }}</p>
      <section
        v-if="!listLoading && !listError && sources.length === 0 && isCoreEdition"
        class="core-sources-invite"
        data-testid="sources-core-invite"
      >
        <h2>{{ $t('ui.core_edition_empty_title') }}</h2>
        <p>{{ $t('ui.core_edition_empty_desc') }}</p>
        <router-link to="/extensions?ecosystem=native" class="btn btn-primary">
          {{ $t('ui.core_edition_go_extensions_cta') }}
        </router-link>
      </section>
      <section v-for="group in groups" :key="group.type" class="source-group">
        <h2>{{ tx(group.label) }}</h2>
        <div v-if="group.sources.length" class="source-list anikku-compact-list">
          <article
            v-for="item in group.sources"
            :key="item.id"
            class="source-card anikku-source-row"
          >
            <div class="source-identity">
              <ExtensionAvatar
                :name="item.name"
                :src="item.iconUrl ? resolveImageUrl(item.iconUrl) : siteFaviconUrl(item.baseUrl)"
              />
              <button
                class="source-open anikku-row-copy"
                :disabled="!item.isEnabled"
                @click="openSource(item.id, defaultView(item))"
              >
                <h3 class="anikku-row-title">{{ tx(item.name) }}</h3>
                <p class="anikku-row-meta">
                  <span>{{ getLanguageInfo(item.lang).flag }}</span>
                  <span>{{ getLanguageInfo(item.lang).label }}</span>
                  <template v-if="item.baseUrl">
                    <span>•</span>
                    <span class="anikku-row-domain">{{ tx(host(item.baseUrl)) }}</span>
                  </template>
                  <span v-if="item.nsfw" class="anikku-nsfw-tag">• 18+</span>
                </p>
              </button>
              <button
                v-if="item.baseUrl && verification.canOpenWebView"
                type="button"
                class="anikku-icon-action"
                :title="$t('ui.open_extension_webview')"
                :aria-label="$t('ui.open_extension_webview')"
                @click="verification.openWebView(item.baseUrl)"
              >
                <Globe :size="18" aria-hidden="true" />
              </button>
              <details v-if="item.isEnabled" class="source-view-menu">
                <summary
                  :aria-label="$t('ui.catalogs', { p0: item.name })"
                  :title="$t('ui.catalogs', { p0: item.name })"
                >
                  <SlidersHorizontal :size="18" />
                </summary>
                <div class="source-card-actions">
                  <button
                    v-for="view in item.views"
                    :key="view.id"
                    class="btn btn-secondary"
                    @click="openSource(item.id, view.id)"
                  >
                    {{ tx(view.label) }}
                  </button>
                </div>
              </details>
              <router-link v-else to="/extensions" class="source-enable">{{
                $t('ui.enable')
              }}</router-link>
              <button
                type="button"
                class="source-pin"
                :aria-label="`${preferences.pinned.includes(item.id) ? 'Désépingler' : 'Épingler'} ${item.name}`"
                :aria-pressed="preferences.pinned.includes(item.id)"
                @click="preferences.toggle(item.id)"
              >
                <Star
                  :size="18"
                  :fill="preferences.pinned.includes(item.id) ? 'currentColor' : 'none'"
                  aria-hidden="true"
                />
              </button>
            </div>
          </article>
        </div>
        <p v-else class="source-empty">
          {{
            group.type === 'native'
              ? $t('ui.no_matching_sources')
              : $t('ui.no_matching_installed_extensions_add_and_enable')
          }}
        </p>
      </section>

      <ExtensionFilterDialog
        :open="isFilterDialogOpen"
        :languages="availableSourceLanguages"
        @close="isFilterDialogOpen = false"
      />
    </template>

    <template v-else>
      <router-link to="/sources" class="source-back">{{ $t('ui.all_sources_2') }}</router-link>
      <header class="source-heading">
        <div>
          <h1>{{ currentSource?.name ? tx(currentSource.name) : $t('ui.catalog_2') }}</h1>
          <p>{{ currentSource ? host(currentSource.baseUrl) : sourceId }}</p>
        </div>
        <div class="source-heading-actions">
          <button
            v-if="currentSource?.baseUrl && verification.canOpenWebView"
            type="button"
            class="btn btn-secondary"
            :disabled="verification.busy || !!verification.job"
            @click="verification.openWebView(currentSource.baseUrl)"
          >
            {{ $t('ui.open_in_webview') }}
          </button>
          <button class="btn btn-secondary" :disabled="loading" @click="refreshCatalogue">
            {{ $t('ui.refresh') }}
          </button>
        </div>
      </header>
      <p v-if="listError" role="alert">{{ tx(listError) }}</p>
      <template v-if="currentSource?.isEnabled">
        <nav class="catalogue-tabs" :aria-label="$t('ui.source_catalogs')">
          <button
            v-for="view in currentSource.views"
            :key="view.id"
            class="btn"
            :class="mode === view.id ? 'btn-primary' : 'btn-secondary'"
            :aria-pressed="mode === view.id"
            @click="changeMode(view.id)"
          >
            {{ tx(view.label) }}
          </button>
        </nav>
        <form class="catalogue-controls" @submit.prevent="applyFilters">
          <div class="catalogue-search">
            <input
              v-model="query"
              class="input"
              type="search"
              :placeholder="
                selectedTags.length && !currentSource.multiTags
                  ? $t('ui.search_the_filtered_page')
                  : $t('ui.search_this_source_for_anime')
              "
              :aria-label="$t('ui.search_this_source')"
              @input="invalidatePending"
            /><button class="btn btn-primary" type="submit">{{ $t('ui.search') }}</button>
          </div>
          <div v-if="currentSource?.runtime !== 'seanime'" class="catalogue-tools">
            <button
              class="btn btn-secondary"
              type="button"
              :aria-expanded="filtersOpen"
              @click="filtersOpen = !filtersOpen"
            >
              {{ $t('ui.genres_and_filters')
              }}{{ selectedTags.length ? $t('ui.label_2', { p0: selectedTags.length }) : '' }}
            </button>
            <label
              >{{ $t('ui.sort') }}
              <select v-model="order" @change="applyFilters">
                <option v-for="option in filters.orders" :key="option.id" :value="option.id">
                  {{ tx(option.label) }}
                </option>
              </select></label
            >
            <button
              v-if="selectedTags.length || order !== 'source'"
              type="button"
              class="btn btn-secondary"
              @click="resetFilters"
            >
              {{ $t('ui.reset') }}
            </button>
          </div>
          <div v-if="filtersOpen" class="source-filters">
            <p v-if="filtersLoading" role="status">{{ $t('ui.loading_filters') }}</p>
            <p v-if="filtersError" role="alert">
              {{ tx(filtersError) }}
              <button class="btn btn-secondary" type="button" @click="loadFilters">
                {{ $t('ui.retry') }}
              </button>
            </p>
            <template v-if="nativeFilters.length">
              <NativeSourceFilters v-model="nativeFilters" />
              <button type="submit" class="btn btn-primary">
                {{ $t('ui.apply_filters') }}
              </button>
            </template>
            <template v-else-if="filters.tags.length">
              <input
                v-model="tagQuery"
                type="search"
                class="input"
                :placeholder="$t('ui.find_a_genre_or_tag')"
                :aria-label="$t('ui.search_tags')"
              />
              <p v-if="!currentSource.multiTags">
                {{ $t('ui.this_source_supports_one_filter_at_a_time') }}
              </p>
              <div v-for="group in tagGroups" :key="group.name" class="tag-group">
                <strong>{{ tx(group.name) }}</strong>
                <div class="tag-options">
                  <label
                    v-for="tag in group.tags"
                    :key="tag.id"
                    class="tag-option"
                    :class="{ selected: selectedTags.includes(tag.id) }"
                    ><input
                      type="checkbox"
                      :checked="selectedTags.includes(tag.id)"
                      @change="toggleTag(tag.id)"
                    />{{ tx(tag.label) }}</label
                  >
                </div>
              </div>
              <button type="submit" class="btn btn-primary">
                {{ $t('ui.apply_filters') }}
              </button>
            </template>
            <p v-else-if="!filtersLoading && !filtersError">
              {{ $t('ui.this_source_does_not_offer_genre_or_tag_filters') }}
            </p>
          </div>
        </form>
        <VerificationPrompt :challenges="challenges" />
        <p v-if="pageError" class="catalogue-error" role="alert">
          {{ tx(pageError) }}
          <button class="btn btn-secondary" @click="refreshCatalogue">{{ $t('ui.retry') }}</button>
          <ProxyRotationButton
            :domain="host(currentSource.baseUrl)"
            :retry="
              async () => {
                refreshCatalogue()
              }
            "
          />
        </p>
        <p v-if="queryScope === 'page'" class="source-hint">
          {{ $t('ui.title_filtering_applies_to_the_current_page_load') }}
        </p>
        <div class="catalogue-result-heading">
          <h2>{{ tx(currentSource.views.find((v) => v.id === mode)?.label) }}</h2>
          <span>
            <template v-if="loading && results.length">
              {{ tx(results.length) }} {{ $t('ui.results_loaded') }} · {{ $t('ui.loading_2') }}
            </template>
            <template v-else-if="loading">
              {{ $t('ui.loading_catalog') }}
            </template>
            <template v-else> {{ tx(results.length) }} {{ $t('ui.results_loaded') }} </template>
          </span>
        </div>
        <div v-if="loading" class="catalogue-progress-bar" aria-hidden="true">
          <span />
        </div>
        <SkeletonGrid
          v-if="loading && !results.length"
          :count="8"
          :label="$t('ui.loading_anime_list')"
        />
        <div v-else-if="results.length || loading" class="anime-grid">
          <AnimeCard
            v-for="anime in results"
            :key="`${anime.source}:${anime.url}`"
            :anime="anime"
          />
          <SkeletonGrid v-if="loading" inline :count="4" />
        </div>
        <p
          v-if="!loading && !results.length && !pageError && !pageChallenges.length"
          class="source-empty"
        >
          {{
            mode === 'search' && !query.trim() && !selectedTags.length
              ? currentSource.runtime === 'seanime'
                ? $t('ui.this_seanime_extension_is_search_based_enter_an')
                : $t('ui.enter_a_title_to_start_searching')
              : $t('ui.no_results_match_these_criteria')
          }}
        </p>
        <p v-if="hasUnappliedFilters" class="source-hint">
          {{ $t('ui.apply_your_filters_to_refresh_the_results') }}
        </p>
        <button
          v-if="nextCursor && !hasUnappliedFilters"
          class="btn btn-secondary catalogue-more"
          :disabled="loading"
          @click="fetchPage(nextCursor, true)"
        >
          {{ loading ? $t('ui.loading') : $t('ui.load_more') }}
        </button>
      </template>
      <p v-else-if="!listLoading" role="alert">
        {{ $t('ui.this_source_was_not_found_or_is_disabled') }}
        <router-link to="/extensions">{{ $t('ui.manage_extensions') }}</router-link>
      </p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { Globe, MoreVertical, Search, SlidersHorizontal, Star } from 'lucide-vue-next'
import ExplorerNavigation from '@/components/ExplorerNavigation.vue'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import ExtensionFilterDialog from '@/components/ExtensionFilterDialog.vue'
import SkeletonGrid from '@/components/SkeletonGrid.vue'
import { tx } from '@/utils/locale'
import { getLanguageInfo } from '@/utils/languages'
import { registerProxiedHosts, resolveImageUrl, siteFaviconUrl } from '@/utils/media'
import { useExtensionFiltersStore } from '@/stores/extensionFilters'
import { usePullToRefresh } from '@/utils/pullRefresh'
import { ref, computed, watch, onMounted, onUnmounted, onActivated, onDeactivated } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSourcePreferences } from '@/stores/sourcePreferences'
import { useLibraryStore } from '@/stores/library'
import { api } from '@/api/client'
import { useStartupStore } from '@/stores/startup'
import { useVerificationStore, challengeFromError } from '@/stores/verification'
import AnimeCard from '@/components/AnimeCard.vue'
import VerificationPrompt from '@/components/VerificationPrompt.vue'
import ProxyRotationButton from '@/components/ProxyRotationButton.vue'
import NativeSourceFilters from '@/components/NativeSourceFilters.vue'
import { useClickOutside } from '@/utils/clickOutside'
import type { NativeFilter } from '@/types/extensions'
import type { AnimeResult, CatalogueSource, CatalogueFilters, SourceChallenge } from '@/types'

defineOptions({ name: 'SourcesView' })
const emit = defineEmits<{ (event: 'open-palette'): void }>()
const preferences = useSourcePreferences()
const libraryStore = useLibraryStore()
const extensionFilters = useExtensionFiltersStore()
const isFilterDialogOpen = ref(false)
const isTopMenuOpen = ref(false)
const topMenuWrapRef = ref<HTMLElement | null>(null)
function closeTopMenu() {
  isTopMenuOpen.value = false
}
useClickOutside(topMenuWrapRef, isTopMenuOpen, closeTopMenu)
function openFilterDialog() {
  isTopMenuOpen.value = false
  isFilterDialogOpen.value = true
}
async function handleTopRefresh() {
  isTopMenuOpen.value = false
  await loadSources()
}
const availableSourceLanguages = computed(() => sources.value.map((s) => s.lang || 'all'))
const route = useRoute(),
  router = useRouter()
const startupStore = useStartupStore()
const isCoreEdition = computed(
  () =>
    startupStore.snapshot?.coreEdition === true || startupStore.snapshot?.androidFlavor === 'core',
)
const verification = useVerificationStore()
const sources = ref<CatalogueSource[]>([]),
  sourceQuery = ref('')
const sourceId = computed(() => String(route.params.sourceId || ''))
const currentSource = computed(() => sources.value.find((s) => s.id === sourceId.value))
const mode = ref('latest'),
  query = ref(''),
  order = ref('source'),
  selectedTags = ref<string[]>([])
const filters = ref<CatalogueFilters>({
  tags: [],
  orders: [{ id: 'source', label: 'Ordre de la source' }],
})
const filtersOpen = ref(false),
  tagQuery = ref(''),
  filtersLoading = ref(false)
const nativeFilters = ref<NativeFilter[]>([])
const listLoading = ref(false),
  loading = ref(false),
  listError = ref(''),
  pageError = ref(''),
  filtersError = ref('')
const results = ref<AnimeResult[]>([]),
  nextCursor = ref<string | null>(null),
  queryScope = ref('catalogue')
const pageChallenges = ref<SourceChallenge[]>([]),
  filterChallenges = ref<SourceChallenge[]>([])
const challenges = computed(() => [...pageChallenges.value, ...filterChallenges.value])
const appliedCriteria = ref('')
const criteria = computed(() =>
  JSON.stringify([
    mode.value,
    query.value.trim(),
    order.value,
    [...selectedTags.value].sort(),
    nativeFilters.value,
  ]),
)
const hasUnappliedFilters = computed(() => criteria.value !== appliedCriteria.value)
let generation = 0,
  pageSequence = 0,
  filterSequence = 0,
  disposed = false
let pageAbort: AbortController | null = null
const loadedFiltersSource = ref('')
const groups = computed(() => {
  const visible = sources.value.filter((s) => {
    if (!extensionFilters.showNsfw && s.nsfw) return false
    if (!extensionFilters.isLangEnabled(s.lang)) return false
    return `${s.name} ${s.lang}`.toLocaleLowerCase().includes(sourceQuery.value.toLocaleLowerCase())
  })
  const pinned = visible.filter((s) => preferences.pinned.includes(s.id))
  const remaining = visible.filter((s) => !preferences.pinned.includes(s.id))
  return [
    ...(pinned.length ? [{ type: 'pinned', label: 'Épinglées', sources: pinned }] : []),
    ...[...new Set(remaining.map((s) => s.lang))].sort().map((lang) => {
      const info = getLanguageInfo(lang)
      return {
        type: lang,
        label: `${info.flag} ${info.label}`,
        sources: remaining
          .filter((s) => s.lang === lang)
          .sort((a, b) => a.name.localeCompare(b.name)),
      }
    }),
    ...(!visible.length ? [{ type: 'empty', label: 'Sources', sources: [] }] : []),
  ]
})
const tagGroups = computed(() =>
  [...new Set(filters.value.tags.map((t) => t.group))]
    .map((name) => ({
      name,
      tags: filters.value.tags.filter(
        (t) =>
          t.group === name &&
          t.label.toLocaleLowerCase().includes(tagQuery.value.toLocaleLowerCase()),
      ),
    }))
    .filter((g) => g.tags.length),
)
function host(url: string) {
  try {
    return new URL(url).host
  } catch {
    return ''
  }
}
function invalidatePending() {
  pageSequence++
  pageAbort?.abort()
  pageAbort = null
  loading.value = false
  verification.clearPending('source-page')
  pageChallenges.value = []
}
usePullToRefresh(() => (sourceId.value ? refreshCatalogue() : loadSources()))

async function loadSources() {
  listLoading.value = true
  listError.value = ''
  try {
    sources.value = (await api.getSources()).sources
    for (const s of sources.value) {
      const meta = s as unknown as {
        baseUrl?: string
        domains?: string[]
        proxyImages?: boolean
      }
      if (meta.proxyImages) {
        registerProxiedHosts([meta.baseUrl, ...(meta.domains || [])])
      }
    }
  } catch (exc) {
    listError.value = exc instanceof Error ? exc.message : 'Impossible de charger les sources.'
  } finally {
    listLoading.value = false
  }
}
function defaultView(item: CatalogueSource) {
  return (
    ['popular', 'latest', 'catalogue', 'search'].find((mode) =>
      item.views.some((view) => view.id === mode),
    ) ||
    item.views[0]?.id ||
    'search'
  )
}
function openSource(id: string, view: string) {
  void router.push({ name: 'sources', params: { sourceId: id }, query: { mode: view } })
}
function hasModifiedNativeFilters() {
  return (
    nativeFilters.value.length > 0 &&
    JSON.stringify(nativeFilters.value) !== JSON.stringify(filters.value.nativeFilters || [])
  )
}
function applyFilters() {
  const modifiedNativeFilters = hasModifiedNativeFilters()
  const selectedMode =
    (query.value.trim() || modifiedNativeFilters) &&
    !selectedTags.value.length &&
    !currentSource.value?.multiTags
      ? 'search'
      : mode.value
  const includeNativeFilters = modifiedNativeFilters && selectedMode === 'search'
  void router
    .push({
      name: 'sources',
      params: { sourceId: sourceId.value },
      query: {
        mode: selectedMode,
        q: query.value.trim() || undefined,
        order: order.value,
        tags: selectedTags.value.length ? selectedTags.value : undefined,
        nativeFilters: includeNativeFilters ? JSON.stringify(nativeFilters.value) : undefined,
      },
    })
    .then(() => {
      // Submitting unchanged criteria is an explicit retry.
      if (!loading.value) void fetchPage()
    })
}
function changeMode(value: string) {
  mode.value = value
  query.value = ''
  selectedTags.value = []
  order.value = 'source'
  nativeFilters.value = JSON.parse(JSON.stringify(filters.value.nativeFilters || []))
  void router
    .push({
      name: 'sources',
      params: { sourceId: sourceId.value },
      query: {
        mode: value,
        order: order.value,
      },
    })
    .then(() => {
      if (!loading.value) void fetchPage()
    })
}
function toggleTag(id: string) {
  invalidatePending()
  if (selectedTags.value.includes(id)) {
    selectedTags.value = selectedTags.value.filter((t) => t !== id)
    return
  }
  if (!currentSource.value?.multiTags) {
    selectedTags.value = [id]
    return
  }
  const tagObj = filters.value.tags.find((t) => t.id === id)
  const groupMeta = tagObj
    ? (filters.value.groups || []).find((g) => g.name === tagObj.group)
    : undefined
  if (groupMeta?.single && tagObj) {
    const otherGroups = selectedTags.value.filter((tid) => {
      const other = filters.value.tags.find((t) => t.id === tid)
      return !other || other.group !== tagObj.group
    })
    selectedTags.value = [...otherGroups, id]
  } else {
    selectedTags.value = [...selectedTags.value, id]
  }
}
function resetFilters() {
  selectedTags.value = []
  order.value = 'source'
  nativeFilters.value = JSON.parse(JSON.stringify(filters.value.nativeFilters || []))
  applyFilters()
}
async function loadFilters() {
  const current = generation,
    source = sourceId.value,
    sequence = ++filterSequence
  verification.clearPending('source-filters')
  filtersLoading.value = true
  filtersError.value = ''
  filterChallenges.value = []
  try {
    const response = await api.getCatalogueFilters(source)
    if (current === generation && sequence === filterSequence && !disposed) {
      const wasUntouched = criteria.value === appliedCriteria.value
      filters.value = response
      loadedFiltersSource.value = source
      if (!nativeFilters.value.length && response.nativeFilters?.length) {
        nativeFilters.value = JSON.parse(JSON.stringify(response.nativeFilters))
        if (wasUntouched) appliedCriteria.value = criteria.value
      }
    }
  } catch (exc) {
    if (current !== generation || sequence !== filterSequence || disposed) return
    const challenge = challengeFromError(exc)
    if (challenge) {
      filterChallenges.value = [challenge]
      verification.waitForVerification('source-filters', [challenge], async () => {
        if (current === generation && !disposed) await loadFilters()
      })
    } else filtersError.value = exc instanceof Error ? exc.message : 'Filtres indisponibles.'
  } finally {
    if (current === generation && sequence === filterSequence) filtersLoading.value = false
  }
}
async function fetchPage(cursor?: string | null, append = false) {
  const current = generation,
    source = sourceId.value,
    sequence = ++pageSequence
  pageAbort?.abort()
  const controller = new AbortController()
  pageAbort = controller
  const params = {
    mode: mode.value,
    q: query.value.trim(),
    tags: [...selectedTags.value],
    order: order.value,
    cursor: cursor || undefined,
    nativeFilters:
      mode.value === 'search' && nativeFilters.value.length ? nativeFilters.value : undefined,
  }
  verification.clearPending('source-page')
  loading.value = true
  pageError.value = ''
  pageChallenges.value = []
  if (!append) {
    results.value = []
    nextCursor.value = null
  }
  const seenUrls = new Set(results.value.map((x) => x.url))
  try {
    const response = await api.browseCatalogueStream(source, params, {
      signal: controller.signal,
      onItems(batch) {
        if (current !== generation || sequence !== pageSequence || disposed) return
        const fresh: AnimeResult[] = []
        for (const item of batch) {
          if (item && item.url && !seenUrls.has(item.url)) {
            seenUrls.add(item.url)
            fresh.push(item)
          }
        }
        if (fresh.length) {
          results.value = [...results.value, ...fresh]
        }
      },
    })
    if (current !== generation || sequence !== pageSequence || disposed) return
    nextCursor.value = response.nextCursor
    queryScope.value = response.queryScope
  } catch (exc) {
    if (exc instanceof Error && exc.name === 'AbortError') return
    if (current !== generation || sequence !== pageSequence || disposed) return
    const challenge = challengeFromError(exc)
    if (challenge) {
      pageChallenges.value = [challenge]
      verification.waitForVerification('source-page', [challenge], async () => {
        if (current === generation && sequence === pageSequence && !disposed)
          await fetchPage(cursor, append)
      })
    } else pageError.value = exc instanceof Error ? exc.message : 'Catalogue indisponible.'
  } finally {
    if (pageAbort === controller) pageAbort = null
    if (current === generation && sequence === pageSequence) loading.value = false
  }
}
let lastReadPath = ''
async function readRoute() {
  if (route.name !== 'sources') return
  lastReadPath = route.fullPath
  const prevSource = loadedFiltersSource.value
  const targetSource = sourceId.value
  generation++
  pageSequence++
  filterSequence++
  pageAbort?.abort()
  pageAbort = null
  verification.clearPending('source-page')
  verification.clearPending('source-filters')
  pageChallenges.value = []
  filterChallenges.value = []
  pageError.value = ''
  filtersError.value = ''
  results.value = []
  nextCursor.value = null
  loading.value = false
  const availableModes = (currentSource.value?.views || []).map((v) => v.id)
  const requestedMode = typeof route.query.mode === 'string' ? route.query.mode : ''
  mode.value =
    requestedMode && availableModes.includes(requestedMode)
      ? requestedMode
      : availableModes.includes('latest')
        ? 'latest'
        : availableModes[0] || requestedMode || 'latest'
  query.value = typeof route.query.q === 'string' ? route.query.q : ''
  order.value = typeof route.query.order === 'string' ? route.query.order : 'source'
  selectedTags.value = (
    Array.isArray(route.query.tags) ? route.query.tags : route.query.tags ? [route.query.tags] : []
  ).filter((t): t is string => typeof t === 'string')
  nativeFilters.value = []
  if (typeof route.query.nativeFilters === 'string' && route.query.nativeFilters.length <= 32768) {
    try {
      const saved = JSON.parse(route.query.nativeFilters)
      if (Array.isArray(saved)) nativeFilters.value = saved
    } catch {
      /* Invalid URL state is replaced with the source defaults. */
    }
  }
  const sameSourceFiltersCached =
    Boolean(targetSource) &&
    prevSource === targetSource &&
    (filters.value.tags.length > 0 || (filters.value.nativeFilters?.length || 0) > 0)
  if (
    sameSourceFiltersCached &&
    !nativeFilters.value.length &&
    filters.value.nativeFilters?.length
  ) {
    nativeFilters.value = JSON.parse(JSON.stringify(filters.value.nativeFilters))
  } else if (!sameSourceFiltersCached) {
    loadedFiltersSource.value = ''
    filters.value = { tags: [], orders: [{ id: 'source', label: 'Ordre de la source' }] }
  }
  appliedCriteria.value = criteria.value
  if (currentSource.value?.isEnabled) {
    const needsFiltersBeforeFetch =
      selectedTags.value.length > 0 || order.value !== 'source' || nativeFilters.value.length > 0
    if (needsFiltersBeforeFetch && !sameSourceFiltersCached) {
      await loadFilters()
      appliedCriteria.value = criteria.value
    } else if (!sameSourceFiltersCached) {
      void loadFilters()
    }
    const skipInitialEmptySearch =
      currentSource.value?.runtime === 'seanime' &&
      mode.value === 'search' &&
      !query.value.trim() &&
      !selectedTags.value.length
    if (!skipInitialEmptySearch) {
      await fetchPage()
    }
  }
}
function refreshCatalogue() {
  applyFilters()
}
watch(
  () => route.fullPath,
  () => {
    if (route.name === 'sources' && route.fullPath !== lastReadPath) void readRoute()
  },
)
onMounted(async () => {
  void verification.refresh()
  if (!libraryStore.hasLoadedFavorites && !libraryStore.isLoading) {
    void libraryStore.fetchFavorites()
  }
  await loadSources()
  await readRoute()
})
let firstActivation = true,
  interruptedLoad = false
onActivated(async () => {
  if (firstActivation) {
    firstActivation = false
    return
  }
  const hadSource = Boolean(currentSource.value)
  await loadSources()
  if (route.name === 'sources' && (interruptedLoad || (!hadSource && currentSource.value))) {
    interruptedLoad = false
    await readRoute()
  }
})
onDeactivated(() => {
  interruptedLoad = loading.value || filtersLoading.value
  pageSequence++
  filterSequence++
  generation++
  pageAbort?.abort()
  pageAbort = null
  loading.value = false
  filtersLoading.value = false
  verification.clearPending('source-page')
  verification.clearPending('source-filters')
})
onUnmounted(() => {
  disposed = true
  generation++
  pageAbort?.abort()
  pageAbort = null
  verification.clearPending('source-page')
  verification.clearPending('source-filters')
})
</script>
<style scoped>
.sources-view {
  max-width: 1400px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 8px 0 32px;
}
.input,
select {
  min-height: 42px;
  padding: 10px 14px;
  background: var(--input-bg, var(--panel));
  color: var(--text);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 10px);
  font: inherit;
  font-size: 14px;
}
.input {
  width: 100%;
}
.input:focus,
select:focus {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
.source-heading,
.source-heading-actions,
.source-identity,
.catalogue-result-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.source-heading-actions {
  gap: 10px;
}
.source-heading h1 {
  margin: 0 0 8px;
  font-size: 30px;
}
.source-heading p,
.source-identity p,
.source-hint,
.source-empty {
  color: var(--muted);
  line-height: 1.5;
}
.core-sources-invite {
  margin-top: 16px;
  padding: 20px;
  border-radius: 16px;
  border: 1px dashed var(--line-strong);
  background: var(--panel);
  display: grid;
  gap: 10px;
  justify-items: start;
}
.core-sources-invite h2 {
  margin: 0;
  font-size: 16px;
}
.core-sources-invite p {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
  line-height: 1.5;
}
.source-group h2 {
  font-size: 19px;
  margin-bottom: 14px;
}
.source-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 370px), 1fr));
  gap: 16px;
}
.source-card {
  border: 1px solid var(--line);
  background: var(--panel);
  border-radius: var(--radius-lg);
  padding: 14px;
}
.source-identity {
  justify-content: flex-start;
  flex-wrap: nowrap;
}
.source-identity h3 {
  margin: 0 0 6px;
  font-size: 16px;
}
.source-identity p {
  margin: 0;
  font-size: 12px;
  overflow-wrap: anywhere;
}
.source-avatar {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  background: var(--panel-subtle);
  border-radius: 12px;
  font-weight: 800;
  color: var(--accent);
}
.source-card-actions,
.catalogue-tabs,
.catalogue-tools,
.tag-options {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
}
.source-card-actions {
  margin-top: 18px;
}
.catalogue-controls {
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--panel);
}
.catalogue-search {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}
.catalogue-search input {
  flex: 1;
  min-width: 0;
}
.catalogue-tools label {
  display: flex;
  gap: 10px;
  align-items: center;
}
.source-filters {
  margin-top: 18px;
  padding-top: 18px;
  border-top: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 14px;
}
.tag-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.tag-option {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
}
.tag-option.selected {
  border-color: var(--accent);
  background: var(--panel-subtle);
}
.anime-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 20px;
}
.catalogue-result-heading h2 {
  font-size: 20px;
}
.catalogue-result-heading span {
  color: var(--muted);
  font-size: 13px;
}
.catalogue-more {
  align-self: center;
}
.catalogue-error {
  color: var(--yellow, #d9a441);
}
.source-back {
  color: var(--muted);
  text-decoration: none;
}
@media (max-width: 600px) {
  .anime-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
  .catalogue-search {
    flex-wrap: wrap;
  }
  .catalogue-search input {
    flex-basis: 100%;
  }
}
</style>

<style scoped>
.source-pin {
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: 10px;
  background: var(--panel-subtle);
  color: var(--accent);
  font-size: 24px;
  cursor: pointer;
}
.source-identity > div {
  min-width: 0;
}
@media (max-width: 768px) {
  .source-avatar {
    display: none;
  }
  .sources-view {
    gap: 16px;
  }
  .source-card-actions {
    margin-top: 12px;
    gap: 8px;
  }
}
</style>

<style scoped>
@media (max-width: 768px) {
  .sources-view {
    padding: 0;
    gap: 16px;
  }
  .source-heading {
    gap: 10px;
  }
  .source-heading h1 {
    font-size: 24px;
    margin-bottom: 4px;
  }
  .source-heading p {
    margin: 0;
    font-size: 13px;
  }
  .source-heading .btn {
    min-height: 44px;
    font-size: 12px;
  }
  .source-group h2 {
    font-size: 16px;
    margin: 0 0 10px;
  }
  .source-list {
    gap: 10px;
  }
  .source-card {
    padding: 12px;
    border-radius: 14px;
  }
  .source-identity {
    gap: 10px;
  }
  .source-identity h3 {
    font-size: 15px;
    line-height: 1.4;
    overflow-wrap: anywhere;
    margin-bottom: 2px;
  }
  .source-pin {
    width: 44px;
    height: 44px;
  }
  .source-card-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
    margin-top: 10px;
  }
  .source-card-actions .btn {
    padding: 6px 8px;
    border-radius: 10px;
    font-size: 12px;
    min-height: 44px;
    white-space: normal;
  }
  .catalogue-tabs {
    flex-wrap: nowrap;
    overflow-x: auto;
    padding: 4px;
    gap: 6px;
  }
  .catalogue-tabs .btn {
    flex-shrink: 0;
    min-height: 44px;
    padding: 6px 12px;
    font-size: 12px;
  }
  .catalogue-controls {
    padding: 12px;
  }
  .catalogue-tools {
    gap: 8px;
  }
  .catalogue-tools label {
    min-width: 0;
    flex-wrap: wrap;
  }
  .catalogue-tools select {
    max-width: 100%;
    min-width: 0;
  }
  .catalogue-search input {
    font-size: 16px;
  }
  .input[type='search'] {
    min-width: 0;
  }
}
</style>

<style scoped>
.source-list {
  display: flex;
  flex-direction: column;
  gap: 0;
}
.source-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: transparent;
  padding: 1rem 0.25rem;
}
.source-identity {
  flex: 1;
  min-width: min(250px, 100%);
}
.source-card-actions {
  margin: 0;
}
.source-pin {
  order: 2;
  margin-left: auto;
}
.source-group h2 {
  color: var(--muted);
  font-size: 1rem;
}
@media (min-width: 1000px) {
  .source-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0 2rem;
  }
}
</style>

<style scoped>
.source-card {
  position: relative;
  padding: 0.75rem 0.25rem;
}
.source-open {
  flex: 1;
  min-width: 0;
  color: var(--text);
  background: none;
  border: 0;
  text-align: left;
  font: inherit;
  cursor: pointer;
  padding: 0.25rem 0;
}
.source-open h3,
.source-open p {
  overflow-wrap: anywhere;
}
.source-open:disabled {
  opacity: 0.55;
  cursor: default;
}
.source-view-menu > summary {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 44px;
  color: var(--muted);
  cursor: pointer;
  list-style: none;
}
.source-view-menu[open] .source-card-actions {
  position: absolute;
  right: 0.25rem;
  top: calc(100% - 5px);
  z-index: 3;
  display: grid;
  padding: 0.5rem;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  box-shadow: 0 8px 24px #0003;
  max-width: calc(100% - 0.5rem);
}
.source-pin {
  flex-shrink: 0;
  margin-left: 0;
  width: 40px;
}
.source-identity {
  gap: 0.75rem;
  width: 100%;
  min-width: 0;
}
.source-enable {
  color: var(--accent);
  font-size: 0.8rem;
}
.catalogue-progress-bar {
  position: relative;
  height: 3px;
  border-radius: 999px;
  background: var(--surface-3);
  overflow: hidden;
}
.catalogue-progress-bar > span {
  position: absolute;
  inset: 0 auto 0 0;
  width: 38%;
  border-radius: 999px;
  background: var(--accent);
  animation: catalogueSlide 1.15s ease-in-out infinite;
}
@keyframes catalogueSlide {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(300%);
  }
}
@media (prefers-reduced-motion: reduce) {
  .catalogue-progress-bar > span {
    animation: none;
    width: 100%;
    opacity: 0.55;
  }
}

.anikku-ext-topbar {
  display: flex;
  flex-direction: row;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: -12px;
}
.anikku-ext-heading {
  flex: 1 1 auto;
  min-width: 0;
  text-align: left;
}
.anikku-ext-heading .page-title {
  margin: 0;
}
.anikku-ext-heading .page-sub {
  margin: 4px 0 0;
}
.anikku-ext-topbar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  padding-top: 2px;
}
.anikku-topbar-icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.anikku-topbar-icon-btn:hover,
.anikku-topbar-icon-btn.active {
  background: var(--panel-subtle);
  color: var(--accent);
}
.anikku-nsfw-btn {
  min-width: 34px;
  height: 34px;
  padding: 0 7px;
  border-radius: 8px;
  border: 1.5px solid var(--line-strong);
  background: transparent;
  color: var(--muted);
  font-size: 0.78rem;
  font-weight: 700;
  text-decoration: line-through;
  opacity: 0.65;
  cursor: pointer;
}
.anikku-nsfw-btn.active {
  border-color: var(--red);
  color: var(--red);
  background: rgba(248, 113, 113, 0.1);
  text-decoration: none;
  opacity: 1;
}
.anikku-overflow-wrap {
  position: relative;
}
.anikku-overflow-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 6px);
  min-width: 200px;
  background: var(--panel-strong);
  border: 1px solid var(--line-strong);
  border-radius: 14px;
  padding: 6px;
  box-shadow: var(--shadow);
  z-index: 60;
  display: flex;
  flex-direction: column;
}
.anikku-overflow-item {
  width: 100%;
  text-align: left;
  padding: 10px 12px;
  border: none;
  background: transparent;
  color: var(--text);
  border-radius: 10px;
  font-size: 0.9rem;
  font-weight: 500;
  cursor: pointer;
}
.anikku-overflow-item:hover {
  background: var(--panel-subtle);
}
.anikku-compact-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.anikku-source-row {
  padding: 8px 12px !important;
  border-radius: 12px;
}
.anikku-row-copy {
  flex: 1;
  min-width: 0;
  text-align: left;
  background: transparent;
  border: none;
  padding: 0;
  color: inherit;
}
.anikku-row-title {
  margin: 0;
  font-size: 0.94rem;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.anikku-row-meta {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.anikku-row-domain {
  overflow: hidden;
  text-overflow: ellipsis;
}
.anikku-nsfw-tag {
  color: var(--red);
  font-weight: 700;
  flex-shrink: 0;
}
.anikku-icon-action {
  width: 36px;
  height: 36px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.anikku-icon-action:hover {
  background: var(--panel-subtle);
  color: var(--text);
}
</style>
