<template>
  <section class="settings-card-pro backup-card" data-testid="portable-backup-card">
    <div class="settings-card-header-pro">
      <div class="settings-card-icon-pro">
        <Archive :size="20" aria-hidden="true" />
      </div>
      <div>
        <h2 class="settings-card-title-pro">{{ $t('ui.portable_backup_title') }}</h2>
        <p class="settings-card-sub-pro">{{ $t('ui.portable_backup_desc') }}</p>
      </div>
    </div>

    <div class="backup-controls">
      <button
        type="button"
        class="btn btn-primary"
        :disabled="busy"
        data-testid="portable-backup-export-btn"
        @click="exportBackup"
      >
        <Download :size="15" aria-hidden="true" />
        <span>{{
          busyMode === 'export'
            ? $t('ui.portable_backup_exporting')
            : $t('ui.portable_backup_export')
        }}</span>
      </button>

      <div class="backup-mode-group" role="group" :aria-label="$t('ui.portable_backup_import')">
        <button
          type="button"
          class="backup-mode-btn"
          :class="{ active: importMode === 'merge' }"
          @click="importMode = 'merge'"
        >
          {{ $t('ui.portable_backup_mode_merge') }}
        </button>
        <button
          type="button"
          class="backup-mode-btn"
          :class="{ active: importMode === 'replace' }"
          @click="importMode = 'replace'"
        >
          {{ $t('ui.portable_backup_mode_replace') }}
        </button>
      </div>

      <button
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        data-testid="portable-backup-import-btn"
        @click="triggerFilePicker"
      >
        <Upload :size="15" aria-hidden="true" />
        <span>{{
          busyMode === 'import'
            ? $t('ui.portable_backup_importing')
            : $t('ui.portable_backup_import')
        }}</span>
      </button>

      <input
        ref="fileInput"
        type="file"
        accept=".json,.gz,.tachibk,.proto.gz,application/json,application/gzip"
        class="backup-hidden-input"
        data-testid="portable-backup-file-input"
        @change="onFileSelected"
      />
    </div>

    <p class="backup-note">{{ $t('ui.portable_backup_privacy_note') }}</p>
    <p
      v-if="statusMessage"
      role="status"
      class="backup-status"
      :class="{ 'is-error': isError }"
      data-testid="portable-backup-status"
    >
      {{ statusMessage }}
    </p>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Archive, Download, Upload } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import { useLibraryStore } from '@/stores/library'

const { t } = useI18n()
const libraryStore = useLibraryStore()

const busyMode = ref<'export' | 'import' | null>(null)
const busy = computed(() => busyMode.value !== null)
const importMode = ref<'merge' | 'replace'>('merge')
const statusMessage = ref('')
const isError = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

async function exportBackup() {
  busyMode.value = 'export'
  statusMessage.value = ''
  isError.value = false
  let objectUrl: string | null = null
  try {
    const payload = await api.exportFullBackup()
    const json = JSON.stringify(payload, null, 2)
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    objectUrl = URL.createObjectURL(new Blob([json], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = `animelab-backup-${stamp}.json`
    document.body.appendChild(link)
    link.click()
    link.remove()
    statusMessage.value = t('ui.portable_backup_exported')
  } catch (err) {
    isError.value = true
    statusMessage.value = err instanceof Error ? err.message : t('ui.portable_backup_export')
  } finally {
    busyMode.value = null
    if (objectUrl) setTimeout(() => URL.revokeObjectURL(objectUrl!), 1000)
  }
}

function triggerFilePicker() {
  fileInput.value?.click()
}

async function onFileSelected(event: Event) {
  const input = event.target as HTMLInputElement | null
  const file = input?.files?.[0]
  if (!file) return
  busyMode.value = 'import'
  statusMessage.value = ''
  isError.value = false
  try {
    const res = await api.importFullBackup(file, importMode.value)
    await libraryStore.fetchFavorites().catch(() => {})
    statusMessage.value = t('ui.portable_backup_imported_summary', {
      favorites: res.favoritesImported,
      progress: res.watchProgressImported,
      playback: res.playbackProgressImported,
      repos: res.repositoriesImported,
    })
  } catch (err) {
    isError.value = true
    statusMessage.value = err instanceof Error ? err.message : t('ui.portable_backup_import')
  } finally {
    busyMode.value = null
    if (input) input.value = ''
  }
}
</script>

<style scoped>
.backup-card {
  padding: 24px;
}
.backup-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 14px;
}
.backup-mode-group {
  display: inline-flex;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  overflow: hidden;
  background: var(--panel-strong);
}
.backup-mode-btn {
  border: 0;
  background: transparent;
  color: var(--muted);
  padding: 6px 12px;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
}
.backup-mode-btn.active {
  background: var(--accent-container);
  color: var(--on-accent-container);
}
.backup-hidden-input {
  display: none;
}
.backup-note {
  margin-top: 12px;
  font-size: 0.84rem;
  color: var(--muted);
}
.backup-status {
  margin-top: 8px;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--accent);
}
.backup-status.is-error {
  color: var(--err, #ef4444);
}
@media (max-width: 768px) {
  .backup-card {
    padding: 14px;
  }
}
</style>
