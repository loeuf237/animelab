<template>
  <Teleport to="body">
    <div
      v-if="open && extension"
      class="dialog-overlay ext-settings-overlay"
      role="dialog"
      aria-modal="true"
      :aria-label="$t('ui.extension_settings')"
      @click.self="$emit('close')"
    >
      <div
        class="ext-settings-sheet"
        data-testid="extension-settings-dialog"
        :style="mainSwipe.swipeStyle.value"
        @touchstart.passive="mainSwipe.onTouchStart"
        @touchmove.passive="mainSwipe.onTouchMove"
        @touchend="mainSwipe.onTouchEnd"
        @touchcancel="mainSwipe.onTouchCancel"
      >
        <header class="ext-settings-header">
          <button
            type="button"
            class="ext-icon-btn"
            :aria-label="$t('ui.close')"
            @click="$emit('close')"
          >
            <ArrowLeft :size="20" aria-hidden="true" />
          </button>
          <h2>{{ extension.name }}</h2>
          <button
            v-if="extension.baseUrl && verification.canOpenWebView"
            type="button"
            class="ext-icon-btn"
            :title="$t('ui.open_extension_webview')"
            :aria-label="$t('ui.open_extension_webview')"
            @click="openInWebView"
          >
            <Globe :size="19" aria-hidden="true" />
          </button>
        </header>

        <div class="ext-settings-body">
          <!-- Anikku-style centered extension header -->
          <section class="ext-settings-hero">
            <ExtensionAvatar :name="extension.name" :src="extension.iconUrl" size="lg" />
            <h3>{{ extension.name }}</h3>
            <p class="ext-settings-pkg">{{ extension.pkg || extension.sourceId }}</p>

            <div class="ext-settings-metrics">
              <div>
                <strong>{{ extension.version || '—' }}</strong>
                <span>{{ $t('ui.version') }}</span>
              </div>
              <div class="ext-metric-divider" aria-hidden="true"></div>
              <div>
                <strong>{{ langInfo.flag }} {{ langInfo.label }}</strong>
                <span>{{ $t('ui.language') }}</span>
              </div>
            </div>

            <div class="ext-settings-hero-actions">
              <button
                v-if="extension.canUninstall"
                type="button"
                class="btn btn-secondary"
                :disabled="saving"
                @click="$emit('uninstall')"
              >
                {{ $t('ui.uninstall') }}
              </button>
              <button
                v-if="extension.canTest"
                type="button"
                class="btn btn-primary"
                :disabled="saving"
                @click="$emit('test')"
              >
                {{ $t('ui.native_test_button') }}
              </button>
            </div>
          </section>

          <!-- Incognito switch (always available) -->
          <section class="ext-settings-section">
            <div class="ext-settings-card">
              <div class="ext-setting-row">
                <div class="ext-setting-copy">
                  <strong>{{ $t('ui.incognito_mode') }}</strong>
                  <span>{{ $t('ui.incognito_mode_hint') }}</span>
                </div>
                <label class="m3-switch-wrap">
                  <input
                    v-model="behavior.incognito_mode"
                    type="checkbox"
                    role="switch"
                    data-testid="ext-setting-incognito"
                  />
                  <span class="m3-switch-track"></span>
                </label>
              </div>
            </div>
          </section>

          <!-- Native Android APK Extension Preferences (provided directly by the source) -->
          <section v-if="nativePrefs.length > 0 || loadingNative" class="ext-settings-section">
            <p v-if="loadingNative" class="ext-settings-muted">{{ $t('ui.loading') }}</p>
            <div v-else class="ext-settings-card">
              <div
                v-for="pref in nativePrefs"
                :key="pref.key || pref.title"
                class="ext-native-pref-row"
              >
                <strong v-if="pref.type === 'group'" class="ext-native-group">
                  {{ pref.title }}
                </strong>

                <div v-else-if="pref.type === 'boolean' && pref.key" class="ext-setting-row">
                  <div class="ext-setting-copy">
                    <strong>{{ pref.title }}</strong>
                    <span v-if="pref.summary">{{ pref.summary }}</span>
                  </div>
                  <label class="m3-switch-wrap">
                    <input
                      type="checkbox"
                      role="switch"
                      :checked="Boolean(nativeValues[pref.key])"
                      :disabled="!pref.enabled"
                      @change="setNativePref(pref.key, ($event.target as HTMLInputElement).checked)"
                    />
                    <span class="m3-switch-track"></span>
                  </label>
                </div>

                <!-- Anikku-style clickable row opening Material 3 radio picker -->
                <button
                  v-else-if="pref.type === 'select' && pref.key"
                  type="button"
                  class="ext-pref-tap-row"
                  :disabled="!pref.enabled"
                  @click="openNativeSelectPicker(pref)"
                >
                  <strong>{{ pref.title }}</strong>
                  <span>{{ nativeSelectSummary(pref) }}</span>
                </button>

                <button
                  v-else-if="pref.type === 'multiSelect' && pref.key"
                  type="button"
                  class="ext-pref-tap-row"
                  :disabled="!pref.enabled"
                  @click="openNativeMultiPicker(pref)"
                >
                  <strong>{{ pref.title }}</strong>
                  <span>{{ nativeMultiSummary(pref) }}</span>
                </button>

                <label v-else-if="pref.type === 'text' && pref.key" class="ext-setting-field">
                  <span>{{ pref.title }}</span>
                  <small v-if="pref.summary" class="ext-field-hint">{{ pref.summary }}</small>
                  <input
                    :type="pref.secret ? 'password' : 'text'"
                    :value="String(nativeValues[pref.key] ?? '')"
                    class="input-premium"
                    :disabled="!pref.enabled"
                    @input="setNativePref(pref.key, ($event.target as HTMLInputElement).value)"
                  />
                </label>
              </div>
            </div>
          </section>

          <!-- Source-declared AnimeLab settings (only options actually provided by this source) -->
          <section v-if="hasSourceProvidedOptions" class="ext-settings-section">
            <h4>{{ $t('ui.source_behavior_settings') }}</h4>
            <div class="ext-settings-card">
              <label v-if="capabilities.supportsCustomBaseUrl" class="ext-setting-field">
                <span>{{ $t('ui.custom_base_url_label') }}</span>
                <input
                  v-model="behavior.custom_base_url"
                  type="url"
                  class="input-premium"
                  :placeholder="extension.baseUrl || 'https://...'"
                />
              </label>

              <button
                v-if="capabilities.supportedQualities.length > 0"
                type="button"
                class="ext-pref-tap-row"
                @click="
                  openRadioPicker(
                    $t('ui.preferred_quality_label'),
                    [
                      { label: $t('ui.best_available'), value: 'auto' },
                      ...capabilities.supportedQualities.map((q) => ({ label: q, value: q })),
                    ],
                    behavior.preferred_quality,
                    (val) => {
                      behavior.preferred_quality = val
                    },
                  )
                "
              >
                <strong>{{ $t('ui.preferred_quality_label') }}</strong>
                <span>{{
                  behavior.preferred_quality === 'auto'
                    ? $t('ui.best_available')
                    : behavior.preferred_quality
                }}</span>
              </button>

              <button
                v-if="capabilities.supportedVoices.length > 0"
                type="button"
                class="ext-pref-tap-row"
                @click="
                  openRadioPicker(
                    $t('ui.preferred_voice_label'),
                    [
                      { label: $t('ui.auto_default'), value: 'auto' },
                      ...capabilities.supportedVoices.map((v) => ({
                        label: v,
                        value: v.toLowerCase(),
                      })),
                    ],
                    behavior.preferred_voice,
                    (val) => {
                      behavior.preferred_voice = val
                    },
                  )
                "
              >
                <strong>{{ $t('ui.preferred_voice_label') }}</strong>
                <span>{{ currentVoiceLabel }}</span>
              </button>

              <button
                v-if="capabilities.supportedServers.length > 0"
                type="button"
                class="ext-pref-tap-row"
                @click="
                  openRadioPicker(
                    $t('ui.default_player_label'),
                    [
                      { label: $t('ui.auto_default'), value: 'auto' },
                      ...capabilities.supportedServers.map((s) => ({
                        label: s,
                        value: s.toLowerCase(),
                      })),
                    ],
                    behavior.default_server,
                    (val) => {
                      behavior.default_server = val
                    },
                  )
                "
              >
                <strong>{{ $t('ui.default_player_label') }}</strong>
                <span>{{ currentServerLabel }}</span>
              </button>
            </div>
          </section>

          <p v-if="error" class="ext-settings-error" role="alert">{{ error }}</p>
        </div>

        <footer class="ext-settings-footer">
          <button type="button" class="btn btn-secondary" @click="$emit('close')">
            {{ $t('ui.cancel') }}
          </button>
          <button type="button" class="btn btn-primary" :disabled="saving" @click="saveAll">
            {{ saving ? $t('ui.saving') : $t('ui.save') }}
          </button>
        </footer>
      </div>
    </div>

    <!-- Anikku-style Radio Picker Dialog -->
    <div
      v-if="radioPicker"
      class="dialog-overlay ext-radio-overlay"
      role="dialog"
      aria-modal="true"
      :aria-label="radioPicker.title"
      @click.self="radioPicker = null"
    >
      <div
        class="ext-radio-dialog"
        :style="radioSwipe.swipeStyle.value"
        @touchstart.passive="radioSwipe.onTouchStart"
        @touchmove.passive="radioSwipe.onTouchMove"
        @touchend="radioSwipe.onTouchEnd"
        @touchcancel="radioSwipe.onTouchCancel"
      >
        <h3>{{ radioPicker.title }}</h3>
        <div class="ext-radio-list" role="radiogroup">
          <button
            v-for="opt in radioPicker.options"
            :key="opt.value"
            type="button"
            role="radio"
            class="ext-radio-option"
            :aria-checked="radioPicker.selected === opt.value"
            @click="selectRadioOption(opt.value)"
          >
            <span class="ext-radio-dot" :class="{ active: radioPicker.selected === opt.value }">
              <i></i>
            </span>
            <span class="ext-radio-label">{{ opt.label }}</span>
          </button>
        </div>
        <div class="ext-radio-footer">
          <button type="button" class="ext-radio-cancel" @click="radioPicker = null">
            {{ $t('ui.cancel') }}
          </button>
        </div>
      </div>
    </div>

    <!-- Anikku-style Multi-select Picker Dialog -->
    <div
      v-if="multiPicker"
      class="dialog-overlay ext-radio-overlay"
      role="dialog"
      aria-modal="true"
      :aria-label="multiPicker.title"
      @click.self="multiPicker = null"
    >
      <div
        class="ext-radio-dialog"
        :style="multiSwipe.swipeStyle.value"
        @touchstart.passive="multiSwipe.onTouchStart"
        @touchmove.passive="multiSwipe.onTouchMove"
        @touchend="multiSwipe.onTouchEnd"
        @touchcancel="multiSwipe.onTouchCancel"
      >
        <h3>{{ multiPicker.title }}</h3>
        <div class="ext-radio-list">
          <label v-for="opt in multiPicker.options" :key="opt.value" class="ext-radio-option">
            <input
              type="checkbox"
              :checked="multiPicker.selected.includes(opt.value)"
              @change="toggleMultiOption(opt.value)"
            />
            <span class="ext-radio-label">{{ opt.label }}</span>
          </label>
        </div>
        <div class="ext-radio-footer">
          <button type="button" class="ext-radio-cancel" @click="multiPicker = null">
            {{ $t('ui.cancel') }}
          </button>
          <button type="button" class="ext-radio-cancel" @click="confirmMultiPicker">
            {{ $t('ui.save') }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ArrowLeft, Globe } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { api } from '@/api/client'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import { useVerificationStore } from '@/stores/verification'
