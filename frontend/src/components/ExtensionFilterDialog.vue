<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="dialog-overlay ext-modal-overlay"
      role="dialog"
      aria-modal="true"
      :aria-label="$t('ui.extension_filters')"
      @click.self="$emit('close')"
    >
      <div
        class="ext-modal-sheet"
        :style="swipe.swipeStyle.value"
        @touchstart.passive="swipe.onTouchStart"
        @touchmove.passive="swipe.onTouchMove"
        @touchend="swipe.onTouchEnd"
        @touchcancel="swipe.onTouchCancel"
      >
        <header class="ext-modal-header">
          <button
            type="button"
            class="ext-icon-btn"
            :aria-label="$t('ui.close')"
            @click="$emit('close')"
          >
            <ArrowLeft :size="20" aria-hidden="true" />
          </button>
          <h2>{{ $t('ui.extension_filters') }}</h2>
          <button
            v-if="filters.hasCustomLangs"
            type="button"
            class="btn btn-secondary btn-sm"
            @click="filters.resetLanguages()"
          >
            {{ $t('ui.reset') }}
          </button>
        </header>

        <div class="ext-modal-body">
          <div class="ext-filter-nsfw-card">
            <div class="ext-filter-nsfw-copy">
              <span class="ext-nsfw-pill">18+</span>
              <div>
                <strong>{{ $t('ui.show_nsfw_extensions') }}</strong>
                <p>{{ $t('ui.show_nsfw_extensions_hint') }}</p>
              </div>
            </div>
            <label class="m3-switch-wrap">
              <input
                type="checkbox"
                role="switch"
                :checked="filters.showNsfw"
                data-testid="filter-nsfw-toggle"
                @change="filters.setShowNsfw(($event.target as HTMLInputElement).checked)"
              />
              <span class="m3-switch-track"></span>
            </label>
          </div>

          <h3 class="ext-filter-section-title">{{ $t('ui.active_languages') }}</h3>
          <ul class="ext-lang-list">
            <li v-for="lang in sortedLanguages" :key="lang.code" class="ext-lang-row">
              <div class="ext-lang-identity">
                <span class="ext-lang-flag" aria-hidden="true">{{ lang.flag }}</span>
                <span class="ext-lang-label">{{ lang.label }}</span>
              </div>
              <label class="m3-switch-wrap">
                <input
                  type="checkbox"
                  role="switch"
                  :checked="filters.isLangEnabled(lang.code)"
                  :data-testid="`filter-lang-${lang.code}`"
                  @change="filters.toggleLang(lang.code, allCodes)"
                />
                <span class="m3-switch-track"></span>
              </label>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { ArrowLeft } from 'lucide-vue-next'
import { useExtensionFiltersStore } from '@/stores/extensionFilters'
import { getLanguageInfo, normalizeLangCode } from '@/utils/languages'
import { language } from '@/utils/locale'
import { useSwipeDismiss } from '@/utils/swipeDismiss'

const props = defineProps<{
  open: boolean
  languages: string[]
}>()

const emit = defineEmits<{ close: [] }>()
const swipe = useSwipeDismiss(() => emit('close'))

const filters = useExtensionFiltersStore()

const COMMON_CODES = ['all', 'en', 'fr', 'es', 'de', 'it', 'pt', 'ja', 'ru', 'zh', 'ar', 'id', 'tr']

const allCodes = computed(() => {
  const userPrimary = normalizeLangCode(language.value || 'fr')
  const set = new Set<string>(['all', userPrimary, 'en', ...COMMON_CODES])
  for (const code of props.languages) {
    if (code) set.add(normalizeLangCode(code))
  }
  return Array.from(set)
})

const sortedLanguages = computed(() => {
  const userPrimary = normalizeLangCode(language.value || 'fr')
  const priority: Record<string, number> = { all: 0, [userPrimary]: 1, en: 2 }
  return allCodes.value
    .map((code) => getLanguageInfo(code))
    .sort((a, b) => {
      const pa = priority[a.code] ?? 10
      const pb = priority[b.code] ?? 10
      if (pa !== pb) return pa - pb
      return a.label.localeCompare(b.label)
    })
})
</script>

<style scoped>
.ext-modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.ext-modal-sheet {
  width: 100%;
  max-width: 460px;
  max-height: min(86vh, 720px);
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 20px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: var(--shadow);
}
.ext-modal-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
}
.ext-modal-header h2 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 600;
  flex: 1;
}
.ext-icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.ext-icon-btn:hover {
  background: var(--panel-subtle);
}
.ext-modal-body {
  padding: 14px 16px 20px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.ext-filter-nsfw-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 14px;
  background: var(--panel-strong);
  border: 1px solid var(--line);
}
.ext-filter-nsfw-copy {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.ext-filter-nsfw-copy strong {
  display: block;
  font-size: 0.92rem;
}
.ext-filter-nsfw-copy p {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--muted);
}
.ext-nsfw-pill {
  padding: 2px 6px;
  border-radius: 6px;
  border: 1.5px solid var(--red);
  color: var(--red);
  font-size: 0.74rem;
  font-weight: 700;
  flex-shrink: 0;
}
.ext-filter-section-title {
  margin: 4px 2px 0;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
}
.ext-lang-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ext-lang-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--bg-soft);
  border: 1px solid var(--line);
}
.ext-lang-identity {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.ext-lang-flag {
  font-size: 1.25rem;
  line-height: 1;
}
.ext-lang-label {
  font-size: 0.93rem;
  font-weight: 500;
}
.m3-switch-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
  flex-shrink: 0;
}
.m3-switch-wrap input {
  position: absolute;
  opacity: 0;
  width: 0;
  height: 0;
}
.m3-switch-track {
  width: 44px;
  height: 26px;
  border-radius: 9999px;
  background: var(--surface);
  border: 1.5px solid var(--muted);
  position: relative;
  transition: all 0.18s ease;
}
.m3-switch-track::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 17px;
  height: 17px;
  border-radius: 9999px;
  background: var(--muted);
  transition: all 0.18s ease;
}
.m3-switch-wrap input:checked + .m3-switch-track {
  background: var(--accent);
  border-color: var(--accent);
}
.m3-switch-wrap input:checked + .m3-switch-track::after {
  left: 21px;
  background: var(--on-accent);
}
</style>
