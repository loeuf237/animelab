<template>
  <section class="app-update-settings">
    <h2>{{ $t('ui.application_and_updates') }}</h2>
    <p class="update-version-text">
      {{ $t('ui.installed_version', { p0: flow.snapshot?.currentVersion || '—' }) }}
    </p>

    <div class="update-switch-row">
      <span class="update-row-label">{{ $t('ui.check_for_updates_on_startup') }}</span>
      <label class="toggle-switch">
        <input
          type="checkbox"
          :checked="flow.snapshot?.preferences.checkUpdates ?? true"
          :aria-label="$t('ui.check_for_updates_on_startup')"
          @change="changeAutomatic"
        />
        <span class="toggle-slider"></span>
      </label>
    </div>

    <label class="update-channel update-channel-desktop">
      <span>{{ $t('ui.update_channel') }}</span>
      <select
        class="input-premium"
        :value="flow.snapshot?.preferences.updateChannel || 'beta'"
        @change="changeChannel(($event.target as HTMLSelectElement).value)"
      >
        <option value="stable">{{ $t('ui.stable') }}</option>
        <option value="beta">{{ $t('ui.beta') }}</option>
      </select>
    </label>

    <button
      type="button"
      class="update-channel-mobile"
      :aria-label="$t('ui.update_channel')"
      @click="channelSheetOpen = true"
    >
      <span class="update-channel-mobile-text">
        <span class="update-row-label">{{ $t('ui.update_channel') }}</span>
        <small class="update-channel-mobile-val">{{ currentChannelLabel }}</small>
      </span>
      <ChevronRight :size="18" class="update-chevron" aria-hidden="true" />
    </button>

    <div class="update-actions">
      <button type="button" class="btn btn-primary" :disabled="flow.checking" @click="check">
        {{ flow.checking ? $t('ui.checking') : $t('ui.check_now') }}
      </button>
      <button type="button" class="btn btn-secondary" @click="flow.screen = 'theme'">
        {{ $t('ui.run_setup_again') }}
      </button>
    </div>

    <p v-if="status" role="status">{{ tx(status) }}</p>

    <div v-if="flow.update?.status === 'available'" class="update-actions" style="margin-top: 10px">
      <button
        v-if="applyActionLabel"
        type="button"
        class="btn btn-primary"
        :disabled="flow.installing"
        @click="flow.applyInstalledUpdate()"
      >
        {{ tx(applyActionLabel) }}
      </button>
      <button
        v-else
        type="button"
        class="btn btn-primary"
        :disabled="flow.installing"
        @click="flow.installUpdate()"
      >
        {{ flow.installing ? $t('ui.installing') : $t('ui.download_and_install') }}
        {{ flow.update.release?.version }}
      </button>
      <button type="button" class="btn btn-secondary" @click="flow.screen = 'update'">
        {{ $t('ui.view_the_new_release') }} {{ flow.update.release?.version }}
      </button>
    </div>

    <div v-if="flow.snapshot?.runtime === 'android'" class="android-edition-box">
      <div class="android-edition-row">
        <div>
          <span class="update-row-label">{{ $t('ui.android_edition') }}</span>
          <p class="update-version-text" style="margin: 2px 0 0">
            {{
              isCoreAndroid
                ? $t('ui.android_edition_core')
                : isStandardAndroid
                  ? $t('ui.android_edition_standard')
                  : $t('ui.android_edition_full')
            }}
          </p>
        </div>
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="flow.installing || switchingEdition"
          @click="switchEdition"
        >
          {{
            isCoreAndroid || isStandardAndroid
              ? $t('ui.switch_to_full_edition')
              : $t('ui.switch_to_standard_edition')
          }}
        </button>
      </div>
      <p class="edition-hint">{{ $t('ui.android_edition_switch_hint') }}</p>
    </div>

    <div v-if="flow.installStatus?.exportedPath" class="exported-apk-box" role="status">
      <p class="exported-apk-path">
        {{ $t('ui.downloaded_apk_saved_at', { p0: flow.installStatus.exportedPath }) }}
      </p>
      <div class="update-actions">
        <button
          v-if="flow.snapshot?.runtime === 'android'"
          type="button"
          class="btn btn-primary"
          @click="openDownloadsFolder"
        >
          {{ $t('ui.open_folder') }}
        </button>
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="flow.installing"
          @click="flow.cleanupUpdateArtifacts()"
        >
          {{ $t('ui.delete_downloaded_apk') }}
        </button>
      </div>
    </div>

    <details
      v-if="flow.snapshot?.runtime === 'android' && flow.update?.status === 'available'"
      class="play-protect-guide"
    >
      <summary>{{ $t('ui.play_protect_warning_title') }}</summary>
      <p>{{ $t('ui.play_protect_warning_body') }}</p>
      <p>{{ $t('ui.play_protect_verify_checksums') }}</p>
    </details>

    <p
      v-if="flow.installStatus && flow.installStatus.state !== 'idle'"
      role="status"
      style="margin-top: 8px"
    >
      {{ flow.installStatus.message ? tx(flow.installStatus.message) : $t('ui.installing') }}
      <span v-if="flow.installStatus.percent > 0">({{ flow.installStatus.percent }}%)</span>
    </p>
    <p v-if="flow.installStatus?.state === 'failed' && flow.installStatus.error" role="alert">
      {{ flow.installStatus.error }}
    </p>
    <p v-if="error || flow.error" role="alert">{{ tx(error || flow.error) }}</p>

    <MobileOptionSheet
      v-model:open="channelSheetOpen"
      :title="$t('ui.update_channel')"
      :model-value="flow.snapshot?.preferences.updateChannel || 'beta'"
      :options="channelOptions"
      @select="(val) => changeChannel(val)"
    />
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ChevronRight } from 'lucide-vue-next'
import { api } from '@/api/client'
import MobileOptionSheet from '@/components/MobileOptionSheet.vue'
import { getUpdateApplyActionLabel, useStartupStore } from '@/stores/startup'
import { tx } from '@/utils/locale'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const flow = useStartupStore()
const applyActionLabel = computed(() => getUpdateApplyActionLabel(flow.installStatus))
const status = ref('')
const error = ref('')
const channelSheetOpen = ref(false)
const switchingEdition = ref(false)