import { useNotifications } from '@/stores/notifications'
import { getLanguageInfo } from '@/utils/languages'
import { useSwipeDismiss } from '@/utils/swipeDismiss'
import type { NativePreference } from '@/types/extensions'

export interface ExtensionSettingsTarget {
  sourceId: string
  name: string
  pkg?: string
  lang?: string
  version?: string
  baseUrl?: string
  iconUrl?: string
  androidSourceId?: string | null
  configurable?: boolean
  canUninstall?: boolean
  canTest?: boolean
}

interface PickerOption {
  label: string
  value: string
}

const props = defineProps<{
  open: boolean
  extension: ExtensionSettingsTarget | null
}>()

const emit = defineEmits<{
  close: []
  saved: []
  uninstall: []
  test: []
}>()

const { t } = useI18n()
const verification = useVerificationStore()
const notifications = useNotifications()

const mainSwipe = useSwipeDismiss(() => emit('close'))
const radioSwipe = useSwipeDismiss(() => {
  radioPicker.value = null
})
const multiSwipe = useSwipeDismiss(() => {
  multiPicker.value = null
})

const saving = ref(false)
const loadingNative = ref(false)
const error = ref('')
const nativePrefs = ref<NativePreference[]>([])
const nativeValues = reactive<Record<string, unknown>>({})
const nativeChanged = new Set<string>()

