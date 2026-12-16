<template>
  <section class="native-plugins-panel">
    <!-- Header card -->
    <div class="settings-card-pro native-plugins-header">
      <div>
        <h2>{{ $t('ui.native_plugins_title') }}</h2>
        <p class="muted">{{ $t('ui.native_plugins_subtitle') }}</p>
      </div>
      <div class="native-plugins-head-actions">
        <span class="badge">{{ $t('ui.native_sdk_version', { p0: sdkApiVersion }) }}</span>
        <a
          href="https://github.com/loeuf237/animelab/blob/main/docs/CREATING_SOURCES.md"
          target="_blank"
          rel="noopener noreferrer"
          class="btn btn-secondary btn-sm"
        >
          {{ $t('ui.native_docs_link') }} ↗
        </a>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          @click="refreshRepositories"
        >
          {{ $t('ui.refresh_all') }}
        </button>
      </div>
    </div>

    <!-- Local Import Card (.json / .py) -->
    <div class="settings-card-pro native-plugins-card">
      <h3>{{ $t('ui.native_import_title') }}</h3>
      <p class="muted" style="margin-bottom: 12px">{{ $t('ui.native_import_desc') }}</p>

      <div class="native-import-controls">
        <label class="native-import-field">
          <span>{{ $t('ui.native_import_format') }}</span>
          <select v-model="importFormat" class="input-premium">
            <option value="json">JSON</option>
            <option value="python" :disabled="!pythonImportAllowed">Python (SDK v1)</option>
          </select>
        </label>

        <label class="btn btn-secondary btn-sm" style="cursor: pointer">
          <input type="file" accept=".json,.py" style="display: none" @change="onFileSelected" />
          <span>{{ $t('ui.native_import_file') }}</span>
        </label>
        <span v-if="importFilename" class="muted">{{ importFilename }}</span>
      </div>

      <p v-if="!pythonImportAllowed && importFormat === 'python'" class="source-hint" role="status">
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
          class="btn btn-primary"
          :disabled="
            busy || !importContent.trim() || (!pythonImportAllowed && importFormat === 'python')
          "
          @click="submitLocalImport"
        >
          {{ $t('ui.native_import_submit') }}
        </button>
      </div>
    </div>

    <!-- Repositories Card -->
    <details class="settings-card-pro native-plugins-card">
      <summary style="cursor: pointer; font-weight: 600">
        {{ $t('ui.native_repos_title') }} ({{ repositories.length }})
      </summary>
      <div class="native-repo-form">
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
          type="button"
          class="btn btn-secondary"
          :disabled="busy || !repoUrl.trim()"
          @click="addRepository"
        >
          {{ $t('ui.add') }}
        </button>
      </div>
      <ul v-if="repositories.length" class="native-repo-list">
        <li v-for="repo in repositories" :key="repo.url">
          <span class="native-repo-url">{{ repo.url }}</span>
          <button
            type="button"
            class="btn btn-danger btn-sm"
            :disabled="busy"
            @click="removeRepository(repo.url)"
          >
            {{ $t('ui.remove') }}
          </button>
        </li>
      </ul>
    </details>

    <!-- Sources List -->
    <div class="settings-card-pro native-plugins-card">
      <h3>{{ $t('ui.native_sources_section') }} ({{ sourcePlugins.length }})</h3>
      <div class="native-plugin-grid">
        <article v-for="plugin in sourcePlugins" :key="plugin.id" class="native-plugin-item">
          <div class="native-plugin-top">
            <div>
              <strong>{{ plugin.name }}</strong>
              <span class="badge">{{ plugin.version }}</span>
              <span class="badge">{{ originLabel(plugin.origin) }}</span>
              <span class="badge">{{ plugin.format.toUpperCase() }}</span>
              <span v-if="plugin.lang" class="badge">{{ plugin.lang.toUpperCase() }}</span>
            </div>
            <span v-if="plugin.pendingApproval" class="badge badge-warn">
              {{ $t('ui.native_pending_approval') }}
            </span>
            <span v-else-if="plugin.status === 'rolled_back'" class="badge badge-warn">
              {{ $t('ui.native_rolled_back') }}
            </span>
          </div>

          <p v-if="plugin.description" class="muted">{{ plugin.description }}</p>
          <p v-if="plugin.sha256" class="native-plugin-sha">SHA-256: {{ plugin.sha256 }}</p>
          <p v-if="plugin.error" class="storage-access-error" role="alert">
            {{ tx(plugin.error) }}
          </p>

          <div class="native-plugin-actions">
            <button
              v-if="plugin.pendingApproval"
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="busy"
              @click="trustPlugin(plugin)"
            >
              {{ $t('ui.native_trust_button') }}
            </button>
            <button
              v-if="plugin.updateAvailable"
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="busy"
              @click="installPlugin(plugin.id)"
            >
              {{ $t('ui.update') }} ({{ plugin.availableVersion }})
            </button>
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="busy || plugin.pendingApproval"
              @click="diagnosePlugin(plugin.id)"
            >
              {{ $t('ui.native_test_button') }}
            </button>
            <button
              v-if="plugin.hasOverride && plugin.isBundled"
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="busy"
              @click="rollbackPlugin(plugin.id)"
            >
              {{ $t('ui.native_rollback_button') }}
            </button>
            <button
              v-if="plugin.hasOverride && !plugin.isBundled"
              type="button"
              class="btn btn-danger btn-sm"
              :disabled="busy"
              @click="deletePlugin(plugin.id)"
            >
              {{ $t('ui.delete') }}
            </button>
          </div>

          <div v-if="diagnoseReports[plugin.id]" class="native-diagnose-box">
            <div v-for="step in diagnoseReports[plugin.id]!.steps" :key="step.step">
              <strong>{{ step.step }}:</strong>
              <span>{{ step.ok ? 'OK' : 'FAIL' }}</span>
              <span v-if="step.count !== undefined"> ({{ step.count }})</span>
              <span v-if="step.durationMs !== undefined"> · {{ step.durationMs }} ms</span>
              <span v-if="step.error"> — {{ tx(step.error) }}</span>
            </div>
          </div>
        </article>
      </div>
    </div>

    <!-- Extractors List -->
    <details class="settings-card-pro native-plugins-card">
      <summary style="cursor: pointer; font-weight: 600">
        {{ $t('ui.native_extractors_section') }} ({{ extractorPlugins.length }})
      </summary>
      <div class="native-plugin-grid" style="margin-top: 12px">
        <article v-for="plugin in extractorPlugins" :key="plugin.id" class="native-plugin-item">
          <div class="native-plugin-top">
            <div>
              <strong>{{ plugin.name }}</strong>
              <span class="badge">{{ plugin.version }}</span>
              <span class="badge">{{ originLabel(plugin.origin) }}</span>
            </div>
            <span v-if="plugin.pendingApproval" class="badge badge-warn">
              {{ $t('ui.native_pending_approval') }}
            </span>
          </div>
          <p class="muted">{{ plugin.domains.join(', ') }}</p>
          <p v-if="plugin.error" class="storage-access-error" role="alert">
            {{ tx(plugin.error) }}
          </p>
          <div class="native-plugin-actions">
            <button
              v-if="plugin.pendingApproval"
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="busy"
              @click="trustPlugin(plugin)"
            >
              {{ $t('ui.native_trust_button') }}
            </button>
            <button
              v-if="plugin.updateAvailable"
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="busy"
              @click="installPlugin(plugin.id)"
            >
              {{ $t('ui.update') }} ({{ plugin.availableVersion }})
            </button>
            <button
              v-if="plugin.hasOverride && plugin.isBundled"
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="busy"
              @click="rollbackPlugin(plugin.id)"
            >
              {{ $t('ui.native_rollback_button') }}
            </button>
          </div>
        </article>
      </div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import { useNotifications } from '@/stores/notifications'