const isCoreAndroid = computed(
  () => flow.snapshot?.androidFlavor === 'core' || flow.snapshot?.coreEdition === true,
)

const isStandardAndroid = computed(
  () =>
    !isCoreAndroid.value &&
    (flow.snapshot?.androidFlavor === 'standard' ||
      flow.snapshot?.native?.apkInstallSupported === false),
)

const currentChannelLabel = computed(() =>
  (flow.snapshot?.preferences.updateChannel || 'beta') === 'stable' ? t('ui.stable') : t('ui.beta'),
)

const channelOptions = computed(() => [
  { value: 'stable', label: t('ui.stable') },
  { value: 'beta', label: t('ui.beta') },
])

onMounted(() => {
  void flow.refreshInstallStatus()
})

async function switchEdition() {
  if (switchingEdition.value || flow.installing) return
  switchingEdition.value = true
  error.value = ''
  try {
    const target: 'full' | 'standard' =
      isCoreAndroid.value || isStandardAndroid.value ? 'full' : 'standard'
    await flow.installUpdate(undefined, target)
  } finally {
    switchingEdition.value = false
  }
}

async function openDownloadsFolder() {
  error.value = ''
  try {
    await api.androidStorageAction('open_downloads')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  }
}

async function check() {
  await flow.checkUpdates(true)
  status.value =
    flow.update?.status === 'available'
      ? 'Une nouvelle version est disponible.'
      : flow.update?.status === 'current'
        ? 'Votre version est à jour.'
        : flow.update?.status === 'empty'
          ? 'Aucune version disponible sur ce canal.'
          : 'Vérification indisponible. Réessayez plus tard.'
}

async function changeAutomatic(event: Event) {
  error.value = ''
  try {
    await flow.save({ checkUpdates: (event.target as HTMLInputElement).checked })
  } catch {
    error.value = t('ui.could_not_save_preferences')
  }
}

async function changeChannel(nextChannel: string) {
  error.value = ''
  try {
    await flow.save({
      updateChannel: nextChannel as 'stable' | 'beta',
    })
    await check()
  } catch {
    error.value = t('ui.could_not_save_preferences')
  }
}
</script>
<style scoped>
.app-update-settings {
  padding: 22px 24px;
  border-bottom: 1px solid var(--line);
}
.app-update-settings h2 {
  font-size: 16px;
  margin: 0 0 6px;
  font-weight: 600;
}
.update-version-text {
  color: var(--muted);
  font-size: 13px;
  margin: 0 0 12px;
}
.update-switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 14px 0;
}
.update-row-label {
  font-size: 14px;
  font-weight: 500;
  color: var(--text);
}
.update-channel {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin: 14px 0 16px;
  font-size: 14px;
}
.update-channel select {
  color: var(--text);
  background: var(--panel);
  padding: 10px;
  border: 1px solid var(--line-strong);
  border-radius: 12px;
}
.update-channel-mobile {
  display: none;
}
.update-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.update-actions .btn {
  white-space: normal;
}
.android-edition-box {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.android-edition-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.edition-hint {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.45;
}
.exported-apk-box {
  margin-top: 12px;
  padding: 12px;
  border-radius: 12px;
  border: 1px solid var(--line-strong);
  background: var(--panel);
}
.exported-apk-path {
  margin: 0 0 8px;
  font-size: 13px;
  color: var(--text);
  overflow-wrap: anywhere;
}
.play-protect-guide {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.play-protect-guide summary {
  color: var(--accent);
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
}
.play-protect-guide p {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.55;
  color: var(--muted);
}

@media (max-width: 768px) {
  .app-update-settings {
    padding: 14px 4px;
  }
  .update-channel-desktop {
    display: none;
  }
  .update-channel-mobile {
    width: 100%;
    min-height: 52px;
    padding: 8px 0;
    margin: 4px 0 12px;
    border: 0;
    background: transparent;
    color: var(--text);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    text-align: left;
    cursor: pointer;
  }
  .update-channel-mobile-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .update-channel-mobile-val {
    font-size: 13px;
    color: var(--muted);
  }
  .update-chevron {
    color: var(--faint);
    flex-shrink: 0;
  }
}
</style>