const capabilities = reactive({
  supportedVoices: [] as string[],
  supportedServers: [] as string[],
  supportedQualities: [] as string[],
  supportsCustomBaseUrl: false,
})

const behavior = reactive({
  incognito_mode: false,
  custom_base_url: '',
  preferred_quality: 'auto',
  preferred_voice: 'auto',
  default_server: 'auto',
})

const radioPicker = ref<{
  title: string
  options: PickerOption[]
  selected: string
  onSelect: (value: string) => void
} | null>(null)

const multiPicker = ref<{
  title: string
  options: PickerOption[]
  selected: string[]
  onConfirm: (values: string[]) => void
} | null>(null)

const langInfo = computed(() => getLanguageInfo(props.extension?.lang))

const hasSourceProvidedOptions = computed(() => {
  if (nativePrefs.value.length > 0 || props.extension?.androidSourceId) return false
  return (
    capabilities.supportsCustomBaseUrl ||
    capabilities.supportedQualities.length > 0 ||
    capabilities.supportedVoices.length > 0 ||
    capabilities.supportedServers.length > 0
  )
})

const currentVoiceLabel = computed(() => {
  if (!behavior.preferred_voice || behavior.preferred_voice === 'auto') {
    return t('ui.auto_default')
  }
  const match = capabilities.supportedVoices.find(
    (v) => v.toLowerCase() === behavior.preferred_voice.toLowerCase(),
  )
  return match || behavior.preferred_voice
})

