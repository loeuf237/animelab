<template>
  <section class="app-update-settings">
    <h2>{{ $t('ui.application_and_updates') }}</h2>
    <p>{{ $t('ui.installed_version', { p0: flow.snapshot?.currentVersion || '—' }) }}</p>
    <label class="update-switch"
      ><input
        type="checkbox"
        :checked="flow.snapshot?.preferences.checkUpdates ?? true"
        @change="changeAutomatic"
      />{{ $t('ui.check_for_updates_on_startup') }}</label
    >
    <label class="update-channel"
      >{{ $t('ui.update_channel')
      }}<select
        class="input-premium"
        :value="flow.snapshot?.preferences.updateChannel || 'beta'"
        @change="changeChannel"
      >
        <option value="stable">{{ $t('ui.stable') }}</option>
        <option value="beta">{{ $t('ui.beta') }}</option>
      </select></label
    >
    <div class="update-actions">
      <button class="btn btn-primary" :disabled="flow.checking" @click="check">
        {{ flow.checking ? $t('ui.checking') : $t('ui.check_now') }}
      </button>
      <button class="btn btn-secondary" @click="flow.screen = 'theme'">
        {{ $t('ui.run_setup_again') }}
      </button>
    </div>
    <p v-if="status" role="status">{{ tx(status) }}</p>
    <div v-if="flow.update?.status === 'available'" class="update-actions" style="margin-top: 10px">
      <button
        v-if="applyActionLabel"
        class="btn btn-primary"
        :disabled="flow.installing"
        @click="flow.applyInstalledUpdate()"
      >
        {{ tx(applyActionLabel) }}
      </button>
      <button
        v-else
        class="btn btn-primary"
        :disabled="flow.installing"
        @click="flow.installUpdate()"
      >
        {{ flow.installing ? $t('ui.installing') : $t('ui.download_and_install') }}
        {{ flow.update.release?.version }}
      </button>
      <button class="btn btn-secondary" @click="flow.screen = 'update'">
        {{ $t('ui.view_the_new_release') }} {{ flow.update.release?.version }}
      </button>
    </div>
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
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getUpdateApplyActionLabel, useStartupStore } from '@/stores/startup'
import { tx } from '@/utils/locale'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const flow = useStartupStore()
const applyActionLabel = computed(() => getUpdateApplyActionLabel(flow.installStatus))
const status = ref('')
const error = ref('')
onMounted(() => {
  if (
    ['downloading', 'verifying', 'installing', 'waiting_user', 'permission_required'].includes(
      flow.installStatus?.state || '',
    )
  ) {
    void flow.refreshInstallStatus()
  }
})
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
async function changeChannel(event: Event) {
  error.value = ''
  try {
    await flow.save({
      updateChannel: (event.target as HTMLSelectElement).value as 'stable' | 'beta',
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
@media (max-width: 768px) {
  .app-update-settings {
    padding: 14px;
  }
}
.app-update-settings h2 {
  font-size: 18px;
  margin: 0 0 12px;
  font-weight: 600;
}
.app-update-settings p {
  color: var(--muted);
  font-size: 13px;
}
.update-switch,
.update-channel {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin: 18px 0;
  font-size: 14px;
}
.update-switch input {
  accent-color: var(--accent);
}
.update-channel select {
  color: var(--text);
  background: var(--panel);
  padding: 10px;
  border: 1px solid var(--line-strong);
  border-radius: 12px;
}
.update-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.update-actions .btn {
  white-space: normal;
}
</style>
