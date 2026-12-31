<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="folder-modal-backdrop"
      data-testid="local-folder-import-modal"
      @click.self="$emit('close')"
    >
      <div
        class="folder-modal-card glass-panel"
        role="dialog"
        aria-modal="true"
        :aria-label="$t('ui.library_import_local_folder')"
        @click.stop
      >
        <header class="folder-modal-head">
          <div class="folder-modal-title">
            <FolderPlus :size="18" aria-hidden="true" />
            <h3>{{ $t('ui.library_import_local_folder') }}</h3>
          </div>
          <button
            type="button"
            class="folder-close-btn"
            :aria-label="$t('ui.close')"
            @click="$emit('close')"
          >
            <X :size="17" aria-hidden="true" />
          </button>
        </header>

        <form class="folder-path-form" @submit.prevent="importPath(pathInput)">
          <input
            v-model="pathInput"
            type="text"
            class="input-premium folder-path-input"
            :placeholder="$t('ui.local_folders_path_placeholder')"
            data-testid="local-import-path-input"
            :disabled="busy"
          />
          <button
            type="submit"
            class="btn btn-primary btn-sm"
            :disabled="busy || !pathInput.trim()"
            data-testid="local-import-confirm-btn"
          >
            <FolderPlus :size="15" aria-hidden="true" />
            <span>{{ $t('ui.local_folders_import_this') }}</span>
          </button>
        </form>

        <p v-if="errorMsg" class="folder-error" role="alert">{{ errorMsg }}</p>

        <div class="folder-nav-bar">
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="loading || !parentPath"
            @click="parentPath && loadDir(parentPath)"
          >
            <ArrowUp :size="14" aria-hidden="true" />
            <span>{{ $t('ui.local_folders_parent') }}</span>
          </button>
          <code class="folder-current-code">{{ currentPath || '/' }}</code>
        </div>

        <div class="folder-list-body">
          <div v-if="loading" class="folder-state">{{ $t('ui.loading') }}</div>
          <div v-else-if="directories.length === 0" class="folder-state">
            {{ $t('ui.local_folders_no_subdirs') }}
          </div>
          <ul v-else class="folder-entries">
            <li v-for="dir in directories" :key="dir.path">
              <button type="button" class="folder-entry-btn" @click="loadDir(dir.path)">
                <Folder :size="16" aria-hidden="true" />
                <span>{{ dir.name }}</span>
              </button>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ArrowUp, Folder, FolderPlus, X } from 'lucide-vue-next'
import { api } from '@/api/client'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'imported', result: { seriesCount: number; episodeCount: number; path: string }): void
}>()

const pathInput = ref('')
const currentPath = ref('')
const parentPath = ref<string | null>(null)
const directories = ref<{ name: string; path: string }[]>([])
const loading = ref(false)
const busy = ref(false)
const errorMsg = ref('')

async function loadDir(targetPath = '') {
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await api.browseLocalWatchDirectories(targetPath)
    currentPath.value = res.currentPath || ''
    parentPath.value = res.parentPath ?? null
    pathInput.value = res.currentPath || targetPath
    directories.value = Array.isArray(res.directories) ? res.directories : []
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Unable to browse folder'
  } finally {
    loading.value = false
  }
}

async function importPath(rawPath: string) {
  const cleaned = rawPath.trim()
  if (!cleaned || busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    const res = await api.addLocalWatchFolder(cleaned)
    emit('imported', {
      seriesCount: res.scan.seriesCount,
      episodeCount: res.scan.episodeCount,
      path: cleaned,
    })
    emit('close')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Import failed'
  } finally {
    busy.value = false
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      void loadDir(currentPath.value)
    }
  },
)
</script>

<style scoped>
.folder-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 360;
  background: rgba(5, 8, 16, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.folder-modal-card {
  width: min(540px, 100%);
  max-height: 80dvh;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  color: var(--text);
  border: 1px solid var(--line);
  border-radius: 18px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  overflow: hidden;
}

.folder-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--line);
}

.folder-modal-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--accent);
}

.folder-modal-title h3 {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  color: var(--text);
}

.folder-close-btn {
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

.folder-path-form {
  display: flex;
  gap: 8px;
  padding: 12px 18px 8px;
}

.folder-path-input {
  flex: 1;
  min-width: 0;
  font-family: monospace;
  font-size: 0.82rem;
}

.folder-error {
  margin: 0 18px 8px;
  font-size: 0.82rem;
  color: var(--err, #ef4444);
}

.folder-nav-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 18px 10px;
}

.folder-current-code {
  font-size: 0.78rem;
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.folder-list-body {
  flex: 1;
  min-height: 180px;
  overflow-y: auto;
  padding: 0 18px 16px;
}

.folder-state {
  padding: 28px 12px;
  text-align: center;
  color: var(--muted);
  font-size: 0.86rem;
}

.folder-entries {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.folder-entry-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: var(--panel-strong);
  color: var(--text);
  font-size: 0.86rem;
  text-align: left;
  cursor: pointer;
}

.folder-entry-btn:hover {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, var(--panel-strong));
}
</style>
