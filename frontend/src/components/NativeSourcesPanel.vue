<template>
  <section class="native-plugins-panel" data-testid="native-plugins-panel">
    <!-- Compact Anikku-style Status & Actions Bar -->
    <header class="native-status-bar">
      <div class="native-status-info">
        <div class="native-title-row">
          <h2>{{ $t('ui.native_plugins_title') }}</h2>
          <span class="native-pill accent">{{
            $t('ui.native_sdk_version', { p0: sdkApiVersion })
          }}</span>
        </div>
      </div>

      <div class="native-global-actions">
        <label
          class="native-auto-update-toggle"
          :title="$t('ui.native_auto_update')"
          data-testid="native-auto-update-toggle"
        >
          <input
            type="checkbox"
            :checked="autoUpdateEnabled"
            :disabled="busy"
            @change="onToggleAutoUpdate(($event.target as HTMLInputElement).checked)"
          />
          <span>{{ $t('ui.native_auto_update') }}</span>
        </label>
        <a
          href="https://github.com/loeuf237/animelab/blob/main/docs/CREATING_SOURCES.md"
          target="_blank"
          rel="noopener noreferrer"
          class="anikku-native-icon-btn"
          :title="$t('ui.native_docs_link')"
          :aria-label="$t('ui.native_docs_link')"
        >
          <ExternalLink :size="17" aria-hidden="true" />
        </a>
        <button
          type="button"
          class="anikku-native-icon-btn"
          :disabled="busy"
          :title="$t('ui.check_for_updates')"
          :aria-label="$t('ui.check_for_updates')"
          data-testid="native-check-updates"
          @click="refreshRepositories"
        >
          <RefreshCw :size="17" :class="{ 'spin-icon': busy }" aria-hidden="true" />
        </button>
      </div>
    </header>

    <!-- Core Edition Import Invitation (zero bundled extensions/repositories) -->
    <section
      v-if="isCoreEdition && sourcePlugins.length === 0"
      class="native-core-invite"
      data-testid="native-core-invite"
    >
      <div class="native-core-invite-copy">
        <h3>{{ $t('ui.core_edition_empty_title') }}</h3>
        <p>{{ $t('ui.core_edition_empty_desc') }}</p>
      </div>
      <div class="native-core-invite-actions">
        <button type="button" class="btn btn-primary btn-sm" @click="focusRepositoriesDrawer">
          <Plus :size="15" aria-hidden="true" />
          {{ $t('ui.core_edition_add_repo_cta') }}
        </button>
        <button type="button" class="btn btn-secondary btn-sm" @click="focusImportDrawer">
          <Upload :size="15" aria-hidden="true" />
          {{ $t('ui.core_edition_import_source_cta') }}
        </button>
      </div>
    </section>

    <!-- Main Sources List (Anikku compact single-line rows) -->
    <section
      v-if="sourcePlugins.length > 0 || !isCoreEdition"
      class="native-section-card"
      data-testid="native-sources-section"
    >
      <header class="native-section-header">
        <div class="native-section-title">
          <h3>{{ $t('ui.native_sources_section') }}</h3>
          <small>{{ sourcePlugins.length }}</small>
        </div>
      </header>

      <div class="native-plugin-list">
        <article
          v-for="plugin in sourcePlugins"
          :key="plugin.id"
          class="native-plugin-row"
          :class="{ 'is-disabled': plugin.enabled === false }"
          :data-testid="`native-source-${plugin.id}`"
        >
          <div class="native-plugin-main">
            <ExtensionAvatar
              :name="plugin.name"
              :src="pluginIconUrl(plugin)"
              class="native-plugin-avatar-img"
            />

            <div class="native-plugin-body">
              <h4 class="native-plugin-title" :title="plugin.name">{{ plugin.name }}</h4>
              <p class="native-plugin-subline">
                <span v-if="plugin.lang">{{ getLanguageInfo(plugin.lang).flag }}</span>
                <span v-if="plugin.lang">{{ getLanguageInfo(plugin.lang).label }}</span>
                <span v-if="plugin.lang">•</span>
                <span>{{ plugin.version }}</span>
                <span>•</span>
                <span>{{ originLabel(plugin.origin) }}</span>
                <span v-if="plugin.pendingApproval" class="native-inline-warn">
                  • {{ $t('ui.native_pending_approval') }}
                </span>
                <span v-else-if="plugin.status === 'rolled_back'" class="native-inline-warn">
                  • {{ $t('ui.native_rolled_back') }}
                </span>
              </p>
            </div>

            <div class="native-plugin-actions">
              <button
                v-if="plugin.baseUrl"
                type="button"
                class="anikku-native-icon-btn"
                :title="$t('ui.open_extension_webview')"
                :aria-label="$t('ui.open_extension_webview')"
                @click="openPluginWebsite(plugin.baseUrl)"
              >
                <Globe :size="18" aria-hidden="true" />
              </button>
              <button
                v-if="plugin.origin === 'remote'"
                type="button"
                class="anikku-native-icon-btn is-accent"
                :disabled="busy"
                :title="$t('ui.install')"
                :aria-label="$t('ui.install')"
                :data-testid="`native-install-${plugin.id}`"
                @click="installPlugin(plugin.id)"
              >
                <Download :size="18" aria-hidden="true" />
              </button>
              <template v-else>
                <button
                  v-if="plugin.pendingApproval"
                  type="button"
                  class="btn btn-primary btn-sm"
                  :disabled="busy"
                  @click="trustPlugin(plugin)"
                >
                  <ShieldCheck :size="14" />
                  {{ $t('ui.native_trust_button') }}
                </button>
                <button
                  v-if="plugin.updateAvailable"
                  type="button"
                  class="anikku-native-icon-btn is-accent"
                  :disabled="busy"
                  :title="`${$t('ui.update')} (${plugin.availableVersion})`"
                  :aria-label="$t('ui.update')"
                  @click="installPlugin(plugin.id)"
                >
                  <Download :size="18" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  class="anikku-native-icon-btn"
                  :title="$t('ui.extension_settings')"
                  :aria-label="$t('ui.extension_settings')"
                  :data-testid="`native-settings-${plugin.id}`"
                  @click="openNativeSettings(plugin)"
                >
                  <Settings :size="18" aria-hidden="true" />
                </button>
                <button
                  v-if="plugin.hasOverride && plugin.isBundled"
                  type="button"
                  class="anikku-native-icon-btn"
                  :disabled="busy"
                  :title="$t('ui.native_rollback_button')"
                  :aria-label="$t('ui.native_rollback_button')"
                  @click="rollbackPlugin(plugin.id)"
                >
                  <RotateCcw :size="16" aria-hidden="true" />
                </button>
                <button
                  v-if="plugin.hasOverride && !plugin.isBundled"
                  type="button"
                  class="anikku-native-icon-btn is-danger"
                  :disabled="busy"
                  :title="$t('ui.delete')"
                  :aria-label="$t('ui.delete')"
                  @click="deletePlugin(plugin.id)"
                >
                  <Trash2 :size="16" aria-hidden="true" />
                </button>
                <label class="native-toggle-switch" :title="plugin.name">
                  <input
                    type="checkbox"
                    role="switch"
                    :checked="plugin.enabled !== false"
                    :disabled="busy || plugin.pendingApproval"
                    :aria-label="plugin.name"
                    :data-testid="`native-toggle-${plugin.id}`"
                    @change="togglePlugin(plugin, ($event.target as HTMLInputElement).checked)"
                  />
                  <span class="native-toggle-slider"></span>
                </label>
              </template>
            </div>
          </div>

          <p v-if="plugin.error" class="native-error-banner" role="alert">
            {{ tx(plugin.error) }}
          </p>
        </article>
      </div>
    </section>

    <!-- Collapsible Local Import Drawer (.json / .py) -->
    <details ref="importDrawerRef" class="native-drawer" data-testid="native-import-drawer">
      <summary class="native-drawer-summary">
        <span class="native-drawer-title">
          <Upload :size="16" />
          {{ $t('ui.native_import_title') }}
        </span>
      </summary>

      <div class="native-drawer-body">
        <p class="native-subtitle">{{ $t('ui.native_import_desc') }}</p>

        <div class="native-import-controls">
          <label class="native-import-field">
            <span>{{ $t('ui.native_import_format') }}</span>
            <select v-model="importFormat" class="input-premium native-format-select">
              <option value="json">JSON</option>
              <option value="python" :disabled="!pythonImportAllowed">Python (SDK v1)</option>
            </select>
          </label>

          <label class="btn btn-secondary btn-sm native-file-btn">
            <FileCode2 :size="15" />
            <input type="file" accept=".json,.py" class="sr-only-input" @change="onFileSelected" />
            <span>{{ $t('ui.native_import_file') }}</span>
          </label>

          <span v-if="importFilename" class="native-pill accent">{{ importFilename }}</span>
        </div>

        <p
          v-if="!pythonImportAllowed && importFormat === 'python'"
          class="source-hint"
          role="status"
        >
          {{ $t('ui.native_python_disabled') }}
        </p>

        <textarea
          v-model="importContent"
          rows="7"
          class="input-premium native-import-textarea"
          :placeholder="$t('ui.native_import_placeholder')"
        ></textarea>

        <div class="native-import-actions">
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="
              busy || !importContent.trim() || (!pythonImportAllowed && importFormat === 'python')
            "
            @click="submitLocalImport"
          >
            <Upload :size="15" />
            {{ $t('ui.native_import_submit') }}
          </button>
        </div>
      </div>
    </details>

    <!-- Collapsible Repositories Drawer -->
    <details
      ref="reposDrawerRef"
      class="native-drawer"
      :open="repositories.length === 0"
      data-testid="native-repos-drawer"
    >
      <summary class="native-drawer-summary">
        <span class="native-drawer-title">
          <Package :size="16" />
          {{ $t('ui.native_repos_title') }}
          <span class="native-pill">{{ repositories.length }}</span>
        </span>
      </summary>

      <div class="native-drawer-body">
        <form class="native-repo-form" @submit.prevent="addRepository">
          <input
            v-model="repoUrl"
            type="url"
            class="input-premium"
            :placeholder="$t('ui.native_repo_url_placeholder')"
          />
          <input
            v-model="repoPublicKey"
            type="text"
            class="input-premium"
            :placeholder="$t('ui.native_repo_pubkey_placeholder')"
          />
          <button
            type="submit"
            class="btn btn-secondary btn-sm"
            :disabled="busy || !repoUrl.trim()"
          >
            <Plus :size="15" />
            {{ $t('ui.add') }}
          </button>
        </form>

        <div v-if="repositories.length" class="native-repo-list">
          <div v-for="repo in repositories" :key="repo.url" class="native-repo-item">
            <div class="native-repo-meta">
              <div class="native-repo-heading">
                <strong>{{ repoDisplayName(repo) }}</strong>
                <span v-if="repo.publicKeyPem" class="native-pill ok">
                  <ShieldCheck :size="12" />
                  Ed25519
                </span>
              </div>
              <small class="native-repo-url">{{ repo.url }}</small>
            </div>
            <button
              type="button"
              class="btn btn-secondary btn-sm danger-btn"
              :disabled="busy"
              :title="$t('ui.delete_repository')"
              @click="removeRepository(repo.url)"
            >
              <Trash2 :size="14" />
              {{ $t('ui.delete') }}
            </button>
          </div>
        </div>
      </div>
    </details>

    <!-- Collapsible Extractors Drawer -->
    <details class="native-drawer" data-testid="native-extractors-drawer">
      <summary class="native-drawer-summary">
        <span class="native-drawer-title">
          <FileCode2 :size="16" />
          {{ $t('ui.native_extractors_section') }}
          <span class="native-pill">{{ extractorPlugins.length }}</span>
        </span>
      </summary>

      <div class="native-drawer-body">
        <div class="native-extractor-grid">
          <article
            v-for="plugin in extractorPlugins"
            :key="plugin.id"
            class="native-extractor-card"
            :data-testid="`native-extractor-${plugin.id}`"
          >
            <div class="native-extractor-top">
              <div class="native-plugin-heading">
                <strong>{{ plugin.name }}</strong>
                <span class="native-pill">{{ plugin.version }}</span>
                <span class="native-pill" :class="originPillClass(plugin.origin)">
                  {{ originLabel(plugin.origin) }}
                </span>
              </div>
              <span v-if="plugin.pendingApproval" class="native-pill warn">
                <ShieldAlert :size="12" />
                {{ $t('ui.native_pending_approval') }}
              </span>
            </div>

            <div v-if="plugin.domains.length" class="native-domain-chips">
              <code v-for="domain in plugin.domains" :key="domain" class="native-domain-chip">
                {{ domain }}
              </code>
            </div>

            <p v-if="plugin.error" class="native-error-banner" role="alert">
              {{ tx(plugin.error) }}
            </p>

            <div
              v-if="
                plugin.origin === 'remote' ||
                plugin.pendingApproval ||
                plugin.updateAvailable ||
                (plugin.hasOverride && plugin.isBundled) ||
                (plugin.hasOverride && !plugin.isBundled)
              "
              class="native-plugin-actions"
            >
              <button
                v-if="plugin.origin === 'remote'"
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="busy"
                :data-testid="`native-install-${plugin.id}`"
                @click="installPlugin(plugin.id)"
              >
                <Download :size="14" />
                {{ $t('ui.install') }}
              </button>
              <button
                v-if="plugin.pendingApproval"
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="busy"
                @click="trustPlugin(plugin)"
              >
                <ShieldCheck :size="14" />
                {{ $t('ui.native_trust_button') }}
              </button>
              <button
                v-if="plugin.updateAvailable"
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="busy"
                @click="installPlugin(plugin.id)"
              >
                <Download :size="14" />
                {{ $t('ui.update') }} ({{ plugin.availableVersion }})
              </button>
              <button
                v-if="plugin.hasOverride && plugin.isBundled"
                type="button"
                class="btn btn-secondary btn-sm"
                :disabled="busy"
                @click="rollbackPlugin(plugin.id)"
              >
                <RotateCcw :size="14" />
                {{ $t('ui.native_rollback_button') }}
              </button>
              <button
                v-if="plugin.hasOverride && !plugin.isBundled"
                type="button"
                class="btn btn-secondary btn-sm danger-btn"
                :disabled="busy"
                :title="$t('ui.delete')"
                @click="deletePlugin(plugin.id)"
              >
                <Trash2 :size="14" />
                {{ $t('ui.delete') }}
              </button>
            </div>
          </article>
        </div>
      </div>
    </details>

    <ExtensionSettingsDialog
      :open="Boolean(nativeSettingsTarget)"
      :extension="nativeSettingsTarget"
      @close="nativeSettingsTarget = null"
      @saved="fetchCatalog"
      @uninstall="handleDeleteFromNativeSettings"
    />
  </section>
