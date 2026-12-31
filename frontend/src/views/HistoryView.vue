<template>
  <div class="history-container">
    <header class="history-topbar">
      <div class="history-heading">
        <h1 class="page-title">{{ $t('ui.history') }}</h1>
        <p class="page-sub">{{ $t('ui.find_recently_watched_anime_and_past_downloads') }}</p>
      </div>

      <div class="history-topbar-actions">
        <button
          type="button"
          class="history-icon-btn"
          :class="{ 'is-spinning': isLoading }"
          :disabled="isLoading"
          :title="$t('ui.refresh')"
          :aria-label="$t('ui.refresh')"
          @click="fetchHistory"
        >
          <RefreshCw :size="18" aria-hidden="true" />
        </button>
        <button
          v-if="historyItems.length > 0"
          type="button"
          class="history-icon-btn history-clear-btn"
          :title="$t('ui.clear_history')"
          :aria-label="$t('ui.clear_history')"
          @click="clearAllHistory"
        >
          <Trash2 :size="18" aria-hidden="true" />
        </button>
      </div>
    </header>

    <!-- Search + Compact Filter Tabs -->
    <div v-if="historyItems.length > 0" class="history-toolbar">
      <div class="history-search-wrap">
        <Search :size="16" class="history-search-icon" aria-hidden="true" />
        <input
          v-model="searchQuery"
          type="search"
          class="input-premium history-search-input"
          :placeholder="$t('ui.filter_history_placeholder')"
          :aria-label="$t('ui.filter_history_placeholder')"
        />
      </div>

      <div class="history-filter-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          class="history-tab-pill"
          :class="{ active: activeFilter === 'all' }"
          :aria-selected="activeFilter === 'all'"
          @click="activeFilter = 'all'"
        >
          {{ $t('ui.history_tab_all') }}
          <span>{{ historyItems.length }}</span>
        </button>
        <button
          type="button"
          role="tab"
          class="history-tab-pill"
          :class="{ active: activeFilter === 'watched' }"
          :aria-selected="activeFilter === 'watched'"
          @click="activeFilter = 'watched'"
        >
          {{ $t('ui.history_tab_watched') }}
          <span>{{ watchedCount }}</span>
        </button>
        <button
          type="button"
          role="tab"
          class="history-tab-pill"
          :class="{ active: activeFilter === 'download' }"
          :aria-selected="activeFilter === 'download'"
          @click="activeFilter = 'download'"
        >
          {{ $t('ui.history_tab_downloaded') }}
          <span>{{ downloadedCount }}</span>
        </button>
      </div>
    </div>

    <!-- Empty State -->
    <div v-if="!isLoading && filteredItems.length === 0" class="empty-state">
      <History :size="36" class="empty-icon" aria-hidden="true" />
      <h3>{{ $t('ui.no_history_yet') }}</h3>
      <p>{{ $t('ui.watched_or_downloaded_episodes_will_appear_here') }}</p>
      <router-link to="/home" class="btn btn-primary" style="margin-top: 14px">
        {{ $t('ui.back_to_feed') }}
      </router-link>
    </div>

    <!-- Chronological Grouped Compact History List -->
    <div v-else class="history-groups animate-fade-in">
      <section v-for="group in groupedHistory" :key="group.key" class="history-date-group">
        <header class="history-date-head">
          <h2>{{ group.label }}</h2>
          <span>{{ group.items.length }}</span>
        </header>

        <div class="history-rows">
          <article
            v-for="item in group.items"
            :key="`${item.id}-${item.episodeNumber}`"
            class="history-row"
          >
            <router-link :to="itemRoute(item)" class="history-row-link">
              <div class="history-thumb">
                <img
                  v-if="itemThumb(item) && !brokenThumbs.has(itemThumbKey(item))"
                  :src="resolveImageUrl(itemThumb(item))"
                  :alt="itemTitle(item)"
                  loading="lazy"
                  @error="markThumbBroken(itemThumbKey(item))"
                />
                <div v-else class="history-thumb-fallback" aria-hidden="true">
                  <Play :size="16" />
                </div>
                <span v-if="item.episodeNumber" class="history-thumb-ep">
                  {{ $t('ui.ep_2') }} {{ tx(item.episodeNumber) }}
                </span>
                <span
                  v-if="progressPercent(item) > 0"
                  class="history-thumb-progress"
                  aria-hidden="true"
                >
                  <i :style="{ width: `${progressPercent(item)}%` }"></i>
                </span>
              </div>

              <div class="history-copy">
                <strong class="history-anime">{{ itemTitle(item) }}</strong>
                <p class="history-meta-line">
                  <span v-if="item.episodeNumber" class="history-ep-label">
                    {{ $t('ui.episode') }} {{ tx(item.episodeNumber) }}
                  </span>
                  <span v-if="item.episodeTitle && !isGenericEpisodeTitle(item)">
                    · {{ tx(item.episodeTitle) }}
                  </span>
                </p>
                <p class="history-sub-line">
                  <span v-if="formatTime(item.updatedAt || item.createdAt)">
                    {{ formatTime(item.updatedAt || item.createdAt) }}
                  </span>
                  <span v-if="item.source">• {{ tx(item.source) }}</span>
                  <span v-if="progressLabel(item)" class="history-progress-tag">
                    • {{ progressLabel(item) }}
                  </span>
                  <span
                    v-else-if="item.entryKind === 'download' && item.status"
                    class="history-status-dot"
                    :class="{ 'is-done': isCompletedStatus(item.status) }"
                  >
                    • {{ tx(item.status) }}
                  </span>
                </p>
              </div>
            </router-link>

            <div class="history-row-actions">
              <router-link
                :to="itemRoute(item)"
                class="history-action-btn history-play-btn"
                :title="$t('ui.resume_recent')"
                :aria-label="$t('ui.resume_recent')"
              >
                <Play :size="15" aria-hidden="true" />
              </router-link>
              <button
                type="button"
                class="history-action-btn history-del-btn"
                :title="$t('ui.remove_entry')"
                :aria-label="$t('ui.remove_entry')"
                @click="deleteEntry(item.id)"
              >
                <Trash2 :size="15" aria-hidden="true" />
              </button>
            </div>
          </article>
        </div>
      </section>
    </div>

    <ConfirmDialog
      :open="clearConfirmOpen"
      :title="$t('ui.clear_watch_history')"
      :confirm-label="$t('ui.clear_2')"
      :busy="clearingHistory"
      danger
      @cancel="clearConfirmOpen = false"
      @confirm="confirmClearAllHistory"
    >
      <p>{{ $t('ui.clear_all_history') }}</p>
    </ConfirmDialog>
  </div>