const currentServerLabel = computed(() => {
  if (!behavior.default_server || behavior.default_server === 'auto') {
    return t('ui.auto_default')
  }
  const match = capabilities.supportedServers.find(
    (s) => s.toLowerCase() === behavior.default_server.toLowerCase(),
  )
  return match || behavior.default_server
})

function setNativePref(key: string, value: unknown) {
  nativeValues[key] = value
  nativeChanged.add(key)
}

function nativeSelectSummary(pref: NativePreference): string {
  if (!pref.key) return pref.summary || ''
  const raw = String(nativeValues[pref.key] ?? '')
  const idx = (pref.entryValues || []).findIndex((v) => v === raw)
  if (idx >= 0 && pref.entries?.[idx]) return pref.entries[idx]!
  return raw || pref.summary || ''
}

function nativeMultiSummary(pref: NativePreference): string {
  if (!pref.key) return pref.summary || ''
  const current = Array.isArray(nativeValues[pref.key]) ? (nativeValues[pref.key] as string[]) : []
  if (!current.length) return pref.summary || t('ui.auto_default')
  const labels = current.map((val) => {
    const idx = (pref.entryValues || []).findIndex((v) => v === val)
    return idx >= 0 && pref.entries?.[idx] ? pref.entries[idx]! : val
  })
  return labels.join(', ')
}

