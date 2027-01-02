<template>
  <section class="settings-card-pro local-folders-card" data-testid="local-folders-card">
    <div class="settings-card-header-pro">
      <div class="settings-card-icon-pro">
        <FolderSearch :size="20" aria-hidden="true" />
      </div>
      <div>
        <h2 class="settings-card-title-pro">{{ $t('ui.local_folders_title') }}</h2>
        <p class="settings-card-sub-pro">{{ $t('ui.local_folders_desc') }}</p>
      </div>
    </div>

    <div v-if="editable" class="local-folder-form">
      <button
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        data-testid="local-folder-browse-btn"
        @click="browseAndPickFolder"
      >
        <FolderOpen :size="15" aria-hidden="true" />
        <span>{{ $t('ui.local_folders_browse') }}</span>
      </button>
      <input
        v-model="newPath"
        type="text"
        class="input-premium local-folder-input"
        :placeholder="$t('ui.local_folders_path_placeholder')"
        :disabled="busy"
        data-testid="local-folder-path-input"
        @keydown.enter.prevent="addFolder"
      />
      <button
        type="button"
        class="btn btn-primary"
        :disabled="busy || !newPath.trim()"
        data-testid="local-folder-add-btn"
        @click="addFolder"
      >
        <FolderPlus :size="15" aria-hidden="true" />
        <span>{{ $t('ui.local_folders_add') }}</span>
      </button>
      <button
        v-if="folders.length > 0"
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        data-testid="local-folder-scan-btn"
        @click="scanNow"
      >
        <RefreshCw :size="15" aria-hidden="true" />
        <span>{{ busy ? $t('ui.local_folders_scanning') : $t('ui.local_folders_scan') }}</span>
      </button>
      <button
        v-if="hiddenCount > 0"
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        data-testid="local-folder-restore-hidden-btn"
        @click="restoreHidden"
      >
        <RotateCcw :size="15" aria-hidden="true" />
        <span>{{ $t('ui.local_folders_restore_hidden', { count: hiddenCount }) }}</span>
      </button>
    </div>

    <p v-else class="local-folder-readonly">{{ $t('ui.local_folders_host_only') }}</p>

    <div v-if="folders.length === 0" class="local-folder-empty">
      {{ $t('ui.local_folders_empty') }}
    </div>

    <ul v-else class="local-folder-list">
      <li v-for="folder in folders" :key="folder.id" class="local-folder-row">
        <div class="local-folder-meta">
          <strong>{{ folder.label }}</strong>
          <code>{{ folder.path }}</code>
          <span class="local-folder-counts">
            {{
              $t('ui.local_folders_counts', {
                series: folder.seriesCount ?? 0,
                episodes: folder.episodeCount ?? 0,
              })
            }}
          </span>
        </div>
        <button
          v-if="editable"
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          :aria-label="$t('ui.local_folders_remove')"
          @click="removeFolder(folder.id)"
        >
          <Trash2 :size="14" aria-hidden="true" />
        </button>
      </li>
    </ul>

    <p
      v-if="statusMessage"
      role="status"
      class="local-folder-status"
      :class="{ 'is-error': isError }"
    >
      {{ statusMessage }}
    </p>

    <LocalFolderImportModal
      :open="browseModalOpen"
      @close="browseModalOpen = false"
      @imported="onImportedFromBrowser"
    />
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { FolderOpen, FolderPlus, FolderSearch, RefreshCw, RotateCcw, Trash2 } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import { useLibraryStore } from '@/stores/library'
import { hasNativeLocalFolderPicker, pickNativeLocalFolderSelection } from '@/utils/platform'
import LocalFolderImportModal from '@/components/LocalFolderImportModal.vue'

const { t } = useI18n()
const libraryStore = useLibraryStore()

interface WatchFolder {
  id: string
  path: string
  label: string
  seriesCount?: number
  episodeCount?: number
}

const folders = ref<WatchFolder[]>([])
const editable = ref(false)
const hiddenCount = ref(0)
const newPath = ref('')
const busy = ref(false)
const browseModalOpen = ref(false)
const statusMessage = ref('')
const isError = ref(false)

