<template>
  <section v-if="available" class="settings-card-pro">
    <div class="settings-card-header-pro">
      <div>
        <h2 class="settings-card-title-pro">{{ $t('ui.verification_browser') }}</h2>
        <p class="settings-card-subtitle-pro">
          {{ $t('ui.use_an_installed_chromium_browser_when_the_syste') }}
        </p>
      </div>
    </div>
    <div class="settings-card-body-pro browser-settings">
      <label class="setting-label-pro" for="verification-chromium-path">{{
        $t('ui.chromium_executable')
      }}</label>
      <input
        id="verification-chromium-path"
        v-model="values.chromiumPath"
        class="input-premium"
        :disabled="values.managed || busy"
        :placeholder="$t('ui.empty_automatic_detection')"
        autocomplete="off"
      />
      <p class="setting-desc-pro">
        {{ $t('ui.enter_the_path_on_the_machine_running_the_animel') }}
      </p>
      <label class="headless-option">
        <input v-model="values.headless" type="checkbox" :disabled="values.managed || busy" />
        {{ $t('ui.headless_verification') }}
      </label>
      <p class="setting-desc-pro">
        {{ $t('ui.headless_mode_runs_javascript_but_cannot_display') }}
      </p>
      <p v-if="values.managed" role="status">
        {{ $t('ui.settings_are_controlled_at_startup_update_the_la') }}
      </p>
      <button class="btn btn-secondary" :disabled="busy || values.managed" @click="save">
        {{ $t('ui.save_browser') }}
      </button>
      <p v-if="message" role="status">{{ tx(message) }}</p>
    </div>
  </section>
</template>
<script setup lang="ts">
import { ref, watch } from 'vue'
import { api } from '@/api/client'
import { tx } from '@/utils/locale'
const props = defineProps<{ active: boolean }>()
const values = ref({ chromiumPath: '', headless: false, managed: false })
const available = ref(false)
const busy = ref(false)
const message = ref('')
watch(
  () => props.active,
  async (active) => {
    if (!active) return
    try {
      values.value = await api.getVerificationBrowserSettings()
      available.value = true
    } catch {
      available.value = false
    }
  },
  { immediate: true },
)
async function save() {
  busy.value = true
  message.value = ''
  try {
    values.value = await api.saveVerificationBrowserSettings({
      chromiumPath: values.value.chromiumPath,
      headless: values.value.headless,
    })
    message.value = 'Navigateur enregistré.'
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Enregistrement impossible.'
  } finally {
    busy.value = false
  }
}
</script>
<style scoped>
.browser-settings {
  display: grid;
  gap: 12px;
  padding: 20px;
  min-width: 0;
}
.browser-settings input[type='text'],
.browser-settings .input-premium {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
}
.headless-option {
  display: flex;
  align-items: center;
  gap: 10px;
}
</style>