function openRadioPicker(
  title: string,
  options: PickerOption[],
  selected: string,
  onSelect: (value: string) => void,
) {
  radioPicker.value = { title, options, selected, onSelect }
}

function selectRadioOption(value: string) {
  const picker = radioPicker.value
  if (!picker) return
  picker.onSelect(value)
  radioPicker.value = null
}

function openNativeSelectPicker(pref: NativePreference) {
  if (!pref.key) return
  const key = pref.key
  const entries = pref.entries || []
  const values = pref.entryValues || []
  const options: PickerOption[] = entries.map((entry, idx) => ({
    label: entry,
    value: values[idx] ?? entry,
  }))
  openRadioPicker(pref.title, options, String(nativeValues[key] ?? ''), (val) => {
    setNativePref(key, val)
  })
}

function openNativeMultiPicker(pref: NativePreference) {
  if (!pref.key) return
  const key = pref.key
  const entries = pref.entries || []
  const values = pref.entryValues || []
  const options: PickerOption[] = entries.map((entry, idx) => ({
    label: entry,
    value: values[idx] ?? entry,
  }))
  const current = Array.isArray(nativeValues[key]) ? [...(nativeValues[key] as string[])] : []
  multiPicker.value = {
    title: pref.title,
    options,
    selected: current,
    onConfirm: (next) => setNativePref(key, next),
  }
}

function toggleMultiOption(value: string) {
  if (!multiPicker.value) return
  const list = multiPicker.value.selected
  const idx = list.indexOf(value)
  if (idx >= 0) list.splice(idx, 1)
  else list.push(value)
}

function confirmMultiPicker() {
  if (!multiPicker.value) return
  multiPicker.value.onConfirm([...multiPicker.value.selected])
  multiPicker.value = null
}

async function loadSettings() {
  if (!props.extension) return
  error.value = ''
  nativePrefs.value = []
  nativeChanged.clear()
  for (const k of Object.keys(nativeValues)) delete nativeValues[k]

  capabilities.supportedVoices = []
  capabilities.supportedServers = []
  capabilities.supportedQualities = []
  capabilities.supportsCustomBaseUrl = false

  behavior.incognito_mode = false
  behavior.custom_base_url = ''
  behavior.preferred_quality = 'auto'
  behavior.preferred_voice = 'auto'
  behavior.default_server = 'auto'

  try {
    const res = await api.getSourceSettings(props.extension.sourceId)
    const s = (res?.settings || {}) as Record<string, unknown>
    behavior.incognito_mode = Boolean(s.incognito_mode)
    behavior.custom_base_url = typeof s.custom_base_url === 'string' ? s.custom_base_url : ''
    behavior.preferred_quality =
      typeof s.preferred_quality === 'string' && s.preferred_quality ? s.preferred_quality : 'auto'
    behavior.preferred_voice =
      typeof s.preferred_voice === 'string' && s.preferred_voice ? s.preferred_voice : 'auto'
    behavior.default_server =
      typeof s.default_server === 'string' && s.default_server ? s.default_server : 'auto'

    const caps = res?.capabilities
    if (caps) {
      capabilities.supportedVoices = Array.isArray(caps.supportedVoices) ? caps.supportedVoices : []
      capabilities.supportedServers = Array.isArray(caps.supportedServers)
        ? caps.supportedServers
        : []
      capabilities.supportedQualities = Array.isArray(caps.supportedQualities)
        ? caps.supportedQualities
        : []
      capabilities.supportsCustomBaseUrl = Boolean(caps.supportsCustomBaseUrl)
    }
  } catch {
    /* keep defaults */
  }

  if (props.extension.androidSourceId) {
    loadingNative.value = true
    try {
      const res = await api.androidSource<NativePreference[]>(
        props.extension.androidSourceId,
        'preferences',
      )
      nativePrefs.value = res.result || []
      for (const pref of nativePrefs.value) {
        if (pref.key) nativeValues[pref.key] = pref.value ?? (pref.type === 'multiSelect' ? [] : '')
      }
    } catch {
      nativePrefs.value = []
    } finally {
      loadingNative.value = false
    }
  }
}

