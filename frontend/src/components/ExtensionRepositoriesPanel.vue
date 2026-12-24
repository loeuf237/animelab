<template>
  <div class="anikku-repo-page" data-testid="extension-directory-modal">
    <!-- Anikku-style top app bar -->
    <header class="anikku-repo-topbar">
      <button
        type="button"
        class="anikku-repo-icon-btn"
        :aria-label="$t('ui.back_2')"
        :title="$t('ui.back_2')"
        @click="$emit('close')"
      >
        <ArrowLeft :size="22" aria-hidden="true" />
      </button>
      <h2 class="anikku-repo-title">{{ $t('ui.extension_directory') }}</h2>
      <button
        type="button"
        class="anikku-repo-icon-btn"
        :class="{ 'is-spinning': refreshing }"
        :disabled="refreshing || busy"
        :aria-label="$t('ui.refresh')"
        :title="$t('ui.refresh')"
        @click="refreshAll"
      >
        <RefreshCw :size="20" aria-hidden="true" />
      </button>
    </header>

    <div class="anikku-repo-body">
      <p v-if="error" role="alert" class="anikku-repo-error">{{ error }}</p>

      <div v-if="!repositories.length && !loading" class="anikku-repo-empty">
        <p>{{ $t('ui.no_repositories_configured') }}</p>
      </div>

      <div v-else class="anikku-repo-list">
        <article
          v-for="repository in repositories"
          :key="repository.id"
          class="anikku-repo-card"
          :class="{ 'is-hidden': !repository.is_active }"
        >
          <div class="anikku-repo-card-head">
            <ExtensionAvatar
              :name="repository.name || repository.url"
              :src="repoIcon(repository)"
            />
            <div class="anikku-repo-card-info">
              <strong class="anikku-repo-name">{{ repository.name }}</strong>
              <span v-if="!repository.is_active" class="anikku-repo-hidden-pill">
                {{ $t('ui.repository_hidden') }}
              </span>
            </div>
          </div>

          <p v-if="repository.last_error" role="alert" class="anikku-repo-alert">
            {{ $t('ui.last_refresh_failed') }} {{ repository.last_error }}
          </p>

          <div v-if="repository.pending_signing_key" class="anikku-repo-key-alert">
            <p>{{ $t('ui.the_advertised_signer_changed_new_installations') }}</p>
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="busy"
              @click="approve(repository)"
            >
              {{ $t('ui.review_and_approve_new_key') }}
            </button>
          </div>

          <div class="anikku-repo-actions">
            <button
              type="button"
              class="anikku-repo-action-btn"
              :title="$t('ui.open_source_website')"
              :aria-label="$t('ui.open_source_website')"
              @click="openRepoWebsite(repository)"
            >
              <ExternalLink :size="20" aria-hidden="true" />
            </button>

            <button
              type="button"
              class="anikku-repo-action-btn"
              :title="$t('ui.copy_url')"
              :aria-label="$t('ui.copy_url')"
              @click="copyUrl(repository.url)"
            >
              <Copy :size="20" aria-hidden="true" />
            </button>

            <button
              type="button"
              class="anikku-repo-action-btn"
              :disabled="busy"
              :title="repository.is_active ? $t('ui.hide_repository') : $t('ui.show_repository')"
              :aria-label="
                repository.is_active ? $t('ui.hide_repository') : $t('ui.show_repository')
              "
              @click="toggle(repository.id, !repository.is_active)"
            >
              <EyeOff v-if="repository.is_active" :size="20" aria-hidden="true" />
              <Eye v-else :size="20" aria-hidden="true" />
            </button>

            <button
              type="button"
              class="anikku-repo-action-btn anikku-repo-delete-btn"
              :disabled="busy"
              :title="$t('ui.delete')"
              :aria-label="$t('ui.delete')"
              @click="pendingDelete = repository"
            >
              <Trash2 :size="20" aria-hidden="true" />
            </button>
          </div>
        </article>
      </div>
    </div>

    <!-- Material 3 Floating Action Button (+ Ajouter) -->
    <button
      type="button"
      class="anikku-repo-fab"
      :disabled="busy"
      data-testid="add-repo-fab"
      @click="openAddDialog"
    >
      <Plus :size="20" aria-hidden="true" />
      <span>{{ $t('ui.add') }}</span>
    </button>

    <!-- Anikku-style Add Repository Dialog -->
    <Teleport to="body">
      <div
        v-if="addDialogOpen"
        class="dialog-overlay anikku-add-repo-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="$t('ui.add_repository')"
        @click.self="closeAddDialog"
      >
        <form
          class="anikku-add-repo-dialog"
          :style="addSwipe.swipeStyle.value"
          @submit.prevent="submitAddRepo"
          @touchstart.passive="addSwipe.onTouchStart"
          @touchmove.passive="addSwipe.onTouchMove"
          @touchend="addSwipe.onTouchEnd"
          @touchcancel="addSwipe.onTouchCancel"
        >
          <h3>{{ $t('ui.add_repository') }}</h3>
          <p class="anikku-add-repo-desc">{{ $t('ui.add_repository_hint') }}</p>

          <div class="anikku-m3-field">
            <label for="anikku-repo-url-input" class="anikku-m3-label">
              {{ $t('ui.repository_url') }}
            </label>
            <input
              id="anikku-repo-url-input"
              ref="urlInput"
              v-model="newRepoUrl"
              type="url"
              class="anikku-m3-input"
              required
              autocomplete="off"
              spellcheck="false"
            />
            <span class="anikku-m3-helper">{{ $t('ui.required_field') }}</span>
          </div>

          <p v-if="addError" role="alert" class="anikku-repo-error">{{ addError }}</p>

          <div class="anikku-add-repo-actions">
            <button
              type="button"
              class="anikku-text-btn"
              :disabled="importing"
              @click="closeAddDialog"
            >
              {{ $t('ui.cancel') }}
            </button>
            <button
              type="submit"
              class="anikku-text-btn anikku-text-btn-primary"
              :disabled="importing || !newRepoUrl.trim()"
            >
              {{ importing ? $t('ui.importing_2') : $t('ui.add') }}
            </button>
          </div>
        </form>
      </div>
    </Teleport>

    <!-- Signer Key Change Approval -->
    <ConfirmDialog
      :open="Boolean(pendingApproval)"
      :title="$t('ui.approve_this_repository_signer_change')"
      :confirm-label="$t('ui.approve')"
      :busy="busy"
      @cancel="pendingApproval = null"
      @confirm="confirmApprove"
    >
      <template v-if="pendingApproval">
        <p>
          <strong>{{ pendingApproval.name }}</strong>
        </p>
        <p>{{ pendingApproval.signing_key }} → {{ pendingApproval.pending_signing_key }}</p>
      </template>
    </ConfirmDialog>

    <!-- Delete Repository Confirmation -->
    <ConfirmDialog
      :open="Boolean(pendingDelete)"
      :title="$t('ui.delete_repository_title')"
      :confirm-label="$t('ui.delete')"
      :busy="busy"
      danger
      @cancel="pendingDelete = null"
      @confirm="confirmDelete"
    >
      <p v-if="pendingDelete">
        {{ $t('ui.delete_repository_body', { p0: pendingDelete.name }) }}
      </p>
    </ConfirmDialog>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import {
  ArrowLeft,
  Copy,
  ExternalLink,
  Eye,
  EyeOff,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-vue-next'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import { api } from '@/api/client'
import { useNotifications } from '@/stores/notifications'
import { useVerificationStore } from '@/stores/verification'
import { useSwipeDismiss } from '@/utils/swipeDismiss'
import type { ExtensionRepository } from '@/types/api'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const notifications = useNotifications()
const verification = useVerificationStore()
const emit = defineEmits<{ changed: []; close: [] }>()

function openRepoWebsite(repository: ExtensionRepository) {
  const url = repoWebsite(repository)
  if (!url) return
  if (verification.canOpenWebView) {
    void verification.openWebView(url)
  } else {
    window.open(url, '_blank', 'noopener,noreferrer')
  }
}

const repositories = ref<ExtensionRepository[]>([])
const loading = ref(false)
const busy = ref(false)
const refreshing = ref(false)
const error = ref('')

const addDialogOpen = ref(false)
const newRepoUrl = ref('')
const importing = ref(false)
const addError = ref('')
const urlInput = ref<HTMLInputElement | null>(null)

const pendingApproval = ref<ExtensionRepository | null>(null)
const pendingDelete = ref<ExtensionRepository | null>(null)
const addSwipe = useSwipeDismiss(() => {
  if (!importing.value) closeAddDialog()
})

function repoMeta(repository: ExtensionRepository): Record<string, unknown> {
  const raw = (repository as unknown as { metadata_json?: string }).metadata_json
  if (!raw || typeof raw !== 'string') return {}
  try {
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>) : {}
  } catch {
    return {}
  }
}

