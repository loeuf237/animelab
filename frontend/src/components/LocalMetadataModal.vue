<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="meta-modal-backdrop"
      data-testid="local-metadata-modal"
      @click.self="$emit('close')"
    >
      <div
        class="meta-modal-card glass-panel"
        role="dialog"
        aria-modal="true"
        :aria-label="
          isLocalSeries
            ? $t('ui.local_meta_identify_title')
            : $t('ui.metadata_identify_universal_title')
        "
        @click.stop
      >
        <header class="meta-modal-head">
          <div class="meta-modal-title-wrap">
            <Sparkles :size="18" aria-hidden="true" />
            <div>
              <h3>
                {{
                  isLocalSeries
                    ? $t('ui.local_meta_identify_title')
                    : $t('ui.metadata_identify_universal_title')
                }}
              </h3>
              <p v-if="isLocalSeries && originalTitle" class="meta-modal-folder-sub">
                {{ $t('ui.local_meta_folder_label') }} {{ originalTitle }}
              </p>
            </div>
          </div>
          <button
            type="button"
            class="meta-close-btn"
            :aria-label="$t('ui.close')"
            @click="$emit('close')"
          >
            <X :size="17" aria-hidden="true" />
          </button>
        </header>

        <form class="meta-search-row" @submit.prevent="runSearch">
          <input
            ref="searchInput"
            v-model="query"
            type="search"
            class="input-premium meta-search-input"
            :placeholder="$t('ui.local_meta_search_placeholder')"
            data-testid="local-meta-search-input"
          />
          <button
            type="submit"
            class="btn btn-primary btn-sm"
            :disabled="searching || !query.trim()"
            data-testid="local-meta-search-btn"
          >
            <Search :size="15" aria-hidden="true" />
            <span>{{ $t('ui.search') }}</span>
          </button>
        </form>

        <div class="meta-quick-actions">
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="applying"
            data-testid="local-meta-auto-btn"
            @click="applyAction('auto')"
          >
            <RefreshCw :size="14" aria-hidden="true" />
            <span>{{ $t('ui.local_meta_auto_match') }}</span>
          </button>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="applying"
            data-testid="local-meta-reset-btn"
            @click="applyAction('reset')"
          >
            <RotateCcw :size="14" aria-hidden="true" />
            <span>{{
              isLocalSeries
                ? $t('ui.local_meta_reset_generic')
                : $t('ui.metadata_disable_for_series')
            }}</span>
          </button>
        </div>

        <p v-if="errorMsg" class="meta-error" role="alert">{{ errorMsg }}</p>

        <div class="meta-results-body">
          <div v-if="searching" class="meta-state-box">
            <div class="spinner-sm"></div>
            <span>{{ $t('ui.local_meta_searching') }}</span>
          </div>
          <div v-else-if="searched && results.length === 0" class="meta-state-box">
            <span>{{ $t('ui.local_meta_no_results') }}</span>
          </div>
          <div v-else class="meta-candidate-list">
            <button
              v-for="(cand, idx) in results"
              :key="`${cand.provider}-${cand.providerId}-${idx}`"
              type="button"
              class="meta-candidate-row"
              :class="{ 'is-applying': applyingIndex === idx }"
              :disabled="applying"
              :data-testid="`local-meta-candidate-${idx}`"
              @click="applyCandidate(cand, idx)"
            >
              <div class="meta-cand-cover">
                <img
                  v-if="cand.coverUrl"
                  :src="proxyImageUrl(cand.coverUrl)"
                  :alt="cand.title"
                  loading="lazy"
                />
                <GenericCoverArtwork v-else :title="cand.title" compact />
              </div>
              <div class="meta-cand-copy">
                <div class="meta-cand-head">
                  <strong>{{ cand.title }}</strong>
                  <span class="meta-provider-chip">{{ cand.provider.toUpperCase() }}</span>
                </div>
                <div class="meta-cand-sub">
                  <span v-if="cand.year">{{ cand.year }}</span>
                  <span v-if="cand.score">★ {{ cand.score }}</span>
                  <span v-if="cand.genres?.length">{{ cand.genres.slice(0, 3).join(' · ') }}</span>
                </div>
                <p v-if="cand.synopsis" class="meta-cand-synopsis">
                  {{ cand.synopsis }}
                </p>
              </div>
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RefreshCw, RotateCcw, Search, Sparkles, X } from 'lucide-vue-next'
import { api } from '@/api/client'
import { language } from '@/utils/locale'
import { proxyImageUrl } from '@/utils/media'
import GenericCoverArtwork from '@/components/GenericCoverArtwork.vue'
import type {
  AnimeDetailResponse,
  LocalMetadataCandidate,
  UniversalMetadataEnrichResponse,
} from '@/types'