</template>

<script setup lang="ts">
import { History, Play, RefreshCw, Search, Trash2 } from 'lucide-vue-next'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { language, tx } from '@/utils/locale'
import { resolveImageUrl } from '@/utils/media'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import { usePullToRefresh } from '@/utils/pullRefresh'
import type { HistoryItem } from '@/types'

const { t } = useI18n()
const historyItems = ref<HistoryItem[]>([])
const isLoading = ref(false)
const clearConfirmOpen = ref(false)
const clearingHistory = ref(false)
const searchQuery = ref('')
const activeFilter = ref<'all' | 'watched' | 'download'>('all')
const brokenThumbs = ref(new Set<string>())

function isWatchedItem(item: HistoryItem): boolean {
  return (
    item.entryKind === 'watched' || item.status === 'watched' || Number(item.lastPosition || 0) > 0
  )
}

function isDownloadItem(item: HistoryItem): boolean {
  return item.entryKind !== 'watched' && item.status !== 'watched'
}

const watchedCount = computed(() => historyItems.value.filter(isWatchedItem).length)
const downloadedCount = computed(() => historyItems.value.filter(isDownloadItem).length)

const filteredItems = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return historyItems.value.filter((item) => {
    if (activeFilter.value === 'watched' && !isWatchedItem(item)) return false
    if (activeFilter.value === 'download' && !isDownloadItem(item)) return false
    if (!q) return true
    const haystack =
      `${item.animeName || ''} ${item.animeTitle || ''} ${item.episodeTitle || ''} ${item.source || ''} ${item.episodeNumber || ''}`.toLowerCase()
    return haystack.includes(q)
  })
})