function repoIcon(repository: ExtensionRepository): string {
  const meta = repoMeta(repository)
  const icon = meta.icon || meta.iconUrl || meta.logo
  if (typeof icon === 'string' && /^https?:/.test(icon)) return icon
  return ''
}

function repoWebsite(repository: ExtensionRepository): string {
  const meta = repoMeta(repository)
  const site = meta.website || meta.homepage
  if (typeof site === 'string' && /^https?:/.test(site)) return site
  return repository.url
}

async function reload() {
  loading.value = true
  try {
    repositories.value = (await api.extensionRepositories()).repositories.filter((r) =>
      /^https?:/.test(r.url),
    )
  } finally {
    loading.value = false
  }
}

async function refreshAll() {
  if (refreshing.value || busy.value) return
  refreshing.value = true
  error.value = ''
  try {
    await api.checkExtensionUpdates()
    await reload()
    emit('changed')
    notifications.notify(t('ui.refresh'), 'success')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    refreshing.value = false
  }
}

async function copyUrl(url: string) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(url)
    } else {
      const area = document.createElement('textarea')
      area.value = url
      area.style.position = 'fixed'
      area.style.opacity = '0'
      document.body.appendChild(area)
      area.select()
      document.execCommand('copy')
      document.body.removeChild(area)
    }
    notifications.notify(t('ui.url_copied'), 'success')
  } catch {
    notifications.notify(url, 'info')
  }
}