</template>

<script setup lang="ts">
import {
  Download,
  ExternalLink,
  FileCode2,
  Globe,
  Package,
  Plus,
  RefreshCw,
  RotateCcw,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import ExtensionSettingsDialog, {
  type ExtensionSettingsTarget,
} from '@/components/ExtensionSettingsDialog.vue'
import { useAnimeStore } from '@/stores/anime'
import { useNotifications } from '@/stores/notifications'
import { useStartupStore } from '@/stores/startup'
import { useVerificationStore } from '@/stores/verification'
import type { NativePluginInfo, NativePluginRepository } from '@/types/extensions'
import { getLanguageInfo } from '@/utils/languages'
import { proxyImageUrl, registerProxiedHosts, resolveImageUrl, siteFaviconUrl } from '@/utils/media'
import { tx } from '@/utils/locale'

const { t } = useI18n()
const animeStore = useAnimeStore()
const notifications = useNotifications()
const startupStore = useStartupStore()
const verification = useVerificationStore()
const importDrawerRef = ref<HTMLDetailsElement | null>(null)
const reposDrawerRef = ref<HTMLDetailsElement | null>(null)
const coreEditionFromCatalog = ref(false)
const isCoreEdition = computed(
  () =>
    coreEditionFromCatalog.value ||
    startupStore.snapshot?.coreEdition === true ||
    startupStore.snapshot?.androidFlavor === 'core',
)

function focusRepositoriesDrawer() {
  if (reposDrawerRef.value) {
    reposDrawerRef.value.open = true
    reposDrawerRef.value.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    const input = reposDrawerRef.value.querySelector('input[type="url"]') as HTMLInputElement | null
    input?.focus()
  }
}

function focusImportDrawer() {
  if (importDrawerRef.value) {
    importDrawerRef.value.open = true
    importDrawerRef.value.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }
}

const nativeSettingsTarget = ref<ExtensionSettingsTarget | null>(null)
const nativeSettingsPlugin = ref<NativePluginInfo | null>(null)

function openNativeSettings(plugin: NativePluginInfo) {
  nativeSettingsPlugin.value = plugin
  nativeSettingsTarget.value = {
    sourceId: plugin.id,
    name: plugin.name,
    pkg: plugin.id,
    lang: plugin.lang || 'all',
    version: plugin.version,
    baseUrl: plugin.baseUrl || '',
    iconUrl: pluginIconUrl(plugin),
    canTest: false,
    canUninstall: Boolean(plugin.hasOverride && !plugin.isBundled),
  }
}
async function handleDeleteFromNativeSettings() {
  const plugin = nativeSettingsPlugin.value
  nativeSettingsTarget.value = null
  if (plugin) await deletePlugin(plugin.id)
}

const plugins = ref<NativePluginInfo[]>([])
const repositories = ref<NativePluginRepository[]>([])
const sdkApiVersion = ref(1)
const pythonImportAllowed = ref(true)
const autoUpdateEnabled = ref(true)
const busy = ref(false)

const importFormat = ref<'json' | 'python'>('json')
const importFilename = ref('')
const importContent = ref('')
const repoUrl = ref('')
const repoPublicKey = ref('')

const sourcePlugins = computed(() =>
  plugins.value
    .filter((p) => p.kind === 'source')
    .sort((a, b) => {
      const rank = (p: NativePluginInfo) => (p.updateAvailable ? 0 : p.origin !== 'remote' ? 1 : 2)
      return rank(a) - rank(b) || a.name.localeCompare(b.name)
    }),
)
const extractorPlugins = computed(() => plugins.value.filter((p) => p.kind === 'extractor'))

function pluginIconUrl(plugin: NativePluginInfo): string {
  if (plugin.iconUrl) {
    return plugin.proxyImages ? proxyImageUrl(plugin.iconUrl) : resolveImageUrl(plugin.iconUrl)
  }
  return siteFaviconUrl(plugin.baseUrl)
}

function openPluginWebsite(url?: string | null) {
  if (!url) return
  if (verification.canOpenWebView) {
    void verification.openWebView(url)
  } else {
    window.open(url, '_blank', 'noopener,noreferrer')
  }
}

function repoDisplayName(repo: NativePluginRepository): string {
  if (repo.name && repo.name.trim() && repo.name.trim() !== repo.url) {
    return repo.name.trim()
  }
  try {
    return new URL(repo.url).hostname || repo.url
  } catch {
    return repo.url
  }
}

function originPillClass(origin: NativePluginInfo['origin']): string {
  if (origin === 'local' || origin === 'installed') return 'accent'
  if (origin === 'remote') return 'muted'
  return 'ok'
}

function originLabel(origin: NativePluginInfo['origin']): string {
  if (origin === 'local') return t('ui.native_origin_local')
  if (origin === 'installed') return t('ui.native_origin_installed')
  if (origin === 'remote') return t('ui.install')
  return t('ui.native_origin_bundled')
}

async function fetchCatalog() {
  const data = await api.getNativePlugins()
  plugins.value = data.plugins || []
  for (const plugin of plugins.value) {
    if (plugin.proxyImages) {
      registerProxiedHosts([
        plugin.baseUrl,
        ...(plugin.domains || []),
        ...(plugin.mediaDomains || []),
      ])
    }
  }
  repositories.value = data.repositories || []
  sdkApiVersion.value = data.sdkApiVersion || 1
  pythonImportAllowed.value = Boolean(data.pythonImportAllowed)
  coreEditionFromCatalog.value = Boolean(data.coreEdition)
}

function onFileSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  importFilename.value = file.name
  if (file.name.endsWith('.py')) importFormat.value = 'python'
  else if (file.name.endsWith('.json')) importFormat.value = 'json'
  void file.text().then((text) => {
    importContent.value = text
  })
}

