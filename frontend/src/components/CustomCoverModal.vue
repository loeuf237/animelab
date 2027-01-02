<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="cover-modal-backdrop"
      data-testid="custom-cover-modal"
      @click.self="onClose"
    >
      <div
        class="cover-modal-card glass-panel"
        role="dialog"
        aria-modal="true"
        :aria-label="$t('ui.custom_cover_title')"
        @click.stop
      >
        <header class="cover-modal-head">
          <div class="cover-modal-title-wrap">
            <ImagePlus :size="18" aria-hidden="true" />
            <div>
              <h3>{{ $t('ui.custom_cover_title') }}</h3>
              <p v-if="seriesTitle" class="cover-modal-sub">{{ seriesTitle }}</p>
            </div>
          </div>
          <button
            type="button"
            class="cover-close-btn"
            :aria-label="$t('ui.close')"
            :disabled="busy"
            @click="onClose"
          >
            <X :size="17" aria-hidden="true" />
          </button>
        </header>

        <div class="cover-modal-body">
          <div class="cover-preview-frame">
            <img
              v-if="previewSrc"
              :src="previewSrc"
              :alt="seriesTitle"
              class="cover-preview-img"
              data-testid="custom-cover-preview"
            />
            <GenericCoverArtwork v-else :title="seriesTitle" />
          </div>

          <div class="cover-picker-controls">
            <input
              ref="fileInputRef"
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif,image/avif,image/*"
              class="sr-only"
              data-testid="custom-cover-file-input"
              @change="onFileSelected"
            />
            <button
              type="button"
              class="btn btn-secondary"
              :disabled="busy"
              data-testid="custom-cover-choose-btn"
              @click="triggerFilePicker"
            >
              <Upload :size="15" aria-hidden="true" />
              <span>{{ $t('ui.custom_cover_choose') }}</span>
            </button>

            <p v-if="selectedFile" class="cover-file-meta">
              {{ selectedFile.name }} · {{ formattedFileSize }}
            </p>
            <p v-else class="cover-file-hint">{{ $t('ui.custom_cover_hint') }}</p>
            <p v-if="errorMsg" class="cover-error" role="alert">{{ errorMsg }}</p>
          </div>
        </div>

        <footer class="cover-modal-foot">
          <button
            v-if="hasCustomCover"
            type="button"
            class="btn btn-secondary btn-sm cover-reset-btn"
            :disabled="busy"
            data-testid="custom-cover-reset-btn"
            @click="onResetCover"
          >
            <RotateCcw :size="14" aria-hidden="true" />
            <span>{{ $t('ui.custom_cover_reset') }}</span>
          </button>
          <div class="cover-modal-foot-right">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="busy"
              @click="onClose"
            >
              {{ $t('ui.cancel') }}
            </button>
            <button
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="busy || !selectedFile"
              data-testid="custom-cover-save-btn"
              @click="onSaveCover"
            >
              <span>{{ busy ? $t('ui.working_2') : $t('ui.save') }}</span>
            </button>
          </div>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { ImagePlus, RotateCcw, Upload, X } from 'lucide-vue-next'
import { api } from '@/api/client'
import { proxyImageUrl } from '@/utils/media'
import { useEscapeKey } from '@/utils/clickOutside'
import GenericCoverArtwork from '@/components/GenericCoverArtwork.vue'

const props = defineProps<{
  open: boolean
  seriesUrl: string
  seriesTitle: string
  currentImageUrl?: string | null
  hasCustomCover?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'updated', payload: { coverUrl: string; hasCustomCover: boolean }): void
}>()

const fileInputRef = ref<HTMLInputElement | null>(null)
const selectedFile = ref<File | null>(null)
const objectUrl = ref('')
const busy = ref(false)
const errorMsg = ref('')

const previewSrc = computed(() => {
  if (objectUrl.value) return objectUrl.value
  const raw = (props.currentImageUrl || '').trim()
  return raw ? proxyImageUrl(raw) : ''
})

const formattedFileSize = computed(() => {
  if (!selectedFile.value) return ''
  const bytes = selectedFile.value.size
  if (bytes < 1024) return `${bytes} o`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} Ko`
  return `${(bytes / (1024 * 1024)).toFixed(2)} Mo`
})

function revokePreview() {
  if (objectUrl.value) {
    URL.revokeObjectURL(objectUrl.value)
    objectUrl.value = ''
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      errorMsg.value = ''
      selectedFile.value = null
      revokePreview()
      if (fileInputRef.value) fileInputRef.value.value = ''
    } else {
      revokePreview()
    }
  },
)

onUnmounted(() => {
  revokePreview()
})

useEscapeKey(
  computed(() => props.open && !busy.value),
  onClose,
)

function onClose() {
  if (!busy.value) emit('close')
}

function triggerFilePicker() {
  fileInputRef.value?.click()
}

function onFileSelected(event: Event) {
  const input = event.target as HTMLInputElement | null
  const file = input?.files?.[0] || null
  errorMsg.value = ''
  revokePreview()
  selectedFile.value = null
  if (!file) return
  if (file.size > 10 * 1024 * 1024) {
    errorMsg.value = 'Image > 10 Mo.'
    return
  }
  selectedFile.value = file
  objectUrl.value = URL.createObjectURL(file)
}

async function onSaveCover() {
  if (!selectedFile.value || busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    const res = await api.uploadFavoriteCover(props.seriesUrl, selectedFile.value)
    emit('updated', { coverUrl: res.coverUrl, hasCustomCover: true })
    emit('close')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Upload failed'
  } finally {
    busy.value = false
  }
}

async function onResetCover() {
  if (busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    const res = await api.resetFavoriteCover(props.seriesUrl)
    emit('updated', { coverUrl: res.coverUrl || '', hasCustomCover: false })
    emit('close')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Reset failed'
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.cover-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1320;
  background: rgba(5, 8, 16, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.cover-modal-card {
  width: min(440px, 100%);
  display: flex;
  flex-direction: column;
  background: var(--panel);
  color: var(--text);
  border: 1px solid var(--line);
  border-radius: 18px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  overflow: hidden;
}

.cover-modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px 12px;
  border-bottom: 1px solid var(--line);
}

.cover-modal-title-wrap {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  color: var(--accent);
}

.cover-modal-title-wrap h3 {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  color: var(--text);
}

.cover-modal-sub {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--muted);
}

.cover-close-btn {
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

.cover-modal-body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 20px 18px;
}

.cover-preview-frame {
  width: 156px;
  aspect-ratio: 2 / 3;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid var(--line-strong, var(--line));
  background: var(--panel-strong);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.25);
}

.cover-preview-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.cover-picker-controls {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  width: 100%;
  text-align: center;
}

.cover-file-meta {
  margin: 0;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--accent);
  overflow-wrap: anywhere;
}

.cover-file-hint {
  margin: 0;
  font-size: 0.78rem;
  color: var(--muted);
}

.cover-error {
  margin: 0;
  font-size: 0.8rem;
  color: var(--err, #ef4444);
}

.cover-modal-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 18px 16px;
  border-top: 1px solid var(--line);
  flex-wrap: wrap;
}

.cover-modal-foot-right {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
</style>