async function toggle(id: number, enabled: boolean) {
  busy.value = true
  error.value = ''
  try {
    await api.setExtensionRepository(id, enabled)
    await reload()
    emit('changed')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    busy.value = false
  }
}

function approve(repository: ExtensionRepository) {
  if (!repository.pending_signing_key) return
  pendingApproval.value = repository
}

async function confirmApprove() {
  const repository = pendingApproval.value
  const key = repository?.pending_signing_key
  if (!repository || !key) return
  busy.value = true
  try {
    await api.approveExtensionRepositoryKey(repository.id, key)
    pendingApproval.value = null
    await reload()
    emit('changed')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    busy.value = false
  }
}

async function confirmDelete() {
  const repository = pendingDelete.value
  if (!repository) return
  busy.value = true
  error.value = ''
  try {
    await api.deleteExtensionRepository(repository.id)
    pendingDelete.value = null
    await reload()
    emit('changed')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    busy.value = false
  }
}

async function openAddDialog() {
  addError.value = ''
  newRepoUrl.value = ''
  addDialogOpen.value = true
  await nextTick()
  urlInput.value?.focus()
}

function closeAddDialog() {
  if (importing.value) return
  addDialogOpen.value = false
}

async function submitAddRepo() {
  const url = newRepoUrl.value.trim()
  if (!url || importing.value) return
  importing.value = true
  addError.value = ''
  try {
    await api.importExtensionRepo(url)
    addDialogOpen.value = false
    newRepoUrl.value = ''
    await reload()
    emit('changed')
  } catch (failure) {
    addError.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    importing.value = false
  }
}

onMounted(() => {
  void reload().catch(() => {
    repositories.value = []
  })
})

defineExpose({ reload })
</script>

<style scoped>
.anikku-repo-page {
  position: relative;
  width: 100%;
  height: 100%;
  background: var(--bg);
  color: var(--text);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.anikku-repo-topbar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 58px;
  padding: calc(env(safe-area-inset-top, 0px) + 6px) 12px 6px;
  background: var(--topbar-bg, var(--bg));
  flex-shrink: 0;
}