async function saveAll() {
  if (!props.extension) return
  saving.value = true
  error.value = ''
  try {
    const payload: Record<string, unknown> = {
      incognito_mode: behavior.incognito_mode,
    }
    if (hasSourceProvidedOptions.value) {
      if (capabilities.supportsCustomBaseUrl) {
        payload.custom_base_url = behavior.custom_base_url.trim()
      }
      if (capabilities.supportedQualities.length > 0) {
        payload.preferred_quality = behavior.preferred_quality
      }
      if (capabilities.supportedVoices.length > 0) {
        payload.preferred_voice = behavior.preferred_voice
      }
      if (capabilities.supportedServers.length > 0) {
        payload.default_server = behavior.default_server
      }
    }
    await api.saveSourcesSettings(props.extension.sourceId, payload)
    if (props.extension.androidSourceId && nativeChanged.size > 0) {
      const patch = Object.fromEntries([...nativeChanged].map((k) => [k, nativeValues[k]]))
      await api.androidSource(props.extension.androidSourceId, 'set_preferences', patch)
    }
    notifications.notify(t('ui.saved'), 'success')
    emit('saved')
    emit('close')
  } catch (err: unknown) {
    error.value = err instanceof Error ? err.message : t('ui.operation_failed')
  } finally {
    saving.value = false
  }
}

function openInWebView() {
  if (!props.extension?.baseUrl) return
  void verification.openWebView(props.extension.baseUrl)
}

watch(
  () => [props.open, props.extension?.sourceId],
  ([isOpen]) => {
    if (isOpen) void loadSettings()
  },
  { immediate: true },
)
</script>

