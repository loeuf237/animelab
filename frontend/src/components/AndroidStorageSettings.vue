<template>
  <section v-if="state?.android" class="android-storage settings-card-pro" aria-live="polite">
    <h2>{{ $t('ui.android_permissions') }}</h2>
    <p>
      {{ $t('ui.completed_videos_are_exported_to_shared_storage') }}
    </p>
    <div class="storage-access-row">
      <div>
        <strong>{{ $t('ui.destination_folder') }}</strong>
        <p>{{ state.destination }}</p>
      </div>
      <span :class="state.authorized ? 'badge-ok' : 'badge-err'">{{
        state.authorized ? $t('ui.access_granted') : $t('ui.permission_required')
      }}</span>
    </div>
    <p>
      {{ $t('ui.downloads_animelab_works_without_access_to_all_f') }}
    </p>
    <p v-if="state.subtitleDestination">
      {{ $t('ui.separate_subtitles') }} {{ state.subtitleDestination }}.
      {{ $t('ui.a_folder_authorized_through_the_android_picker_k') }}
    </p>
    <div class="storage-access-actions">
      <button
        type="button"
        class="btn btn-primary"
        :disabled="busy || state.selectionPending"
        @click="act('choose_directory')"
      >
        {{ $t('ui.choose_and_authorize_a_folder') }}
      </button>
      <button
        type="button"
        class="btn btn-secondary"
        :disabled="busy || state.selectionPending"
        @click="act('use_downloads')"
      >
        {{ $t('ui.use_downloads_animelab') }}
      </button>
      <button
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        @click="act('open_downloads')"
      >
        {{ $t('ui.open_folder') }}
      </button>
    </div>
    <p v-if="state.selectionPending">
      {{ $t('ui.choose_a_subfolder_in_the_android_window_then_co') }}
    </p>
    <p v-if="error || state.error || state.exportError" class="storage-access-error" role="alert">
      {{ tx(error || state.error || state.exportError) }}
    </p>
    <div class="storage-access-row">
      <div>
        <strong>{{ $t('ui.download_notifications') }}</strong>
        <p>
          {{ state.notificationsGranted ? $t('ui.access_granted') : $t('ui.permission_required') }}
        </p>
      </div>
      <button
        v-if="!state.notificationsGranted"
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        @click="act('notifications')"
      >
        {{ $t('ui.allow_notifications') }}
      </button>
    </div>
    <div v-if="state.apkInstallSupported !== false" class="storage-access-row">
      <div>
        <strong>{{ $t('ui.apk_extension_installation') }}</strong>
        <p>
          {{ state.installAppsGranted ? $t('ui.access_granted') : $t('ui.permission_required') }}
        </p>
      </div>
      <button
        v-if="!state.installAppsGranted"
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        @click="act('install_apps')"
      >
        {{ $t('ui.grant') }}
      </button>
    </div>
    <div class="storage-access-row">
      <div>
        <strong>{{ $t('ui.background_downloads') }}</strong>
        <p>
          {{ state.batteryUnrestricted ? $t('ui.unrestricted') : $t('ui.optimized_by_android') }}
        </p>
      </div>
      <button
        v-if="!state.batteryUnrestricted"
        type="button"
        class="btn btn-secondary"
        :disabled="busy"
        @click="act('battery')"
      >
        {{ $t('ui.configure_battery') }}
      </button>
    </div>
    <div class="storage-access-row storage-private-box">
      <div class="storage-private-meta">
        <strong>{{ $t('ui.app_private_storage') }}</strong>
        <p>{{ reclaimableSummary }}</p>
        <p class="storage-reassurance">
          {{ $t('ui.videos_already_exported_to_downloads_animelab_yo') }}
        </p>
      </div>
      <button
        type="button"
        class="btn btn-secondary"
        :disabled="busy || cleaning || (state.reclaimableBytes ?? 0) === 0"
        @click="cleanupPrivateStorage"
      >
        {{ cleaning ? $t('ui.cleaning') : $t('ui.free_private_storage') }}
      </button>
    </div>
    <p v-if="cleanupNotice" class="storage-cleanup-notice" role="status">{{ cleanupNotice }}</p>
    <div class="storage-access-actions">
      <button type="button" class="btn btn-secondary" :disabled="busy" @click="act('app_settings')">
        {{ $t('ui.permissions_in_android_settings') }}
      </button>
      <button type="button" class="btn btn-secondary" :disabled="busy" @click="refresh">
        {{ $t('ui.refresh_permissions') }}
      </button>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, type AndroidStorageState } from '@/api/client'
import { tx } from '@/utils/locale'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const state = ref<AndroidStorageState | null>(null)
const busy = ref(false)
const cleaning = ref(false)
const error = ref('')
const cleanupNotice = ref('')
let timer: ReturnType<typeof setInterval> | undefined
let refreshing = false

function formatMb(bytes: number): string {
  return (bytes / (1024 * 1024)).toFixed(1)
}

const reclaimableSummary = computed(() => {
  const reclaimable = state.value?.reclaimableBytes ?? 0
  if (reclaimable <= 0) return t('ui.no_temporary_files_to_clean')
  return `${formatMb(reclaimable)} ${t('ui.mb_reclaimable')}`
})

async function refresh() {
  if (refreshing) return
  refreshing = true
  try {
    state.value = await api.getAndroidStorage()
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  } finally {
    refreshing = false
  }
}

async function act(action: string) {
  busy.value = true
  error.value = ''
  try {
    state.value = await api.androidStorageAction(action)
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  } finally {
    busy.value = false
  }
}

async function cleanupPrivateStorage() {
  if (busy.value || cleaning.value) return
  cleaning.value = true
  error.value = ''
  cleanupNotice.value = ''
  try {
    const res = await api.androidCleanupPrivateStorage()
    if (res.storage) state.value = res.storage
    else await refresh()
    cleanupNotice.value = t('ui.mb_freed_from_private_storage', {
      p0: formatMb(res.freedBytes || 0),
    })
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  } finally {
    cleaning.value = false
  }
}

function handleVisibility() {
  if (!document.hidden) void refresh()
}

onMounted(async () => {
  await refresh()
  if (state.value?.android) {
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', handleVisibility)
    timer = setInterval(() => {
      if (!document.hidden) void refresh()
    }, 4000)
  }
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
  window.removeEventListener('focus', refresh)
  document.removeEventListener('visibilitychange', handleVisibility)
})
</script>

<style scoped>
.android-storage {
  padding: 16px;
}
.android-storage h2 {
  margin: 0 0 12px;
  font-size: 1.15rem;
}
.android-storage p {
  color: var(--text-secondary);
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.storage-access-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin: 20px 0 12px;
}
.storage-access-row p {
  margin: 6px 0;
}
.storage-private-box {
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.storage-private-meta {
  flex: 1;
  min-width: min(240px, 100%);
}
.storage-reassurance {
  font-size: 0.82rem;
  color: var(--muted);
}
.storage-cleanup-notice {
  color: #34d399 !important;
  font-size: 0.88rem;
  font-weight: 500;
}
.storage-access-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: 16px 0;
}
.storage-access-actions .btn {
  max-width: 100%;
  white-space: normal;
  text-align: center;
}
.storage-access-error {
  color: var(--danger, #ef4444) !important;
}
</style>