.anikku-repo-title {
  margin: 0;
  flex: 1;
  font-size: 1.25rem;
  font-weight: 500;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.anikku-repo-icon-btn {
  width: 42px;
  height: 42px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.anikku-repo-icon-btn:hover {
  background: var(--panel-subtle);
}

.anikku-repo-icon-btn.is-spinning svg {
  animation: repo-spin 0.8s linear infinite;
}

@keyframes repo-spin {
  to {
    transform: rotate(360deg);
  }
}

.anikku-repo-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px 16px 96px;
}

.anikku-repo-empty {
  text-align: center;
  color: var(--muted);
  padding: 48px 16px;
  font-size: 0.95rem;
}

.anikku-repo-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 680px;
  margin: 0 auto;
}

.anikku-repo-card {
  background: var(--panel);
  border-radius: 16px;
  padding: 16px 16px 10px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: opacity 0.2s ease;
}

.anikku-repo-card.is-hidden {
  opacity: 0.62;
}

.anikku-repo-card-head {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.anikku-repo-card-info {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.anikku-repo-name {
  font-size: 1.05rem;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.anikku-repo-hidden-pill {
  font-size: 0.72rem;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--panel-strong);
  color: var(--muted);
}

.anikku-repo-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
}

.anikku-repo-action-btn {
  width: 40px;
  height: 40px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  cursor: pointer;
}

.anikku-repo-action-btn:hover {
  background: var(--panel-strong);
}

.anikku-repo-delete-btn:hover {
  color: var(--red);
}

.anikku-repo-alert,
.anikku-repo-error {
  margin: 0;
  font-size: 0.85rem;
  color: var(--red);
  overflow-wrap: anywhere;
}

.anikku-repo-key-alert {
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--panel-strong);
  font-size: 0.82rem;
  color: var(--muted);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.anikku-repo-key-alert p {
  margin: 0;
}

.anikku-repo-fab {
  position: fixed;
  right: 20px;
  bottom: max(24px, calc(env(safe-area-inset-bottom, 0px) + 20px));
  height: 54px;
  padding: 0 20px;
  border-radius: 16px;
  border: none;
  background: var(--accent-container);
  color: var(--on-accent-container);
  font-size: 0.96rem;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
  cursor: pointer;
  z-index: 10;
}

.anikku-repo-fab:hover {
  filter: brightness(1.08);
}

/* Centered Anikku Add Repository Dialog */
.anikku-add-repo-overlay {
  position: fixed;
  inset: 0;
  z-index: 1300;
  background: rgba(0, 0, 0, 0.62);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.anikku-add-repo-dialog {
  width: 100%;
  max-width: 380px;
  background: var(--panel-strong);
  border-radius: 28px;
  padding: 24px 24px 18px;
  box-shadow: var(--shadow);
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.anikku-add-repo-dialog h3 {
  margin: 0;
  font-size: 1.4rem;
  font-weight: 500;
  color: var(--text);
}

.anikku-add-repo-desc {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.5;
  color: var(--muted);
}

.anikku-m3-field {
  position: relative;
  display: flex;
  flex-direction: column;
  margin-top: 6px;
}

.anikku-m3-label {
  position: absolute;
  top: -9px;
  left: 12px;
  padding: 0 6px;
  background: var(--panel-strong);
  font-size: 0.78rem;
  color: var(--accent);
  pointer-events: none;
}

.anikku-m3-input {
  width: 100%;
  height: 54px;
  padding: 14px 14px 12px;
  border-radius: 6px;
  border: 2px solid var(--accent);
  background: transparent;
  color: var(--text);
  font-size: 0.95rem;
  outline: none;
  box-sizing: border-box;
}

.anikku-m3-helper {
  margin-top: 5px;
  padding-left: 14px;
  font-size: 0.76rem;
  color: var(--muted);
}

.anikku-add-repo-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 4px;
}

.anikku-text-btn {
  border: none;
  background: transparent;
  color: var(--accent);
  font-size: 0.92rem;
  font-weight: 600;
  padding: 10px 14px;
  border-radius: 999px;
  cursor: pointer;
}

.anikku-text-btn:hover:not(:disabled) {
  background: var(--panel-subtle);
}

.anikku-text-btn:disabled {
  color: var(--faint);
  cursor: default;
}
</style>
