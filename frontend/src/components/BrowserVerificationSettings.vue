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

      <hr class="section-divider" />

      <label class="headless-option" data-testid="persist-sessions-toggle">
        <input
          v-model="values.persistSessions"
          type="checkbox"
          :disabled="values.managed || busy"
        />
        {{ $t('ui.persist_verification_sessions') }}
      </label>
      <p class="setting-desc-pro">
        {{ $t('ui.persist_verification_sessions_desc') }}
      </p>

      <div class="action-row">
        <button
          class="btn btn-secondary"
          type="button"
          :disabled="busy || values.managed"
          @click="save"
        >
          {{ $t('ui.save_browser') }}
        </button>
        <button
          class="btn btn-secondary"
          type="button"
          data-testid="clear-verification-sessions"
          :disabled="busy"
          @click="clearSessions"
        >
          {{ $t('ui.clear_verification_sessions') }}
        </button>
      </div>

      <hr class="section-divider" />

      <label class="headless-option" data-testid="import-browser-cookies-toggle">
        <input
          v-model="values.importBrowserCookies"
          type="checkbox"
          :disabled="values.managed || busy"
        />
        {{ $t('ui.import_browser_cookies') }}
      </label>
      <p class="setting-desc-pro">
        {{ $t('ui.import_browser_cookies_desc') }}
      </p>

      <div v-if="values.importBrowserCookies" class="import-panel">
        <label class="setting-label-pro" for="cookie-source-browser">{{
          $t('ui.cookie_source_browser')
        }}</label>
        <select
          id="cookie-source-browser"
          v-model="values.cookieSourceBrowser"
          class="input-premium"
          :disabled="busy"
        >
          <option value="">{{ $t('ui.select_browser') }}</option>
          <option
            v-for="opt in browserOptions"
            :key="opt.value"
            :value="opt.value"
            :disabled="!opt.available"
          >
            {{ opt.label }}
          </option>
        </select>
        <div class="action-row">
          <button
            class="btn btn-secondary"
            type="button"
            data-testid="import-cookies-browser-btn"
            :disabled="busy || !values.cookieSourceBrowser"
            @click="importFromBrowser"
          >
            {{ $t('ui.import_now') }}
          </button>
          <button
            class="btn btn-secondary"
            type="button"
            data-testid="import-cookies-file-btn"
            :disabled="busy"
            @click="openCookieFilePicker"
          >
            {{ $t('ui.import_cookies_file') }}
          </button>
          <input
            ref="cookieFileInput"
            type="file"
            accept=".txt,text/plain"
            class="visually-hidden"
            @change="onCookieFileSelected"
          />
        </div>
      </div>

      <p v-if="values.managed" role="status">
        {{ $t('ui.settings_are_controlled_at_startup_update_the_la') }}
      </p>
      <p v-if="message" role="status">{{ tx(message) }}</p>
    </div>
  </section>
</template>
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import { tx } from '@/utils/locale'

const props = defineProps<{ active: boolean }>()
const { t } = useI18n()

const values = ref({
  chromiumPath: '',
  headless: false,
  persistSessions: true,
  importBrowserCookies: true,
  cookieSourceBrowser: '',
  managed: false,
})
const browsers = ref<
  Array<{
    id: string
    name: string
    available: boolean
    profiles?: Array<{ id: string; name: string }>
  }>
>([])
const browserOptions = computed(() => {
  const out: Array<{ value: string; label: string; available: boolean }> = []
  for (const b of browsers.value) {
    if (!b.available) {
      out.push({ value: b.id, label: `${b.name} (—)`, available: false })
      continue
    }
    const profs = b.profiles && b.profiles.length ? b.profiles : [{ id: '', name: '' }]
    for (const p of profs) {
      const value = p.id ? `${b.id}:${p.id}` : b.id
      const label = p.name && profs.length > 1 ? `${b.name} — ${p.name}` : b.name
      out.push({ value, label, available: true })
    }
  }
  return out
})
const available = ref(false)
const busy = ref(false)
const message = ref('')
const cookieFileInput = ref<HTMLInputElement | null>(null)

async function loadBrowsers() {
  try {
    const res = await api.getCookieImportBrowsers()
    browsers.value = res.browsers || []
  } catch {
    browsers.value = []
  }
}

watch(
  () => props.active,
  async (active) => {
    if (!active) return
    try {
      const snap = await api.getVerificationBrowserSettings()
      values.value = {
        chromiumPath: snap.chromiumPath,
        headless: snap.headless,
        persistSessions: snap.persistSessions ?? true,
        importBrowserCookies: snap.importBrowserCookies ?? true,
        cookieSourceBrowser: snap.cookieSourceBrowser ?? '',
        managed: snap.managed,
      }
      available.value = true
      await loadBrowsers()
    } catch {
      available.value = false
    }
  },
  { immediate: true },
)

async function save(): Promise<boolean> {
  busy.value = true
  message.value = ''
  try {
    const snap = await api.saveVerificationBrowserSettings({
      chromiumPath: values.value.chromiumPath,
      headless: values.value.headless,
      persistSessions: values.value.persistSessions,
      importBrowserCookies: values.value.importBrowserCookies,
      cookieSourceBrowser: values.value.cookieSourceBrowser,
    })
    values.value = { ...values.value, ...snap }
    message.value = 'Navigateur enregistré.'
    return true
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Enregistrement impossible.'
    return false
  } finally {
    busy.value = false
  }
}

async function clearSessions() {
  busy.value = true
  message.value = ''
  try {
    await api.clearVerificationSessions()
    message.value = t('ui.verification_sessions_cleared')
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Enregistrement impossible.'
  } finally {
    busy.value = false
  }
}

async function importFromBrowser() {
  const saved = await save()
  if (!saved) return
  busy.value = true
  message.value = ''
  try {
    const res = await api.importCookiesFromBrowser({
      browser: values.value.cookieSourceBrowser,
    })
    message.value =
      res.imported > 0
        ? t('ui.cookies_imported_summary', {
            count: res.imported,
            domains: res.domains.join(', '),
          })
        : t('ui.no_matching_cookies')
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Enregistrement impossible.'
  } finally {
    busy.value = false
  }
}

function openCookieFilePicker() {
  cookieFileInput.value?.click()
}

async function onCookieFileSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    const saved = await save()
    if (!saved) return
    busy.value = true
    message.value = ''
    const content = await file.text()
    const res = await api.importCookiesFromFile({ content })
    message.value =
      res.imported > 0
        ? t('ui.cookies_imported_summary', {
            count: res.imported,
            domains: res.domains.join(', '),
          })
        : t('ui.no_matching_cookies')
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Enregistrement impossible.'
  } finally {
    busy.value = false
    input.value = ''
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
.section-divider {
  border: 0;
  border-top: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.08));
  margin: 4px 0;
}
.action-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.import-panel {
  display: grid;
  gap: 10px;
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