const props = defineProps<{
  open: boolean
  seriesUrl: string
  source?: string
  currentTitle: string
  originalTitle?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (
    e: 'updated',
    detail: AnimeDetailResponse | null,
    enriched?: UniversalMetadataEnrichResponse | null,
  ): void
}>()

const searchInput = ref<HTMLInputElement | null>(null)
const isLocalSeries = computed(
  () => props.source === 'local' || props.seriesUrl.startsWith('local://'),
)
const query = ref('')
const results = ref<LocalMetadataCandidate[]>([])
const searching = ref(false)
const searched = ref(false)
const applying = ref(false)
const applyingIndex = ref<number | null>(null)
const errorMsg = ref('')

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return
    errorMsg.value = ''
    results.value = []
    searched.value = false
    query.value = (props.originalTitle || props.currentTitle || '').trim()
    void nextTick(() => {
      searchInput.value?.focus()
      if (query.value) void runSearch()
    })
  },
)

async function runSearch() {
  const q = query.value.trim()
  if (!q || searching.value) return
  searching.value = true
  errorMsg.value = ''
  try {
    const isLocal = props.source === 'local' || props.seriesUrl.startsWith('local://')
    const res = isLocal
      ? await api.searchLocalMetadata(q)
      : await api.searchUniversalMetadata(q, 1, language.value)
    results.value = Array.isArray(res.results) ? res.results : []
    searched.value = true
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Search failed'
  } finally {
    searching.value = false
  }
}

async function applyCandidate(cand: LocalMetadataCandidate, idx = -1) {
  if (applying.value) return
  applying.value = true
  applyingIndex.value = idx
  errorMsg.value = ''
  try {
    const isLocal = props.source === 'local' || props.seriesUrl.startsWith('local://')
    const optimisticEnriched: UniversalMetadataEnrichResponse = {
      success: true,
      status: 'ready',
      provider: cand.provider,
      series: {
        title: cand.title,
        synopsis: cand.synopsis || '',
        coverUrl: cand.coverUrl || '',
        bannerUrl: cand.bannerUrl || '',
        genres: cand.genres || [],
        year: cand.year ?? null,
        score: cand.score ?? null,
      },
    }
    if (isLocal) {
      const res = await api.updateLocalMetadata(props.seriesUrl, 'apply', cand)
      // Update UI & close modal IMMEDIATELY — do not block on slow episode summary calls
      emit('updated', res.detail ?? null, optimisticEnriched)
      emit('close')
      void api
        .overrideUniversalMetadata({
          seriesUrl: props.seriesUrl,
          source: 'local',
          rawTitle: props.originalTitle || props.currentTitle,
          action: 'apply',
          candidate: cand,
          lang: language.value,
        })
        .then((enriched) => {
          if (enriched && (enriched.detail || enriched.status === 'ready')) {
            emit('updated', enriched.detail ?? null, enriched)
          }
        })
        .catch(() => {})
    } else {
      // Immediately reflect candidate title/cover/synopsis & close modal, then hydrate episodes in background
      emit('updated', null, optimisticEnriched)
      emit('close')
      void api
        .overrideUniversalMetadata({
          seriesUrl: props.seriesUrl,
          source: props.source || '',
          rawTitle: props.originalTitle || props.currentTitle,
          action: 'apply',
          candidate: cand,
          lang: language.value,
        })
        .then((enriched) => {
          if (enriched && (enriched.detail || enriched.status === 'ready')) {
            emit('updated', enriched.detail ?? null, enriched)
          }
        })
        .catch(() => {})
    }
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Update failed'
  } finally {
    applying.value = false
    applyingIndex.value = null
  }
}