import type {
  NativePluginDiagnoseResult,
  NativePluginInfo,
  NativePluginRepository,
} from '@/types/extensions'
import { tx } from '@/utils/locale'

const { t } = useI18n()
const notifications = useNotifications()

const plugins = ref<NativePluginInfo[]>([])
const repositories = ref<NativePluginRepository[]>([])
const sdkApiVersion = ref(1)
const pythonImportAllowed = ref(true)
const busy = ref(false)

const importFormat = ref<'json' | 'python'>('json')
const importFilename = ref('')
const importContent = ref('')
const repoUrl = ref('')
const repoPublicKey = ref('')
const diagnoseReports = ref<Record<string, NativePluginDiagnoseResult>>({})

const sourcePlugins = computed(() => plugins.value.filter((p) => p.kind === 'source'))
const extractorPlugins = computed(() => plugins.value.filter((p) => p.kind === 'extractor'))

function originLabel(origin: NativePluginInfo['origin']): string {
  if (origin === 'local') return t('ui.native_origin_local')
  if (origin === 'installed') return t('ui.native_origin_installed')
  return t('ui.native_origin_bundled')
}

async function fetchCatalog() {
  const data = await api.getNativePlugins()
  plugins.value = data.plugins || []
  repositories.value = data.repositories || []
  sdkApiVersion.value = data.sdkApiVersion || 1
  pythonImportAllowed.value = Boolean(data.pythonImportAllowed)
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

async function diagnosePlugin(pluginId: string) {
  await runAction(async () => {
    diagnoseReports.value[pluginId] = await api.diagnoseNativePlugin(pluginId)
  })
}

async function addRepository() {
  await runAction(async () => {
    await api.addNativePluginRepo({
      url: repoUrl.value.trim(),
      publicKeyPem: repoPublicKey.value.trim(),
    })
    repoUrl.value = ''
    repoPublicKey.value = ''
    await refreshRepositories()
  })
}

async function removeRepository(url: string) {
  await runAction(async () => {
    await api.removeNativePluginRepo(url)
    await fetchCatalog()
  })
}

async function refreshRepositories() {
  await runAction(async () => {
    const data = await api.refreshNativePlugins()
    plugins.value = data.plugins || []
    repositories.value = data.repositories || []
  })
}

onMounted(() => {
  void fetchCatalog().catch(() => {})
})
</script>

<style scoped>
.native-plugins-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.native-plugins-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 12px;
}
.native-plugins-head-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.native-plugins-card h3 {
  margin: 0 0 8px;
}
.native-import-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 10px;
}
.native-import-field {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.native-import-textarea {
  width: 100%;
  font-family: monospace;
  font-size: 12.5px;
  margin-bottom: 10px;
}
.native-import-actions {
  display: flex;
  justify-content: flex-end;
}
.native-repo-form {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 8px;
  margin-top: 10px;
}
.native-repo-list {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.native-repo-list li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.native-repo-url {
  font-size: 12.5px;
  word-break: break-all;
}
.native-plugin-grid {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.native-plugin-item {
  padding: 12px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--bg-soft, rgba(255, 255, 255, 0.02));
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.native-plugin-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.native-plugin-top > div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.native-plugin-sha {
  font-family: monospace;
  font-size: 11px;
  color: var(--muted);
  word-break: break-all;
  margin: 0;
}
.native-plugin-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.native-diagnose-box {
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--panel);
  border: 1px solid var(--line);
  font-size: 12.5px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
@media (max-width: 720px) {
  .native-repo-form {
    grid-template-columns: 1fr;
  }
}
</style>