async function runAction(work: () => Promise<void>) {
  busy.value = true
  try {
    await work()
  } catch (err) {
    notifications.notify(err instanceof Error ? tx(err.message) : String(err), 'error')
  } finally {
    busy.value = false
  }
}

async function submitLocalImport() {
  await runAction(async () => {
    const res = await api.importLocalPlugin({
      format: importFormat.value,
      content: importContent.value,
      filename:
        importFilename.value || (importFormat.value === 'python' ? 'source.py' : 'source.json'),
    })
    importContent.value = ''
    importFilename.value = ''
    await fetchCatalog()
    notifications.notify(
      res.pendingApproval ? `${res.name}: ${t('ui.native_pending_approval')}` : res.name,
      res.pendingApproval ? 'info' : 'success',
    )
  })
}

async function trustPlugin(plugin: NativePluginInfo) {
  await runAction(async () => {
    await api.trustNativePlugin(plugin.id, plugin.sha256)
    await fetchCatalog()
  })
}

async function installPlugin(pluginId: string) {
  await runAction(async () => {
    await api.installNativePlugin(pluginId)
    await fetchCatalog()
  })
}

async function rollbackPlugin(pluginId: string) {
  await runAction(async () => {
    await api.rollbackNativePlugin(pluginId)
    await fetchCatalog()
  })
}

