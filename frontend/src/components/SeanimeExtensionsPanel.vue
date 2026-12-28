<template>
  <section class="seanime-panel" data-testid="seanime-extensions-panel">
    <!-- Compact Anikku-style Status & Actions Bar -->
    <header class="seanime-status-bar">
      <div class="seanime-status-info">
        <div class="seanime-title-row">
          <h2>{{ $t('ui.seanime_extensions') }}</h2>
          <span
            class="seanime-engine-pill"
            :class="{ ok: runtimeAvailable, warn: !runtimeAvailable }"
            data-testid="seanime-engine-badge"
          >
            {{
              runtimeAvailable
                ? engine === 'android-webview'
                  ? $t('ui.android_webview_engine')
                  : $t('ui.v8_engine_mini_racer')
                : $t('ui.js_engine_unavailable')
            }}
          </span>
        </div>
      </div>

      <div class="seanime-global-actions">
        <button
          type="button"
          class="anikku-seanime-icon-btn"
          :disabled="isCheckingUpdates"
          :title="isCheckingUpdates ? $t('ui.checking') : $t('ui.check_for_updates')"
          :aria-label="$t('ui.check_for_updates')"
          data-testid="seanime-check-updates"
          @click="handleCheckUpdates"
        >
          <RefreshCw :size="17" :class="{ 'spin-icon': isCheckingUpdates }" aria-hidden="true" />
        </button>
        <button
          v-if="updatesCount > 0"
          type="button"
          class="btn btn-primary btn-sm"
          :disabled="isUpdatingAll"
          data-testid="seanime-update-all"
          @click="handleUpdateAll"
        >
          <Download :size="14" />
          {{ $t('ui.update_all') }} ({{ updatesCount }})
        </button>
      </div>
    </header>

    <!-- Repositories & Marketplace importer -->
    <details
      class="extension-management"
      :open="repositories.length === 0"
      data-testid="seanime-repositories-details"
    >
      <summary>
        {{ $t('ui.seanime_repositories_marketplaces') }} ({{ repositories.length }})
      </summary>

      <div class="glass-panel seanime-import-card">
        <form class="seanime-import-row" @submit.prevent="handleImportRepo">
          <input
            v-model="repoUrl"
            type="url"
            class="input-premium seanime-url-input"
            :placeholder="$t('ui.marketplace_main_json_url_urls_repo_or_manifest')"
            aria-label="URL du dépôt ou Marketplace Seanime"
            data-testid="seanime-repo-url-input"
          />
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="isImporting || !repoUrl.trim()"
            data-testid="seanime-import-repo-btn"
          >
            <Download :size="15" />
            {{ isImporting ? $t('ui.importing') : $t('ui.import_repository') }}
          </button>
        </form>

        <form
          class="seanime-import-row seanime-manifest-row"
          @submit.prevent="handleInstallManifest"
        >
          <input
            v-model="manifestUrl"
            type="url"
            class="input-premium seanime-url-input"
            :placeholder="$t('ui.install_directly_from_a_manifest_url_json')"
            aria-label="URL de manifeste Seanime"
            data-testid="seanime-manifest-url-input"
          />
          <button
            type="submit"
            class="btn btn-secondary"
            :disabled="isInstallingManifest || !manifestUrl.trim()"
            data-testid="seanime-install-manifest-btn"
          >
            {{ isInstallingManifest ? $t('ui.installing_2') : $t('ui.install_manifest') }}
          </button>
        </form>

        <div
          v-if="repositories.length === 0 && !hasDemoCatalog"
          class="seanime-demo-banner"
          data-testid="seanime-demo-banner"
        >
          <div class="seanime-demo-copy">
            <strong>{{ $t('ui.demo_catalog_title') }}</strong>
            <p>{{ $t('ui.demo_catalog_desc') }}</p>
          </div>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="isInstallingDemo"
            data-testid="seanime-install-demo-btn"
            @click="handleInstallDemoCatalog"
          >
            <Download :size="14" aria-hidden="true" />
            {{
              isInstallingDemo
                ? $t('ui.demo_catalog_installing')
                : $t('ui.demo_catalog_install_btn')
            }}
          </button>
        </div>

        <div v-if="repositories.length > 0" class="seanime-repo-list">
          <div
            v-for="repo in repositories"
            :key="repo.id"
            class="seanime-repo-item"
            :data-testid="`seanime-repo-${repo.id}`"
          >
            <div class="seanime-repo-meta">
              <div class="seanime-repo-title">
                <strong>{{ repo.name }}</strong>
                <span class="seanime-pill">{{ repoKindLabel(repo.kind) }}</span>
                <span class="seanime-pill">
                  {{ repo.extension_count }} {{ $t('ui.ext') }} · {{ repo.installed_count }}
                  {{ $t('ui.inst') }}
                </span>
              </div>
              <small class="seanime-repo-url">{{ repo.url }}</small>
              <small v-if="repo.last_error" class="seanime-error-text">{{ repo.last_error }}</small>
            </div>
            <div class="seanime-repo-actions">
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                @click="handleToggleRepo(repo, !repo.is_active)"
              >
                {{ repo.is_active ? $t('ui.active') : $t('ui.inactive') }}
              </button>
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                :title="$t('ui.refresh_repository')"
                @click="handleRefreshRepo(repo.id)"
              >
                <RefreshCw :size="14" />
              </button>
              <button
                type="button"
                class="btn btn-secondary btn-sm danger-btn"
                :title="$t('ui.delete_repository')"
                @click="handleDeleteRepo(repo.id)"
              >
                <Trash2 :size="14" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </details>

    <!-- Search & filter toolbar -->
    <div class="seanime-toolbar">
      <label class="explorer-search seanime-search-label">
        <span>{{ $t('ui.search_seanime') }}</span>
        <div class="seanime-search-box">
          <Search :size="15" class="seanime-search-icon" />
          <input
            v-model="searchQuery"
            type="search"
            class="input-premium"
            :placeholder="$t('ui.name_id_author_or_description')"
            data-testid="seanime-search-input"
          />
        </div>
      </label>

      <div class="seanime-filter-group">
        <div class="seanime-tabs" role="tablist">
          <button
            type="button"
            class="tab-btn"
            :class="{ active: viewFilter === 'streaming' }"
            data-testid="seanime-filter-streaming"
            @click="viewFilter = 'streaming'"
          >
            {{ $t('ui.video_streaming') }} ({{ streamingCount }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: viewFilter === 'installed' }"
            data-testid="seanime-filter-installed"
            @click="viewFilter = 'installed'"
          >
            {{ $t('ui.installed') }} ({{ installedCount }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: viewFilter === 'updates' }"
            data-testid="seanime-filter-updates"
            @click="viewFilter = 'updates'"
          >
            {{ $t('ui.updates') }} ({{ updatesCount }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: viewFilter === 'all' }"
            data-testid="seanime-filter-all"
            @click="viewFilter = 'all'"
          >
            {{ $t('ui.full_catalog') }} ({{ extensions.length }})
          </button>
        </div>

        <select
          v-model="langFilter"
          class="input-premium seanime-lang-select"
          aria-label="Filtrer par langue"
          data-testid="seanime-lang-filter"
        >
          <option value="all">{{ $t('ui.all_languages') }}</option>
          <option v-for="code in availableLanguages" :key="code" :value="code">
            {{ code.toUpperCase() }}
          </option>
        </select>
      </div>
    </div>

    <!-- Loading & empty state -->
    <div v-if="isLoading && extensions.length === 0" class="seanime-empty-state">
      {{ $t('ui.loading_seanime_catalog') }}
    </div>
    <div v-else-if="filteredExtensions.length === 0" class="glass-panel seanime-empty-state">
      <p v-if="extensions.length === 0">
        {{ $t('ui.no_seanime_repository_imported') }}
      </p>
      <p v-else>{{ $t('ui.no_seanime_extensions_match_these_filters') }}</p>
    </div>

    <!-- Extensions list (Anikku compact single-line rows) -->
    <div v-else class="seanime-ext-list" data-testid="seanime-extension-list">
      <article
        v-for="ext in visibleExtensions"
        :key="`${ext.repo_id}:${ext.ext_id}`"
        class="seanime-ext-card"
        :class="{ 'is-torrent-disabled': isTorrentSeanime(ext) }"
        :aria-disabled="isTorrentSeanime(ext) ? 'true' : undefined"
        :data-testid="`seanime-ext-${ext.ext_id}`"
        @click="isTorrentSeanime(ext) ? notifyComingSoon() : undefined"
      >
        <div class="seanime-ext-main">
          <div class="seanime-ext-avatar">
            <img
              v-if="ext.icon_url && !brokenIcons.has(ext.ext_id)"
              :src="ext.icon_url"
              :alt="ext.name"
              loading="lazy"
              @error="brokenIcons.add(ext.ext_id)"
            />
            <span v-else>{{ initials(ext.name) }}</span>
          </div>

          <div class="seanime-ext-body">
            <h4 class="seanime-ext-title" :title="ext.name">{{ ext.name }}</h4>
            <p class="seanime-ext-subline">
              <span>{{ getLanguageInfo(ext.lang).flag }}</span>
              <span>{{ getLanguageInfo(ext.lang).label }}</span>
              <span>•</span>
              <span :class="{ 'seanime-upgrade': ext.has_update }">
                v{{ ext.installed_version || ext.version }}
                <template v-if="ext.has_update"> → v{{ ext.available_version }}</template>
              </span>
              <span v-if="ext.repo_name" class="seanime-ext-repo">• {{ ext.repo_name }}</span>
              <span v-if="ext.needs_config && ext.installed" class="seanime-inline-warn">
                • {{ $t('ui.config_required') }}
              </span>
            </p>
          </div>

          <div class="seanime-ext-actions">
            <template v-if="isTorrentSeanime(ext)">
              <button
                type="button"
                class="anikku-seanime-icon-btn is-torrent-btn"
                :title="$t('ui.coming_soon')"
                :aria-label="$t('ui.coming_soon')"
                aria-disabled="true"
                :data-testid="`seanime-torrent-${ext.ext_id}`"
                @click.stop="notifyComingSoon()"
              >
                <Download :size="18" aria-hidden="true" />
              </button>
            </template>
            <template v-else>
              <button
                v-if="ext.website"
                type="button"
                class="anikku-seanime-icon-btn"
                :title="$t('ui.website')"
                :aria-label="$t('ui.website')"
                @click="openWebsite(ext.website)"
              >
                <Globe :size="17" aria-hidden="true" />
              </button>

              <template v-if="!ext.supported">
                <span
                  class="seanime-non-exec-badge"
                  data-testid="seanime-non-executable-badge"
                  :title="$t('ui.only_seanime_extensions_of_type_onlinestream_pro')"
                >
                  {{ $t('ui.non_executable_streaming_only') }}
                </span>
              </template>
              <template v-else-if="!ext.installed">
                <button
                  type="button"
                  class="anikku-seanime-icon-btn is-accent"
                  :disabled="busyIds.has(ext.ext_id) || !runtimeAvailable"
                  :title="busyIds.has(ext.ext_id) ? $t('ui.installing_2') : $t('ui.install')"
                  :aria-label="$t('ui.install')"
                  :data-testid="`seanime-install-${ext.ext_id}`"
                  @click="handleInstallExtension(ext)"
                >
                  <Download :size="18" aria-hidden="true" />
                </button>
              </template>
              <template v-else>
                <button
                  type="button"
                  class="seanime-toggle-pill"
                  :class="{ active: ext.enabled }"
                  :disabled="busyIds.has(ext.ext_id)"
                  :data-testid="`seanime-toggle-${ext.ext_id}`"
                  @click="handleToggleExtension(ext, !ext.enabled)"
                >
                  {{ ext.enabled ? $t('ui.enabled') : $t('ui.disabled') }}
                </button>

                <button
                  v-if="(ext.user_config?.fields?.length || 0) > 0"
                  type="button"
                  class="anikku-seanime-icon-btn"
                  :title="$t('ui.configure')"
                  :aria-label="$t('ui.configure')"
                  :data-testid="`seanime-config-${ext.ext_id}`"
                  @click="openConfigModal(ext)"
                >
                  <Settings2 :size="18" aria-hidden="true" />
                </button>

                <button
                  type="button"
                  class="anikku-seanime-icon-btn"
                  :disabled="busyIds.has(ext.ext_id)"
                  :title="$t('ui.test')"
                  :aria-label="$t('ui.test')"
                  :data-testid="`seanime-diagnose-${ext.ext_id}`"
                  @click="handleDiagnoseExtension(ext)"
                >
                  <Zap :size="16" aria-hidden="true" />
                </button>

                <button
                  v-if="ext.has_update"
                  type="button"
                  class="anikku-seanime-icon-btn is-accent"
                  :disabled="busyIds.has(ext.ext_id)"
                  :title="$t('ui.update')"
                  :aria-label="$t('ui.update')"
                  :data-testid="`seanime-update-${ext.ext_id}`"
                  @click="handleUpdateExtension(ext)"
                >
                  <Download :size="17" aria-hidden="true" />
                </button>

                <button
                  type="button"
                  class="anikku-seanime-icon-btn is-danger"
                  :disabled="busyIds.has(ext.ext_id)"
                  :title="$t('ui.uninstall')"
                  :aria-label="$t('ui.uninstall')"
                  :data-testid="`seanime-uninstall-${ext.ext_id}`"
                  @click="handleUninstallExtension(ext)"
                >
                  <Trash2 :size="16" aria-hidden="true" />
                </button>
              </template>
            </template>
          </div>
        </div>

        <p v-if="ext.last_error" class="seanime-error-text">{{ ext.last_error }}</p>
      </article>

      <div v-if="filteredExtensions.length > visibleLimit" class="seanime-load-more">
        <button type="button" class="btn btn-secondary" @click="visibleLimit += 60">
          {{ $t('ui.show_more') }} ({{ filteredExtensions.length - visibleLimit }}
          {{ $t('ui.remaining') }})
        </button>
      </div>
    </div>

    <!-- UserConfig Modal -->
    <Teleport to="body">
      <div
        v-if="configModal"
        class="seanime-modal-backdrop"
        role="dialog"
        aria-modal="true"
        data-testid="seanime-config-modal"
        @click.self="configModal = null"
      >
        <div
          class="seanime-modal"
          :style="configSwipe.swipeStyle.value"
          @touchstart.passive="configSwipe.onTouchStart"
          @touchmove.passive="configSwipe.onTouchMove"
          @touchend="configSwipe.onTouchEnd"
          @touchcancel="configSwipe.onTouchCancel"
        >
          <div class="seanime-modal-handle" aria-hidden="true"></div>
          <header class="seanime-modal-header">
            <h3>{{ $t('ui.settings_2') }} {{ configModal.name }}</h3>
            <button type="button" class="btn btn-secondary btn-sm" @click="configModal = null">
              <X :size="16" />
            </button>
          </header>
          <form class="seanime-config-form" @submit.prevent="saveConfig">
            <div
              v-for="field in configModal.schema.fields || []"
              :key="field.name"
              class="seanime-config-field"
            >
              <label :for="`cfg-${field.name}`">{{ field.label }}</label>
              <select
                v-if="field.type === 'select'"
                :id="`cfg-${field.name}`"
                v-model="configValues[field.name]"
                class="input-premium"
              >
                <option v-for="opt in field.options || []" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </select>
              <label v-else-if="field.type === 'switch'" class="seanime-switch-row">
                <input
                  :id="`cfg-${field.name}`"
                  type="checkbox"
                  :checked="configValues[field.name] === 'true'"
                  @change="
                    configValues[field.name] = ($event.target as HTMLInputElement).checked
                      ? 'true'
                      : 'false'
                  "
                />
                <span>{{ $t('ui.enabled_2') }}</span>
              </label>
              <input
                v-else
                :id="`cfg-${field.name}`"
                v-model="configValues[field.name]"
                type="text"
                class="input-premium"
                :placeholder="field.default || ''"
              />
            </div>
            <div class="seanime-modal-footer">
              <button type="button" class="btn btn-secondary" @click="configModal = null">
                {{ $t('ui.cancel') }}
              </button>
              <button
                type="submit"
                class="btn btn-primary"
                :disabled="isSavingConfig"
                data-testid="seanime-config-save"
              >
                {{ isSavingConfig ? $t('ui.saving_2') : $t('ui.save') }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </Teleport>

    <!-- Diagnose Result Modal -->
    <Teleport to="body">
      <div
        v-if="diagnoseResult"
        class="seanime-modal-backdrop"
        role="dialog"
        aria-modal="true"
        data-testid="seanime-diagnose-modal"
        @click.self="diagnoseResult = null"
      >
        <div
          class="seanime-modal"
          :style="diagnoseSwipe.swipeStyle.value"
          @touchstart.passive="diagnoseSwipe.onTouchStart"
          @touchmove.passive="diagnoseSwipe.onTouchMove"
          @touchend="diagnoseSwipe.onTouchEnd"
          @touchcancel="diagnoseSwipe.onTouchCancel"
        >
          <div class="seanime-modal-handle" aria-hidden="true"></div>
          <header class="seanime-modal-header">
            <h3>{{ $t('ui.diagnostics_2') }} {{ diagnoseResult.extension_id }}</h3>
            <button type="button" class="btn btn-secondary btn-sm" @click="diagnoseResult = null">
              <X :size="16" />
            </button>
          </header>
          <div class="seanime-diagnose-body">
            <p>
              <strong>{{ $t('ui.status') }}</strong>
              {{ diagnoseResult.ok ? $t('ui.ok') : $t('ui.failed') }} ·
              <strong>{{ $t('ui.engine') }}</strong> {{ diagnoseResult.engine }} ·
              <strong>{{ $t('ui.duration') }}</strong> {{ diagnoseResult.duration_ms }} ms
            </p>
            <p>
              <strong>{{ $t('ui.js_ts_compilation') }}</strong>
              {{ diagnoseResult.syntax_ok ? $t('ui.ok') : $t('ui.failed') }}
            </p>
            <p v-if="diagnoseResult.settings">
              <strong>{{ $t('ui.detected_servers') }}</strong>
              {{ diagnoseResult.settings.episodeServers.join(', ') || '—' }}
            </p>
            <p>
              <strong>{{ $t('ui.search_results_2') }}</strong>
              {{ diagnoseResult.search_count }} · <strong>{{ $t('ui.episodes') }}</strong>
              {{ diagnoseResult.episode_count }} · <strong>{{ $t('ui.video_streams') }}</strong>
              {{ diagnoseResult.stream_count }}
            </p>
            <p v-if="diagnoseResult.sample_titles?.length">
              <strong>{{ $t('ui.samples') }}</strong> {{ diagnoseResult.sample_titles.join(' · ') }}
            </p>
            <p v-if="diagnoseResult.error" class="seanime-error-text">
              {{ diagnoseResult.error }}
            </p>
          </div>
          <div class="seanime-modal-footer">
            <button type="button" class="btn btn-primary" @click="diagnoseResult = null">
              {{ $t('ui.close') }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { Download, Globe, RefreshCw, Search, Settings2, Trash2, X, Zap } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useAnimeStore } from '@/stores/anime'
import { useNotifications } from '@/stores/notifications'
import { useVerificationStore } from '@/stores/verification'
import { getLanguageInfo } from '@/utils/languages'
import { useSwipeDismiss } from '@/utils/swipeDismiss'
import type {
  SeanimeConfigResponse,
  SeanimeDiagnoseResult,
  SeanimeExtension,
  SeanimeRepository,
} from '@/types/extensions'

import { useI18n } from 'vue-i18n'

const { t } = useI18n()

const animeStore = useAnimeStore()
const notifications = useNotifications()
const verification = useVerificationStore()

function openWebsite(url?: string | null) {
  if (!url) return
  if (verification.canOpenWebView) {
    void verification.openWebView(url)
  } else {
    window.open(url, '_blank', 'noopener,noreferrer')
  }
}

const runtimeAvailable = ref(true)
const engine = ref('mini-racer')
const extensions = ref<SeanimeExtension[]>([])
const repositories = ref<SeanimeRepository[]>([])
const isLoading = ref(false)
const isImporting = ref(false)
const isInstallingManifest = ref(false)
const isCheckingUpdates = ref(false)
const isUpdatingAll = ref(false)
const isSavingConfig = ref(false)

const repoUrl = ref('')
const manifestUrl = ref('')
const searchQuery = ref('')
const viewFilter = ref<'streaming' | 'installed' | 'updates' | 'all'>('streaming')
const langFilter = ref('all')
const visibleLimit = ref(60)

const busyIds = reactive(new Set<string>())
const brokenIcons = reactive(new Set<string>())

const configModal = ref<SeanimeConfigResponse | null>(null)
const configValues = ref<Record<string, string>>({})
const diagnoseResult = ref<SeanimeDiagnoseResult | null>(null)
const configSwipe = useSwipeDismiss(() => {
  configModal.value = null
})
const diagnoseSwipe = useSwipeDismiss(() => {
  diagnoseResult.value = null
})

const streamingCount = computed(() => extensions.value.filter((ext) => ext.supported).length)
const installedCount = computed(() => extensions.value.filter((ext) => ext.installed).length)
const updatesCount = computed(
  () => extensions.value.filter((ext) => ext.installed && ext.has_update).length,
)

const availableLanguages = computed(() => {
  const langs = new Set<string>()
  for (const ext of extensions.value) {
    if (ext.lang) langs.add(ext.lang.toLowerCase())
  }
  return Array.from(langs).sort()
})

const filteredExtensions = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  const lang = langFilter.value.toLowerCase()
  return extensions.value.filter((ext) => {
    if (viewFilter.value === 'streaming' && !ext.supported) return false
    if (viewFilter.value === 'installed' && !ext.installed) return false
    if (viewFilter.value === 'updates' && !(ext.installed && ext.has_update)) return false
    if (lang !== 'all' && (ext.lang || '').toLowerCase() !== lang) return false
    if (q) {
      const hay = `${ext.name} ${ext.ext_id} ${ext.author} ${ext.description}`.toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })
})

const visibleExtensions = computed(() => filteredExtensions.value.slice(0, visibleLimit.value))

function isTorrentSeanime(ext: SeanimeExtension): boolean {
  return ext.ext_type === 'anime-torrent-provider'
}

function notifyComingSoon() {
  notifications.notify(t('ui.coming_soon'), 'info', undefined, 1000)
}

function initials(name: string): string {
  const words = (name || '?').trim().split(/\s+/)
  return words
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || '')
    .join('')
}

function repoKindLabel(kind: string): string {
  if (kind === 'marketplace') return 'Marketplace'
  if (kind === 'repository') return t('ui.repository')
  return 'Manifeste'
}

async function loadCatalog(silent = false) {
  if (!silent && extensions.value.length === 0) isLoading.value = true
  try {
    const res = await api.getSeanimeExtensions()
    runtimeAvailable.value = res.runtime_available
    engine.value = res.engine
    extensions.value = res.extensions || []
    repositories.value = res.repositories || []
  } catch (err: any) {
    if (!silent) {
      notifications.notify(err?.message || 'Erreur lors du chargement Seanime.', 'error')
    }
  } finally {
    isLoading.value = false
  }
}

async function handleImportRepo() {
  const target = repoUrl.value.trim()
  if (!target) return
  isImporting.value = true
  try {
    const res = await api.importSeanimeRepository(target)
    await loadCatalog(true)
    notifications.notify(
      `Dépôt « ${res.repo.name} » importé (${res.count} extensions, ${res.executable_count} streaming).`,
      'success',
    )
  } catch (err: any) {
    notifications.notify(err?.message || "Échec de l'importation Seanime.", 'error')
  } finally {
    isImporting.value = false
  }
}

const DEMO_CATALOG_MANIFEST_URL = 'https://getanimelab.pages.dev/demo/open-animation.json'
const isInstallingDemo = ref(false)
const hasDemoCatalog = computed(() =>
  extensions.value.some((ext) => ext.ext_id === 'open-animation-demo' && ext.installed),
)

async function handleInstallDemoCatalog() {
  if (isInstallingDemo.value) return
  isInstallingDemo.value = true
  try {
    const ext = await api.installSeanimeManifest(DEMO_CATALOG_MANIFEST_URL, true)
    animeStore.homeFeed = null
    await loadCatalog(true)
    notifications.notify(`${ext.name} — OK`, 'success')
  } catch (err: any) {
    notifications.notify(err?.message || "Échec de l'installation du catalogue de démo.", 'error')
  } finally {
    isInstallingDemo.value = false
  }
}

async function handleInstallManifest() {
  const target = manifestUrl.value.trim()
  if (!target) return
  isInstallingManifest.value = true
  try {
    const ext = await api.installSeanimeManifest(target, true)
    manifestUrl.value = ''
    animeStore.homeFeed = null
    await loadCatalog(true)
    notifications.notify(`${ext.name} installée et activée.`, 'success')
  } catch (err: any) {
    notifications.notify(err?.message || "Échec de l'installation du manifeste.", 'error')
  } finally {
    isInstallingManifest.value = false
  }
}

async function handleToggleRepo(repo: SeanimeRepository, enabled: boolean) {
  try {
    await api.toggleSeanimeRepository(repo.id, enabled)
    animeStore.homeFeed = null
    await loadCatalog(true)
  } catch (err: any) {
    notifications.notify(err?.message || 'Erreur lors de la mise à jour du dépôt.', 'error')
  }
}

async function handleRefreshRepo(repoId: number) {
  try {
    await api.refreshSeanimeRepositories(repoId)
    await loadCatalog(true)
    notifications.notify('Dépôt Seanime actualisé.', 'success')
  } catch (err: any) {
    notifications.notify(err?.message || "Échec de l'actualisation.", 'error')
  }
}

async function handleDeleteRepo(repoId: number) {
  try {
    await api.deleteSeanimeRepository(repoId)
    animeStore.homeFeed = null
    await loadCatalog(true)
    notifications.notify('Dépôt Seanime supprimé.', 'info')
  } catch (err: any) {
    notifications.notify(err?.message || 'Erreur lors de la suppression.', 'error')
  }
}

async function handleInstallExtension(ext: SeanimeExtension) {
  busyIds.add(ext.ext_id)
  try {
    const res = await api.installSeanimeExtension(ext.ext_id, { repoId: ext.repo_id, enable: true })
    animeStore.homeFeed = null
    await loadCatalog(true)
    notifications.notify(`${res.name} installée et activée.`, 'success')
  } catch (err: any) {
    notifications.notify(err?.message || "Échec de l'installation Seanime.", 'error')
    await loadCatalog(true)
  } finally {
    busyIds.delete(ext.ext_id)
  }
}

async function handleToggleExtension(ext: SeanimeExtension, enabled: boolean) {
  busyIds.add(ext.ext_id)
  try {
    await api.toggleSeanimeExtension(ext.ext_id, enabled)
    animeStore.homeFeed = null
    await loadCatalog(true)
    notifications.notify(`${ext.name} ${enabled ? 'activée' : 'désactivée'}.`, 'success')
  } catch (err: any) {
    notifications.notify(err?.message || "Échec de la bascule d'état.", 'error')
  } finally {
    busyIds.delete(ext.ext_id)
  }
}

async function handleUninstallExtension(ext: SeanimeExtension) {
  busyIds.add(ext.ext_id)
  try {
    await api.uninstallSeanimeExtension(ext.ext_id)
    animeStore.homeFeed = null
    await loadCatalog(true)
    notifications.notify(`${ext.name} désinstallée.`, 'info')
  } catch (err: any) {
    notifications.notify(err?.message || 'Erreur lors de la désinstallation.', 'error')
  } finally {
    busyIds.delete(ext.ext_id)
  }
}

async function handleUpdateExtension(ext: SeanimeExtension) {
  busyIds.add(ext.ext_id)
  try {
    const updated = await api.updateSeanimeExtension(ext.ext_id)
    await loadCatalog(true)
    notifications.notify(`${updated.name} mise à jour en v${updated.installed_version}.`, 'success')
  } catch (err: any) {
    notifications.notify(err?.message || 'Erreur lors de la mise à jour.', 'error')
  } finally {
    busyIds.delete(ext.ext_id)
  }
}

async function handleCheckUpdates() {
  isCheckingUpdates.value = true
  try {
    const res = await api.checkSeanimeUpdates()
    await loadCatalog(true)
    notifications.notify(
      res.count > 0
        ? `${res.count} mise(s) à jour Seanime disponible(s).`
        : 'Toutes vos extensions Seanime sont à jour.',
      res.count > 0 ? 'info' : 'success',
    )
    if (res.count > 0) viewFilter.value = 'updates'
  } catch (err: any) {
    notifications.notify(err?.message || 'Erreur lors de la vérification.', 'error')
  } finally {
    isCheckingUpdates.value = false
  }
}

async function handleUpdateAll() {
  isUpdatingAll.value = true
  try {
    const res = await api.updateAllSeanimeExtensions()
    await loadCatalog(true)
    notifications.notify(`${res.updated.length} extension(s) mise(s) à jour.`, 'success')
  } catch (err: any) {
    notifications.notify(err?.message || 'Erreur lors de la mise à jour globale.', 'error')
  } finally {
    isUpdatingAll.value = false
  }
}

async function openConfigModal(ext: SeanimeExtension) {
  try {
    const cfg = await api.getSeanimeExtensionConfig(ext.ext_id)
    configValues.value = { ...(cfg.values || {}) }
    configModal.value = cfg
  } catch (err: any) {
    notifications.notify(err?.message || 'Impossible de charger la configuration.', 'error')
  }
}

async function saveConfig() {
  if (!configModal.value) return
  isSavingConfig.value = true
  try {
    await api.saveSeanimeExtensionConfig(configModal.value.ext_id, configValues.value)
    await loadCatalog(true)
    notifications.notify(`Configuration enregistrée pour ${configModal.value.name}.`, 'success')
    configModal.value = null
  } catch (err: any) {
    notifications.notify(err?.message || "Erreur lors de l'enregistrement.", 'error')
  } finally {
    isSavingConfig.value = false
  }
}

async function handleDiagnoseExtension(ext: SeanimeExtension) {
  busyIds.add(ext.ext_id)
  try {
    diagnoseResult.value = await api.diagnoseSeanimeExtension(ext.ext_id)
    await loadCatalog(true)
  } catch (err: any) {
    notifications.notify(err?.message || 'Diagnostic Seanime échoué.', 'error')
  } finally {
    busyIds.delete(ext.ext_id)
  }
}

onMounted(() => {
  void loadCatalog()
})
</script>

<style scoped>
.seanime-panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.seanime-status-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 2px 2px 6px;
}
.seanime-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 4px;
}
.seanime-title-row h2 {
  margin: 0;
  font-size: 1.15rem;
}
.seanime-subtitle {
  margin: 0;
  color: var(--muted);
  font-size: 0.9rem;
}
.seanime-global-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.seanime-engine-pill,
.seanime-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 600;
  background: var(--panel);
  border: 1px solid var(--line);
  color: var(--text);
}
.seanime-engine-pill.ok,
.seanime-pill.ok {
  color: #16a34a;
  border-color: rgba(22, 163, 74, 0.35);
}
.seanime-engine-pill.warn,
.seanime-pill.warn {
  color: #d97706;
  border-color: rgba(217, 119, 6, 0.4);
}
.seanime-pill.muted {
  color: var(--muted);
}
.seanime-import-card {
  padding: 16px;
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.seanime-import-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.seanime-url-input {
  flex: 1;
  min-width: min(280px, 100%);
}
.seanime-repo-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 6px;
}
.seanime-repo-item {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--panel);
  border: 1px solid var(--line);
}
.seanime-repo-meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  flex: 1;
}
.seanime-repo-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.seanime-repo-url {
  color: var(--muted);
  word-break: break-all;
}
.seanime-repo-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.seanime-toolbar {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.seanime-search-box {
  position: relative;
  display: flex;
  align-items: center;
}
.seanime-search-box input {
  padding-left: 36px;
  width: 100%;
}
.seanime-search-icon {
  position: absolute;
  left: 12px;
  color: var(--muted);
  pointer-events: none;
}
.seanime-filter-group {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.seanime-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.seanime-lang-select {
  width: auto;
  min-width: 170px;
}
.seanime-ext-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.seanime-ext-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 6px;
  border-radius: 12px;
  transition: background 0.15s ease;
}
.seanime-ext-card:hover {
  background: color-mix(in srgb, var(--text) 5%, transparent);
}
.seanime-ext-main {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.seanime-ext-avatar {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  overflow: hidden;
  background: color-mix(in srgb, var(--accent) 14%, var(--panel));
  border: 1px solid var(--line);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 0.82rem;
  flex-shrink: 0;
}
.seanime-ext-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.seanime-ext-body {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.seanime-ext-title {
  margin: 0;
  font-size: 0.94rem;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.seanime-ext-subline {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 0.78rem;
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.seanime-upgrade {
  color: var(--accent);
  font-weight: 600;
}
.seanime-inline-warn {
  color: #f59e0b;
  font-weight: 600;
}
.seanime-ext-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}
.seanime-toggle-pill {
  height: 26px;
  padding: 0 8px;
  border-radius: 999px;
  border: 1px solid var(--line-strong, var(--line));
  background: var(--panel-subtle);
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
.seanime-toggle-pill.active {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 18%, transparent);
  color: var(--accent);
}
.anikku-seanime-icon-btn {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  text-decoration: none;
  transition:
    background 0.15s ease,
    color 0.15s ease;
}
.anikku-seanime-icon-btn:hover {
  background: color-mix(in srgb, var(--text) 8%, transparent);
  color: var(--text);
}
.anikku-seanime-icon-btn.is-accent {
  color: var(--accent);
}
.anikku-seanime-icon-btn.is-danger:hover {
  color: #ef4444;
}
.spin-icon {
  animation: spin 0.9s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.seanime-non-exec-badge {
  font-size: 0.8rem;
  color: var(--muted);
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--panel);
  border: 1px dashed var(--line);
}
.seanime-ext-card.is-torrent-disabled {
  opacity: 0.48;
  filter: grayscale(0.85);
  cursor: not-allowed;
}
.seanime-ext-card.is-torrent-disabled .is-torrent-btn {
  opacity: 0.55;
  cursor: not-allowed;
}
.seanime-error-text {
  margin: 2px 0 0;
  color: #ef4444;
  font-size: 0.82rem;
}
.seanime-empty-state {
  padding: 28px 20px;
  text-align: center;
  color: var(--muted);
}
.seanime-load-more {
  padding: 16px 0;
  display: flex;
  justify-content: center;
}
.seanime-modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.62);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  z-index: 1260;
}
.seanime-modal {
  width: min(520px, 100%);
  max-height: 85dvh;
  overflow-y: auto;
  padding: 18px 20px;
  background: var(--panel-strong, var(--panel));
  border: 1px solid var(--line-strong, var(--line));
  border-radius: 18px;
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.52);
  color: var(--text);
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.seanime-modal-handle {
  display: none;
}
@media (max-width: 640px) {
  .seanime-modal-backdrop {
    align-items: flex-end;
    padding: 0;
  }
  .seanime-modal {
    width: 100%;
    border-radius: 22px 22px 0 0;
    border-bottom: none;
    padding: 10px 18px calc(20px + env(safe-area-inset-bottom, 0px));
  }
  .seanime-modal-handle {
    display: block;
    width: 38px;
    height: 4px;
    border-radius: 999px;
    background: var(--line-strong, var(--line));
    margin: 0 auto 4px;
  }
}
.seanime-modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.seanime-modal-header h3 {
  margin: 0;
  font-size: 1.05rem;
}
.seanime-config-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.seanime-config-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.seanime-switch-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.seanime-modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 6px;
}
.seanime-diagnose-body p {
  margin: 6px 0;
  font-size: 0.92rem;
}
.btn-sm {
  padding: 6px 11px;
  font-size: 0.84rem;
}
.danger-btn:hover {
  color: #ef4444;
  border-color: rgba(239, 68, 68, 0.45);
}
.seanime-demo-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  margin-top: 12px;
  border-radius: 12px;
  background: color-mix(in srgb, var(--accent, #4ab6c4) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent, #4ab6c4) 32%, transparent);
}
.seanime-demo-copy {
  flex: 1;
  min-width: 220px;
}
.seanime-demo-copy strong {
  display: block;
  font-size: 0.92rem;
  margin-bottom: 2px;
}
.seanime-demo-copy p {
  margin: 0;
  font-size: 0.82rem;
  color: var(--muted);
  line-height: 1.4;
}
</style>