function dateGroupKeyAndLabel(isoStr?: string): { key: string; label: string } {
  if (!isoStr) return { key: 'unknown', label: t('ui.recent') }
  const d = new Date(isoStr)
  if (Number.isNaN(d.getTime())) return { key: 'unknown', label: t('ui.recent') }
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const startOfDay = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const diffDays = Math.round((startOfToday - startOfDay) / 86_400_000)
  const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  if (diffDays === 0) return { key, label: t('ui.today') }
  if (diffDays === 1) return { key, label: t('ui.yesterday') }
  return {
    key,
    label: d.toLocaleDateString(language.value, {
      weekday: 'short',
      day: '2-digit',
      month: 'short',
      year: d.getFullYear() === now.getFullYear() ? undefined : 'numeric',
    }),
  }
}

const groupedHistory = computed(() => {
  const map = new Map<string, { key: string; label: string; items: HistoryItem[] }>()
  for (const item of filteredItems.value) {
    const { key, label } = dateGroupKeyAndLabel(item.updatedAt || item.createdAt)
    let bucket = map.get(key)
    if (!bucket) {
      bucket = { key, label, items: [] }
      map.set(key, bucket)
    }
    bucket.items.push(item)
  }
  return [...map.values()]
})

function itemThumbKey(item: HistoryItem): string {
  return `${item.id || item.animeUrl || ''}-${item.episodeNumber || ''}`
}

function markThumbBroken(key: string) {
  brokenThumbs.value = new Set([...brokenThumbs.value, key])
}

function itemThumb(item: HistoryItem): string {
  return item.thumbnailUrl || item.animeImageUrl || ''
}

function itemTitle(item: HistoryItem): string {
  const raw = item.animeName || item.animeTitle
  return raw ? tx(raw) : t('ui.anime_singular')
}

function isGenericEpisodeTitle(item: HistoryItem): boolean {
  const title = (item.episodeTitle || '').trim().toLowerCase()
  const ep = String(item.episodeNumber || '')
    .trim()
    .toLowerCase()
  return !title || title === `épisode ${ep}` || title === `episode ${ep}` || title === ep
}

function itemRoute(item: HistoryItem) {
  if (!item.animeUrl) return '/home'
  const query: Record<string, string> = {
    url: item.animeUrl,
    source: item.source || '',
  }
  if (item.episodeNumber != null && String(item.episodeNumber).trim() !== '') {
    query.autoplayEpisode = String(item.episodeNumber)
  }
  if (item.version) {
    query.autoplayVersion = String(item.version)
  }
  if (item.downloadTaskId != null && String(item.downloadTaskId).trim() !== '') {
    query.autoplayTaskId = String(item.downloadTaskId)
  }
  return {
    path: '/anime',
    query,
  }
}

function progressPercent(item: HistoryItem): number {
  const pos = Number(item.lastPosition || 0)
  const dur = Number(item.duration || 0)
  if (pos <= 0 || dur <= 0) return 0
  return Math.min(100, Math.max(4, Math.round((pos / dur) * 100)))
}

function progressLabel(item: HistoryItem): string {
  const pct = progressPercent(item)
  return pct > 0 ? `${pct}%` : ''
}

function isCompletedStatus(status?: string): boolean {
  const lower = (status || '').toLowerCase()
  return lower === 'completed' || lower === 'terminé' || lower === 'done'
}