async function deletePlugin(pluginId: string) {
  await runAction(async () => {
    await api.deleteNativePlugin(pluginId)
    await fetchCatalog()
  })
}

async function togglePlugin(plugin: NativePluginInfo, enabled: boolean) {
  await runAction(async () => {
    await api.toggleNativePlugin(plugin.id, enabled)
    animeStore.homeFeed = null
    await fetchCatalog()
  })
}

async function addRepository() {
  await runAction(async () => {
    const res = await api.addNativePluginRepo({
      url: repoUrl.value.trim(),
      publicKeyPem: repoPublicKey.value.trim(),
    })
    repoUrl.value = ''
    repoPublicKey.value = ''
    if (res.repositories) {
      repositories.value = res.repositories
    }
    if (res.plugins) {
      plugins.value = res.plugins
    } else {
      await fetchCatalog()
    }
    const installedCount = (res.installedExtractors || []).length
    const errs = res.errors || []
    if (installedCount > 0) {
      animeStore.homeFeed = null
    }
    if (errs.length > 0) {
      for (const err of errs) {
        const label = err.url || err.id || 'repository'
        notifications.notify(`${label}: ${err.error}`, 'error')
      }
    } else if (installedCount > 0) {
      notifications.notify(t('ui.native_auto_update_updated', { p0: installedCount }), 'success')
    } else {
      notifications.notify(t('ui.list_refreshed'), 'info')
    }
  })
}