<style scoped>
.ext-settings-overlay {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: rgba(0, 0, 0, 0.68);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.ext-settings-sheet {
  width: 100%;
  max-width: 500px;
  max-height: min(88vh, 760px);
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 22px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: var(--shadow);
}
.ext-settings-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
}
.ext-settings-header h2 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 600;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ext-icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.ext-icon-btn:hover {
  background: var(--panel-subtle);
}
.ext-settings-body {
  padding: 16px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.ext-settings-hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 6px;
}
.ext-settings-hero h3 {
  margin: 6px 0 0;
  font-size: 1.25rem;
  font-weight: 700;
}
.ext-settings-pkg {
  margin: 0;
  font-size: 0.82rem;
  color: var(--muted);
  word-break: break-all;
}
.ext-settings-metrics {
  display: flex;
  align-items: center;
  gap: 24px;
  margin: 10px 0 6px;
}
.ext-settings-metrics > div {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}
.ext-settings-metrics strong {
  font-size: 0.98rem;
  color: var(--text);
}
.ext-settings-metrics span {
  font-size: 0.78rem;
  color: var(--muted);
}
.ext-metric-divider {
  width: 1px;
  height: 28px;
  background: var(--line);
}
.ext-settings-hero-actions {
  display: flex;
  gap: 10px;
  width: 100%;
  justify-content: center;
  margin-top: 8px;
}
.ext-settings-hero-actions .btn {
  flex: 1;
  max-width: 180px;
  border-radius: 999px;
}
.ext-settings-section h4 {
  margin: 0 0 8px 4px;
  font-size: 0.82rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
}
.ext-settings-card {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ext-setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 0;
}
.ext-setting-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.ext-setting-copy strong {
  font-size: 0.94rem;
  font-weight: 500;
  color: var(--text);
}
.ext-setting-copy span {
  font-size: 0.78rem;
  color: var(--muted);
}
.ext-pref-tap-row {
  width: 100%;
  text-align: left;
  border: none;
  background: transparent;
  padding: 8px 4px;
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  cursor: pointer;
}
.ext-pref-tap-row:hover:not(:disabled) {
  background: var(--panel-strong);
}
.ext-pref-tap-row strong {
  font-size: 0.98rem;
  font-weight: 500;
  color: var(--text);
}
.ext-pref-tap-row span {
  font-size: 0.84rem;
  color: var(--muted);
}
.ext-setting-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 0.88rem;
  color: var(--text);
  padding: 4px 0;
}
.ext-field-hint {
  font-size: 0.78rem;
  color: var(--muted);
}
.ext-native-group {
  display: block;
  font-size: 0.8rem;
  text-transform: uppercase;
  color: var(--accent);
  margin-top: 6px;
}
.ext-settings-muted {
  color: var(--muted);
  font-size: 0.88rem;
  margin: 0;
}
.ext-settings-error {
  color: var(--red);
  font-size: 0.86rem;
  margin: 0;
}
.ext-settings-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid var(--line);
}
.m3-switch-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
  flex-shrink: 0;
}
.m3-switch-wrap input {
  position: absolute;
  opacity: 0;
  width: 0;
  height: 0;
}
.m3-switch-track {
  width: 46px;
  height: 26px;
  border-radius: 999px;
  background: var(--surface);
  border: 2px solid var(--line-strong);
  position: relative;
  transition:
    background 0.2s,
    border-color 0.2s;
}
.m3-switch-track::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--muted);
  transition:
    transform 0.2s,
    background 0.2s;
}
.m3-switch-wrap input:checked + .m3-switch-track {
  background: var(--accent);
  border-color: var(--accent);
}
.m3-switch-wrap input:checked + .m3-switch-track::after {
  transform: translateX(20px);
  background: var(--on-accent);
}

/* Anikku Material 3 Radio Picker Dialog */
.ext-radio-overlay {
  position: fixed;
  inset: 0;
  z-index: 1300;
  background: rgba(0, 0, 0, 0.64);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}
.ext-radio-dialog {
  width: 100%;
  max-width: 360px;
  max-height: min(82vh, 620px);
  background: var(--panel-strong);
  border-radius: 28px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: var(--shadow);
}
.ext-radio-dialog h3 {
  margin: 0;
  padding: 22px 24px 14px;
  font-size: 1.35rem;
  font-weight: 500;
  color: var(--text);
  border-bottom: 1px solid var(--line);
}
.ext-radio-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px 12px;
  display: flex;
  flex-direction: column;
}
.ext-radio-option {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 13px 14px;
  border: none;
  border-radius: 12px;
  background: transparent;
  color: var(--text);
  font-size: 0.98rem;
  text-align: left;
  cursor: pointer;
}
.ext-radio-option:hover {
  background: var(--panel-subtle);
}
.ext-radio-dot {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: border-color 0.15s;
}
.ext-radio-dot.active {
  border-color: var(--accent);
}
.ext-radio-dot i {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: transparent;
  transition: background 0.15s;
}
.ext-radio-dot.active i {
  background: var(--accent);
}
.ext-radio-label {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.ext-radio-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 10px 18px 16px;
  border-top: 1px solid var(--line);
}
.ext-radio-cancel {
  border: none;
  background: transparent;
  color: var(--accent);
  font-size: 0.92rem;
  font-weight: 600;
  padding: 10px 16px;
  border-radius: 999px;
  cursor: pointer;
}
.ext-radio-cancel:hover {
  background: var(--panel-subtle);
}
</style>