async function browseAndPickFolder() {
  if (busy.value) return
  if (hasNativeLocalFolderPicker()) {
    const picked = await pickNativeLocalFolderSelection()
    if (picked?.path) {
      await addFolderPath(picked.path, picked.label || '')
    }
    return
  }
  browseModalOpen.value = true
}

async function onImportedFromBrowser(result: {
  seriesCount: number
  episodeCount: number
  path: string
}) {
  await loadFolders()
  await libraryStore.fetchFavorites().catch(() => {})
  statusMessage.value = t('ui.local_folders_scan_done', {
    series: result.seriesCount,
    episodes: result.episodeCount,
  })
}

async function loadFolders() {
  try {
    const res = await api.getLocalWatchFolders()
    editable.value = Boolean(res.editable)
    hiddenCount.value = Number(res.hiddenCount || 0)
    folders.value = Array.isArray(res.folders) ? res.folders : []
  } catch {
    editable.value = false
  }
}

async function addFolderPath(path: string, label = '') {
  const clean = path.trim()
  if (!clean || busy.value) return
  busy.value = true
  statusMessage.value = ''
  isError.value = false
  try {
    const res = await api.addLocalWatchFolder(clean, label)
    newPath.value = ''
    await loadFolders()
    await libraryStore.fetchFavorites().catch(() => {})
    statusMessage.value = t('ui.local_folders_scan_done', {
      series: res.scan.seriesCount,
      episodes: res.scan.episodeCount,
    })
  } catch (err) {
    isError.value = true
    statusMessage.value = err instanceof Error ? err.message : t('ui.local_folders_add')
  } finally {
    busy.value = false
  }
}

async function addFolder() {
  await addFolderPath(newPath.value)
}

async function restoreHidden() {
  if (busy.value) return
  busy.value = true
  statusMessage.value = ''
  isError.value = false
  try {
    const res = await api.restoreHiddenLocalSeries()
    await loadFolders()
    await libraryStore.fetchFavorites().catch(() => {})
    statusMessage.value = t('ui.local_folders_scan_done', {
      series: res.scan.seriesCount,
      episodes: res.scan.episodeCount,
    })
  } catch (err) {
    isError.value = true
    statusMessage.value = err instanceof Error ? err.message : t('ui.local_folders_scan')
  } finally {
    busy.value = false
  }
}

async function scanNow() {
  if (busy.value) return
  busy.value = true
  statusMessage.value = ''
  isError.value = false
  try {
    const res = await api.scanLocalWatchFolders()
    await loadFolders()
    await libraryStore.fetchFavorites().catch(() => {})
    statusMessage.value = t('ui.local_folders_scan_done', {
      series: res.seriesCount,
      episodes: res.episodeCount,
    })
  } catch (err) {
    isError.value = true
    statusMessage.value = err instanceof Error ? err.message : t('ui.local_folders_scan')
  } finally {
    busy.value = false
  }
}

async function removeFolder(folderId: string) {
  if (busy.value) return
  busy.value = true
  statusMessage.value = ''
  isError.value = false
  try {
    await api.removeLocalWatchFolder(folderId)
    await loadFolders()
    await libraryStore.fetchFavorites().catch(() => {})
  } catch (err) {
    isError.value = true
    statusMessage.value = err instanceof Error ? err.message : t('ui.local_folders_remove')
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void loadFolders()
})
</script>

<style scoped>
.local-folders-card {
  padding: 24px;
}
.local-folder-form {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 14px;
}
.local-folder-input {
  flex: 1;
  min-width: 220px;
  font-family: monospace;
  font-size: 0.84rem;
}
.local-folder-readonly,
.local-folder-empty {
  margin-top: 12px;
  font-size: 0.85rem;
  color: var(--muted);
}
.local-folder-list {
  list-style: none;
  padding: 0;
  margin: 14px 0 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.local-folder-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--panel-strong);
  border: 1px solid var(--line);
}
.local-folder-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.local-folder-meta code {
  font-size: 0.78rem;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.local-folder-counts {
  font-size: 0.78rem;
  color: var(--accent);
  font-weight: 600;
}
.local-folder-status {
  margin-top: 10px;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--accent);
}
.local-folder-status.is-error {
  color: var(--err, #ef4444);
}
@media (max-width: 768px) {
  .local-folders-card {
    padding: 14px;
  }
}
</style>