function formatTime(isoStr?: string): string {
  if (!isoStr) return ''
  try {
    const d = new Date(isoStr)
    if (Number.isNaN(d.getTime())) return ''
    return d.toLocaleTimeString(language.value, { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

async function fetchHistory() {
  isLoading.value = true
  try {
    const res = await api.getHistory()
    if (Array.isArray(res)) {
      historyItems.value = res
    }
  } catch (e) {
    console.error('[HistoryView] Error fetching history:', e)
  } finally {
    isLoading.value = false
  }
}

async function deleteEntry(id?: string | number) {
  if (!id) return
  await api.deleteHistoryEntry(id)
  historyItems.value = historyItems.value.filter((h) => h.id !== id)
}

function clearAllHistory() {
  clearConfirmOpen.value = true
}

async function confirmClearAllHistory() {
  clearingHistory.value = true
  try {
    await api.clearHistory()
    historyItems.value = []
    clearConfirmOpen.value = false
  } finally {
    clearingHistory.value = false
  }
}

onMounted(() => {
  void fetchHistory()
})
usePullToRefresh(() => fetchHistory())
</script>

<style scoped>
.history-container {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
  max-width: 100%;
}

.history-topbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.history-heading {
  flex: 1 1 auto;
  min-width: 0;
}

.history-heading .page-title {
  margin: 0;
}

.history-heading .page-sub {
  margin: 4px 0 0;
}

.history-topbar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.history-icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 9999px;
  border: 1px solid var(--line);
  background: var(--panel);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.history-icon-btn:hover {
  background: var(--panel-strong);
}

.history-clear-btn:hover {
  color: var(--red);
  border-color: var(--red);
}

.history-icon-btn.is-spinning svg {
  animation: history-spin 0.8s linear infinite;
}

@keyframes history-spin {
  to {
    transform: rotate(360deg);
  }
}

.history-toolbar {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.history-search-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.history-search-icon {
  position: absolute;
  left: 12px;
  color: var(--muted);
  pointer-events: none;
}

.history-search-input {
  width: 100%;
  padding-left: 36px;
  height: 40px;
}

.history-filter-tabs {
  display: flex;
  align-items: center;
  gap: 8px;
  overflow-x: auto;
  scrollbar-width: none;
}

.history-filter-tabs::-webkit-scrollbar {
  display: none;
}

.history-tab-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--panel);
  color: var(--muted);
  font-size: 0.82rem;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}

.history-tab-pill span {
  font-size: 0.74rem;
  opacity: 0.75;
}

.history-tab-pill.active {
  background: var(--accent-container);
  color: var(--on-accent-container);
  border-color: var(--accent);
}

.history-groups {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.history-date-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.history-date-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 2px 4px;
}

.history-date-head h2 {
  margin: 0;
  font-size: 0.84rem;
  font-weight: 700;
  text-transform: capitalize;
  color: var(--muted);
}

.history-date-head span {
  font-size: 0.72rem;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--panel);
  color: var(--muted);
}

.history-rows {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.history-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 14px;
  background: var(--panel);
  border: 1px solid var(--line);
  transition:
    background var(--transition),
    border-color var(--transition);
}

.history-row:hover {
  background: var(--panel-strong);
  border-color: var(--line-strong);
}

.history-row-link {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  text-decoration: none;
  color: inherit;
}

.history-thumb {
  position: relative;
  width: 84px;
  height: 54px;
  border-radius: 10px;
  overflow: hidden;
  flex-shrink: 0;
  background: var(--surface);
  border: 1px solid var(--line);
}

.history-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.history-thumb-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--accent-container);
  color: var(--accent);
}

.history-thumb-ep {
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

.history-thumb-progress {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: rgba(255, 255, 255, 0.22);
}

.history-thumb-progress i {
  display: block;
  height: 100%;
  background: var(--accent);
}

.history-copy {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.history-anime {
  font-size: 0.93rem;
  font-weight: 600;
  line-height: 1.25;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
}

.history-meta-line {
  margin: 0;
  font-size: 0.78rem;
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-ep-label {
  color: var(--text);
  opacity: 0.88;
  font-weight: 500;
}

.history-sub-line {
  margin: 0;
  font-size: 0.72rem;
  color: var(--faint);
  display: flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-progress-tag {
  color: var(--accent);
  font-weight: 600;
}

.history-status-dot.is-done {
  color: var(--green);
}

.history-row-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.history-action-btn {
  width: 34px;
  height: 34px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  cursor: pointer;
}

.history-play-btn {
  background: var(--accent-container);
  color: var(--on-accent-container);
}

.history-del-btn:hover {
  background: var(--panel-subtle);
  color: var(--red);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 56px 20px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  color: var(--muted);
  text-align: center;
}

.empty-icon {
  color: var(--accent);
  opacity: 0.8;
  margin-bottom: 10px;
}
</style>
