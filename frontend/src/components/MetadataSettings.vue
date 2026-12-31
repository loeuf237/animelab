<template>
  <section class="settings-card-pro" data-testid="metadata-settings-card">
    <div class="settings-card-header-pro">
      <div class="settings-card-icon-pro">
        <Sparkles :size="20" aria-hidden="true" />
      </div>
      <div>
        <h2 class="settings-card-title-pro">{{ $t('ui.metadata_settings_title') }}</h2>
        <p class="settings-card-sub-pro">{{ $t('ui.metadata_settings_sub') }}</p>
      </div>
    </div>

    <!-- Master switch -->
    <div class="setting-row-pro">
      <div class="setting-meta-pro">
        <label class="setting-title-pro" for="metadata-enabled-toggle">
          {{ $t('ui.metadata_enable_auto_title') }}
        </label>
        <div class="setting-desc-pro">{{ $t('ui.metadata_enable_auto_desc') }}</div>
      </div>
      <div class="setting-ctrl-pro">
        <label class="toggle-switch">
          <input
            id="metadata-enabled-toggle"
            v-model="form.enabled"
            type="checkbox"
            data-testid="metadata-enabled-toggle"
            :disabled="loading"
            @change="savePatch({ enabled: form.enabled })"
          />
          <span class="toggle-slider"></span>
        </label>
      </div>
    </div>

    <!-- Metadata Language -->
    <div class="setting-row-pro">
      <div class="setting-meta-pro">
        <label class="setting-title-pro" for="metadata-lang-select">
          {{ $t('ui.metadata_language_title') }}
        </label>
        <div class="setting-desc-pro">{{ $t('ui.metadata_language_desc') }}</div>
      </div>
      <div class="setting-ctrl-pro">
        <select
          id="metadata-lang-select"
          v-model="form.preferredLanguage"
          class="input-premium setting-select-pro"
          data-testid="metadata-lang-select"
          :disabled="loading || !form.enabled"
          @change="savePatch({ preferredLanguage: form.preferredLanguage })"
        >
          <option value="auto">{{ $t('ui.metadata_language_auto') }}</option>
          <option v-for="loc in i18nStore.languages" :key="loc.code" :value="loc.code">
            {{ loc.nativeName }}
          </option>
        </select>
      </div>
    </div>

    <!-- Anti-spoiler toggle -->
    <div class="setting-row-pro">
      <div class="setting-meta-pro">
        <label class="setting-title-pro" for="metadata-antispoiler-toggle">
          {{ $t('ui.metadata_antispoiler_title') }}
        </label>
        <div class="setting-desc-pro">{{ $t('ui.metadata_antispoiler_desc') }}</div>
      </div>
      <div class="setting-ctrl-pro">
        <label class="toggle-switch">
          <input
            id="metadata-antispoiler-toggle"
            v-model="form.antiSpoiler"
            type="checkbox"
            data-testid="metadata-antispoiler-toggle"
            :disabled="loading || !form.enabled"
            @change="savePatch({ antiSpoiler: form.antiSpoiler })"
          />
          <span class="toggle-slider"></span>
        </label>
      </div>
    </div>

    <!-- Optional TMDB API Key -->
    <div class="setting-row-pro metadata-tmdb-row">
      <div class="setting-meta-pro">
        <div class="metadata-tmdb-title-line">
          <label class="setting-title-pro" for="metadata-tmdb-key-input">
            {{ $t('ui.metadata_tmdb_key_title') }}
          </label>
          <span
            class="metadata-status-pill"
            :class="form.hasTmdbApiKey ? 'is-active' : 'is-free'"
            data-testid="metadata-tmdb-status"
          >
            {{
              form.hasTmdbApiKey
                ? $t('ui.metadata_tmdb_active_badge', { p0: form.tmdbKeyPreview || '••••' })
                : $t('ui.metadata_free_mode_badge')
            }}
          </span>
        </div>
        <div class="setting-desc-pro">{{ $t('ui.metadata_tmdb_key_desc') }}</div>
      </div>
      <form class="metadata-tmdb-controls" @submit.prevent="saveTmdbKey">
        <input
          id="metadata-tmdb-key-input"
          v-model="tmdbKeyDraft"
          type="password"
          autocomplete="off"
          spellcheck="false"
          class="input-premium metadata-tmdb-input"
          :placeholder="$t('ui.metadata_tmdb_key_placeholder')"
          data-testid="metadata-tmdb-key-input"
          :disabled="savingKey || !form.enabled"
        />
        <button
          type="submit"
          class="btn btn-primary btn-sm"
          :disabled="savingKey || !tmdbKeyDraft.trim() || !form.enabled"
          data-testid="metadata-tmdb-save-btn"
        >
          {{ $t('ui.save') }}
        </button>
        <button
          v-if="form.hasTmdbApiKey && !form.tmdbFromEnv"
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="savingKey"
          data-testid="metadata-tmdb-clear-btn"
          @click="clearTmdbKey"
        >
          {{ $t('ui.clear') }}
        </button>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import { useI18nStore } from '@/stores/i18n'