async function removeRepository(url: string) {
  await runAction(async () => {
    await api.removeNativePluginRepo(url)
    await fetchCatalog()
  })
}

async function fetchAutoUpdateStatus() {
  try {
    const st = await api.getNativeAutoUpdateStatus()
    autoUpdateEnabled.value = Boolean(st.enabled)
  } catch {
    /* ignore unavailable status */
  }
}

async function onToggleAutoUpdate(enabled: boolean) {
  await runAction(async () => {
    const st = await api.updateNativeAutoUpdate({ enabled })
    autoUpdateEnabled.value = Boolean(st.enabled)
  })
}

async function refreshRepositories() {
  await runAction(async () => {
    if (autoUpdateEnabled.value) {
      const updateRes = await api.updateNativeAutoUpdate({ runNow: true })
      await fetchCatalog()
      const updatedCount = (updateRes.updated || []).length
      const errs = updateRes.errors || []
      if (updatedCount > 0) {
        animeStore.homeFeed = null
        notifications.notify(t('ui.native_auto_update_updated', { p0: updatedCount }), 'success')
        return
      }
      if (errs.length > 0) {
        for (const err of errs) {
          notifications.notify(`${err.id}: ${err.error}`, 'error')
        }
        return
      }
      const updatesCount = plugins.value.filter((p) => p.updateAvailable).length
      const availableCount = plugins.value.filter((p) => p.origin === 'remote').length
      if (updatesCount > 0 || availableCount > 0) {
        notifications.notify(
          `${updatesCount + availableCount} ${t('ui.update_s_available')}`,
          'success',
        )
      } else {
        notifications.notify(t('ui.list_refreshed'), 'info')
      }
      return
    }
    const data = await api.refreshNativePlugins()
    plugins.value = data.plugins || []
    repositories.value = data.repositories || []
    const errors = data.errors || []
    if (errors.length > 0) {
      for (const err of errors) {
        notifications.notify(`${err.url}: ${err.error}`, 'error')
      }
      return
    }
    const updatesCount = plugins.value.filter((p) => p.updateAvailable).length
    const availableCount = plugins.value.filter((p) => p.origin === 'remote').length
    if (updatesCount > 0 || availableCount > 0) {
      notifications.notify(
        `${updatesCount + availableCount} ${t('ui.update_s_available')}`,
        'success',
      )
    } else {
      notifications.notify(t('ui.list_refreshed'), 'info')
    }
  })
}