async function applyAction(action: 'reset' | 'auto') {
  if (applying.value) return
  applying.value = true
  applyingIndex.value = null
  errorMsg.value = ''
  try {
    const isLocal = props.source === 'local' || props.seriesUrl.startsWith('local://')
    if (isLocal) {
      const res = await api.updateLocalMetadata(props.seriesUrl, action, null)
      emit('updated', res.detail ?? null, null)
      emit('close')
      void api
        .overrideUniversalMetadata({
          seriesUrl: props.seriesUrl,
          source: 'local',
          rawTitle: props.originalTitle || props.currentTitle,
          action,
          candidate: null,
          lang: language.value,
        })
        .then((enriched) => {
          if (enriched && (enriched.detail || enriched.status === 'ready')) {
            emit('updated', enriched.detail ?? null, enriched)
          }
        })
        .catch(() => {})
    } else {
      const enriched = await api.overrideUniversalMetadata({
        seriesUrl: props.seriesUrl,
        source: props.source || '',
        rawTitle: props.originalTitle || props.currentTitle,
        action,
        candidate: null,
        lang: language.value,
      })
      emit('updated', enriched.detail ?? null, enriched)
      emit('close')
    }
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Update failed'
  } finally {
    applying.value = false
    applyingIndex.value = null
  }
}
</script>

<style scoped>
.meta-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 360;
  background: rgba(5, 8, 16, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.meta-modal-card {
  width: min(560px, 100%);
  max-height: 84dvh;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  color: var(--text);
  border: 1px solid var(--line);
  border-radius: 18px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  overflow: hidden;
}

.meta-modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px 12px;
  border-bottom: 1px solid var(--line);
}

.meta-modal-title-wrap {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  color: var(--accent);
}

.meta-modal-title-wrap h3 {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  color: var(--text);
}

.meta-modal-folder-sub {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--muted);
}

.meta-close-btn {
  border: none;
  background: var(--panel-strong);
  color: var(--text);
  width: 32px;
  height: 32px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.meta-search-row {
  display: flex;
  gap: 8px;
  padding: 12px 18px 8px;
}

.meta-search-input {
  flex: 1;
  min-width: 0;
}

.meta-quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 0 18px 10px;
}

.meta-error {
  margin: 0 18px 8px;
  font-size: 0.82rem;
  color: var(--err, #ef4444);
}

.meta-results-body {
  flex: 1;
  min-height: 160px;
  overflow-y: auto;
  padding: 4px 18px 18px;
}

.meta-state-box {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 32px 12px;
  color: var(--muted);
  font-size: 0.88rem;
}

.spinner-sm {
  width: 18px;
  height: 18px;
  border: 2px solid color-mix(in srgb, var(--accent) 25%, transparent);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.75s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.meta-candidate-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.meta-candidate-row {
  display: flex;
  gap: 12px;
  width: 100%;
  text-align: left;
  padding: 10px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--panel-strong);
  color: var(--text);
  cursor: pointer;
  transition:
    border-color 0.14s ease,
    background 0.14s ease;
}

.meta-candidate-row:hover:not(:disabled) {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, var(--panel-strong));
}

.meta-cand-cover {
  width: 54px;
  height: 78px;
  border-radius: 8px;
  overflow: hidden;
  flex-shrink: 0;
  background: var(--panel);
}

.meta-cand-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.meta-cand-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.meta-cand-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.meta-cand-head strong {
  font-size: 0.9rem;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meta-provider-chip {
  flex-shrink: 0;
  font-size: 0.65rem;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--accent) 18%, transparent);
  color: var(--accent);
}

.meta-cand-sub {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 0.76rem;
  color: var(--muted);
}

.meta-cand-synopsis {
  margin: 0;
  font-size: 0.78rem;
  line-height: 1.35;
  color: var(--muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