import { useNotifications } from '@/stores/notifications'

const { t: tUi } = useI18n()
const i18nStore = useI18nStore()
const notifications = useNotifications()

const loading = ref(true)
const savingKey = ref(false)
const tmdbKeyDraft = ref('')

const form = reactive({
  enabled: true,
  hasTmdbApiKey: false,
  tmdbKeyPreview: '',
  tmdbFromEnv: false,
  preferredLanguage: 'auto',
  antiSpoiler: false,
})

function syncFromResponse(res: {
  enabled?: boolean
  hasTmdbApiKey?: boolean
  tmdbKeyPreview?: string
  tmdbFromEnv?: boolean
  preferredLanguage?: string
  antiSpoiler?: boolean
}) {
  form.enabled = res.enabled !== false
  form.hasTmdbApiKey = Boolean(res.hasTmdbApiKey)
  form.tmdbKeyPreview = String(res.tmdbKeyPreview || '')
  form.tmdbFromEnv = Boolean(res.tmdbFromEnv)
  form.preferredLanguage = String(res.preferredLanguage || 'auto')
  form.antiSpoiler = Boolean(res.antiSpoiler)
  try {
    globalThis.localStorage?.setItem('animelab_metadata_antispoiler', form.antiSpoiler ? '1' : '0')
  } catch {
    /* ignore storage failures */
  }
}

async function loadSettings() {
  loading.value = true
  try {
    const res = await api.getMetadataSettings()
    syncFromResponse(res)
  } catch {
    /* keep defaults if backend unavailable */
  } finally {
    loading.value = false
  }
}

async function savePatch(patch: {
  enabled?: boolean
  preferredLanguage?: string
  antiSpoiler?: boolean
}) {
  try {
    const res = await api.updateMetadataSettings(patch)
    syncFromResponse(res)
    notifications.notify(tUi('ui.metadata_settings_saved'), 'success')
  } catch (err) {
    notifications.notify(
      err instanceof Error ? err.message : tUi('ui.metadata_settings_save_error'),
      'error',
    )
    void loadSettings()
  }
}

async function saveTmdbKey() {
  const clean = tmdbKeyDraft.value.trim()
  if (!clean || savingKey.value) return
  savingKey.value = true
  try {
    const res = await api.updateMetadataSettings({ tmdbApiKey: clean })
    syncFromResponse(res)
    tmdbKeyDraft.value = ''
    notifications.notify(tUi('ui.metadata_settings_saved'), 'success')
  } catch (err) {
    notifications.notify(
      err instanceof Error ? err.message : tUi('ui.metadata_settings_save_error'),
      'error',
    )
  } finally {
    savingKey.value = false
  }
}

async function clearTmdbKey() {
  if (savingKey.value) return
  savingKey.value = true
  try {
    const res = await api.updateMetadataSettings({ tmdbApiKey: '' })
    syncFromResponse(res)
    tmdbKeyDraft.value = ''
    notifications.notify(tUi('ui.metadata_settings_saved'), 'success')
  } catch (err) {
    notifications.notify(
      err instanceof Error ? err.message : tUi('ui.metadata_settings_save_error'),
      'error',
    )
  } finally {
    savingKey.value = false
  }
}

onMounted(() => {
  void loadSettings()
})
</script>

<style scoped>
.metadata-tmdb-row {
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
}

.metadata-tmdb-title-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.metadata-status-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.01em;
}

.metadata-status-pill.is-active {
  background: color-mix(in srgb, #10b981 18%, transparent);
  color: #10b981;
  border: 1px solid color-mix(in srgb, #10b981 36%, transparent);
}

.metadata-status-pill.is-free {
  background: color-mix(in srgb, var(--accent) 14%, transparent);
  color: var(--accent);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
}

.metadata-tmdb-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.metadata-tmdb-input {
  flex: 1 1 220px;
  min-width: 0;
}
</style>