onMounted(() => {
  void fetchCatalog().catch(() => {})
  void fetchAutoUpdateStatus()
})
</script>

<style scoped>
.native-plugins-panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.native-core-invite {
  display: grid;
  gap: 14px;
  padding: 20px;
  border-radius: 16px;
  border: 1px dashed var(--line-strong);
  background: var(--panel);
}

.native-core-invite-copy h3 {
  margin: 0 0 6px;
  font-size: 16px;
  font-weight: 700;
}

.native-core-invite-copy p {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--muted);
}

.native-core-invite-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.native-status-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  padding: 18px 20px;
}

.native-status-info {
  min-width: 0;
  flex: 1 1 280px;
}

.native-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 4px;
}

.native-title-row h2 {
  margin: 0;
  font-size: 1.15rem;
}

.native-auto-update-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78rem;
  font-weight: 500;
  color: var(--text-muted);
  cursor: pointer;
  user-select: none;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--surface-2, rgba(255, 255, 255, 0.05));
}

.native-auto-update-toggle input {
  accent-color: var(--accent);
  margin: 0;
  cursor: pointer;
}

.native-subtitle {
  margin: 0;
  color: var(--muted);
  font-size: 0.9rem;
  line-height: 1.45;
}

.native-global-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.native-status-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 2px 2px 6px;
}

.native-section-card {
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.native-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 2px 4px;
}

.native-section-title {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.native-section-title h3 {
  margin: 0;
  font-size: 0.86rem;
  font-weight: 700;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.native-section-title small {
  font-size: 0.78rem;
  color: var(--muted);
}

.native-plugin-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.native-plugin-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 6px;
  border-radius: 12px;
  transition: background 0.15s ease;
}

.native-plugin-row:hover {
  background: color-mix(in srgb, var(--text) 5%, transparent);
}

.native-plugin-row.is-disabled {
  opacity: 0.62;
}

.native-plugin-main {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.native-plugin-avatar {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: color-mix(in srgb, var(--accent) 14%, var(--panel));
  border: 1px solid var(--line);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 0.82rem;
  letter-spacing: 0.03em;
  flex-shrink: 0;
}

.native-plugin-body {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.native-plugin-title {
  margin: 0;
  font-size: 0.94rem;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.native-plugin-subline {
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

.native-inline-warn {
  color: #f59e0b;
  font-weight: 600;
}

.native-plugin-avatar-img {
  flex: 0 0 40px;
  width: 40px;
  height: 40px;
  border-radius: 10px;
}

.native-plugin-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}

.anikku-native-icon-btn {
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

.anikku-native-icon-btn:hover {
  background: color-mix(in srgb, var(--text) 8%, transparent);
  color: var(--text);
}

.anikku-native-icon-btn.is-accent {
  color: var(--accent);
}

.anikku-native-icon-btn.is-danger:hover {
  color: #ef4444;
}

.native-toggle-switch {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: 42px;
  height: 24px;
  flex-shrink: 0;
  cursor: pointer;
}

.native-toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
  position: absolute;
}

.native-toggle-slider {
  position: absolute;
  inset: 0;
  border-radius: 999px;
  background: var(--line);
  border: 1px solid var(--line);
  transition:
    background 0.18s ease,
    border-color 0.18s ease;
}

.native-toggle-slider::before {
  content: '';
  position: absolute;
  left: 3px;
  top: 50%;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--text);
  transform: translateY(-50%);
  transition: transform 0.18s ease;
}

.native-toggle-switch input:checked + .native-toggle-slider {
  background: var(--accent);
  border-color: var(--accent);
}

.native-toggle-switch input:checked + .native-toggle-slider::before {
  background: #ffffff;
  transform: translate(18px, -50%);
}

.native-toggle-switch input:disabled + .native-toggle-slider {
  opacity: 0.5;
  cursor: not-allowed;
}

.native-plugin-avatar {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  background: var(--panel);
  border: 1px solid var(--line);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 0.85rem;
  letter-spacing: 0.03em;
  flex-shrink: 0;
}

.native-plugin-body {
  flex: 1 1 min(260px, 100%);
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.native-plugin-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.native-plugin-desc {
  margin: 0;
  color: var(--muted);
  font-size: 0.87rem;
  line-height: 1.4;
}

.native-plugin-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}

.native-sha-chip {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 0.75rem;
  color: var(--muted);
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 2px 8px;
}

.native-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  background: var(--panel);
  border: 1px solid var(--line);
  color: var(--text);
  white-space: nowrap;
}

.native-pill.ok {
  color: #16a34a;
  border-color: rgba(22, 163, 74, 0.35);
}

.native-pill.accent {
  color: var(--accent);
  border-color: rgba(99, 102, 241, 0.35);
}

.native-pill.warn {
  color: #d97706;
  border-color: rgba(217, 119, 6, 0.4);
}

.native-pill.danger {
  color: #ef4444;
  border-color: rgba(239, 68, 68, 0.4);
}

.native-pill.muted {
  color: var(--muted);
}

.native-plugin-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.native-error-banner {
  margin: 4px 0 0;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid rgba(239, 68, 68, 0.35);
  background: rgba(239, 68, 68, 0.08);
  color: #ef4444;
  font-size: 0.82rem;
}

.native-diagnose-box {
  margin-top: 6px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--panel);
  border: 1px solid var(--line);
  font-size: 0.82rem;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.native-diagnose-step {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.native-diagnose-error {
  color: #ef4444;
  overflow-wrap: anywhere;
}

/* Collapsible drawers (matching ExtensionManagement details styling) */
.native-drawer {
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--panel);
  overflow: hidden;
}

.native-drawer-summary {
  cursor: pointer;
  padding: 14px 18px;
  color: var(--accent);
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  list-style: none;
  user-select: none;
}

.native-drawer-summary::-webkit-details-marker {
  display: none;
}

.native-drawer-summary::after {
  content: '▾';
  font-size: 0.9rem;
  color: var(--muted);
  flex-shrink: 0;
  transition: transform 0.15s ease;
}

.native-drawer:not([open]) > .native-drawer-summary::after {
  transform: rotate(-90deg);
}

.native-drawer[open] > .native-drawer-summary {
  border-bottom: 1px solid var(--line);
}

.native-drawer-title {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}

.native-drawer-body {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.native-import-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.native-import-field {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.88rem;
  color: var(--muted);
}

.native-format-select {
  width: auto;
  min-width: 140px;
}

.native-file-btn {
  cursor: pointer;
  position: relative;
}

.sr-only-input {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
}

.native-import-textarea {
  width: 100%;
  min-height: 150px;
  padding: 12px 14px;
  border-radius: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 0.82rem;
  line-height: 1.45;
  resize: vertical;
}

.native-import-actions {
  display: flex;
  justify-content: flex-end;
}

.native-repo-form {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 10px;
  align-items: center;
}

.native-repo-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.native-repo-item {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--panel);
  border: 1px solid var(--line);
}

.native-repo-meta {
  flex: 1 1 min(220px, 100%);
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.native-repo-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.native-repo-url {
  color: var(--muted);
  font-size: 0.8rem;
  overflow-wrap: anywhere;
}

.native-extractor-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr));
  gap: 12px;
}

.native-extractor-card {
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--panel);
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.native-extractor-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 8px;
}

.native-domain-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.native-domain-chip {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 0.74rem;
  color: var(--muted);
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 2px 7px;
  overflow-wrap: anywhere;
}

.btn-sm {
  padding: 6px 11px;
  font-size: 0.84rem;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.danger-btn:hover {
  color: #ef4444;
  border-color: rgba(239, 68, 68, 0.45);
}

.spin-icon {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 720px) {
  .native-repo-form {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .native-status-bar {
    padding: 2px 2px 6px;
  }
  .native-drawer-summary,
  .native-drawer-body {
    padding-left: 14px;
    padding-right: 14px;
  }
}
</style>
