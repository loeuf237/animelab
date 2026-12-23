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
      <div class="ext-settings-sheet" data-testid="extension-settings-dialog">
        <header class="ext-settings-header">
          <button
            type="button"
            class="ext-icon-btn"
            :aria-label="$t('ui.close')"
            @click="$emit('close')"
          >
            <ArrowLeft :size="20" aria-hidden="true" />
          </button>
          <h2>{{ $t('ui.extension_settings') }}</h2>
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

          <!-- AnimeLab Behavior Settings -->
          <section class="ext-settings-section">
            <h4>{{ $t('ui.source_behavior_settings') }}</h4>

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

              <label class="ext-setting-field">
                <span>{{ $t('ui.custom_base_url_label') }}</span>
                <input
                  v-model="behavior.custom_base_url"
                  type="url"
                  class="input-premium"
                  :placeholder="extension.baseUrl || 'https://...'"
                />
              </label>

              <label class="ext-setting-field">
                <span>{{ $t('ui.preferred_quality_label') }}</span>
                <select v-model="behavior.preferred_quality" class="input-premium">
                  <option value="auto">{{ $t('ui.best_available') }}</option>
                  <option value="1080p">1080p</option>
                  <option value="720p">720p</option>
                  <option value="480p">480p</option>
                  <option value="360p">360p</option>
                </select>
              </label>

              <label class="ext-setting-field">
                <span>{{ $t('ui.preferred_voice_label') }}</span>
                <select v-model="behavior.preferred_voice" class="input-premium">
                  <option value="auto">{{ $t('ui.auto_default') }}</option>
                  <option value="vf">{{ $t('ui.prefer_vf') }}</option>
                  <option value="vostfr">{{ $t('ui.prefer_vostfr') }}</option>
                </select>
              </label>

              <label class="ext-setting-field">
                <span>{{ $t('ui.default_player_label') }}</span>
                <select v-model="behavior.default_server" class="input-premium">
                  <option value="auto">{{ $t('ui.auto_default') }}</option>
                  <option value="vidmoly">VidMoly</option>
                  <option value="voe">VOE</option>
                  <option value="lulustream">Lulustream</option>
                  <option value="kwik">Kwik</option>
                  <option value="sibnet">Sibnet</option>
                  <option value="mytv">myTV</option>
                  <option value="streamtape">Streamtape</option>
                  <option value="direct">Direct</option>
                </select>
              </label>
            </div>
          </section>

          <!-- Native Android APK Extension Preferences (Anikku ConfigurableAnimeSource) -->
          <section v-if="nativePrefs.length > 0 || loadingNative" class="ext-settings-section">
            <h4>{{ $t('ui.native_extension_settings') }}</h4>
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
                <label v-else-if="pref.type === 'select' && pref.key" class="ext-setting-field">
                  <span>{{ pref.title }}</span>
                  <select
                    :value="String(nativeValues[pref.key] ?? '')"
                    class="input-premium"
                    :disabled="!pref.enabled"
                    @change="setNativePref(pref.key, ($event.target as HTMLSelectElement).value)"
                  >
                    <option
                      v-for="(entry, idx) in pref.entries"
                      :key="pref.entryValues[idx] ?? idx"
                      :value="pref.entryValues[idx] ?? entry"
                    >
                      {{ entry }}
                    </option>
                  </select>
                </label>
                <label v-else-if="pref.type === 'text' && pref.key" class="ext-setting-field">
                  <span>{{ pref.title }}</span>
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
  </Teleport>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ArrowLeft, Globe } from 'lucide-vue-next'
import { api } from '@/api/client'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import { useVerificationStore } from '@/stores/verification'
import { useNotifications } from '@/stores/notifications'
import { getLanguageInfo } from '@/utils/languages'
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

const verification = useVerificationStore()
const notifications = useNotifications()

const saving = ref(false)
const loadingNative = ref(false)
const error = ref('')
const nativePrefs = ref<NativePreference[]>([])
const nativeValues = reactive<Record<string, unknown>>({})
const nativeChanged = new Set<string>()

const behavior = reactive({
  incognito_mode: false,
  custom_base_url: '',
  preferred_quality: 'auto',
  preferred_voice: 'auto',
  default_server: 'auto',
})

const langInfo = computed(() => getLanguageInfo(props.extension?.lang))

function setNativePref(key: string, value: unknown) {
  nativeValues[key] = value
  nativeChanged.add(key)
}

async function loadSettings() {
  if (!props.extension) return
  error.value = ''
  nativePrefs.value = []
  nativeChanged.clear()
  for (const k of Object.keys(nativeValues)) delete nativeValues[k]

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
  } catch {
    /* keep defaults */
  }

  if (props.extension.androidSourceId && props.extension.configurable) {
    loadingNative.value = true
    try {
      const res = await api.androidSource<NativePreference[]>(
        props.extension.androidSourceId,
        'preferences',
      )
      nativePrefs.value = res.result || []
      for (const pref of nativePrefs.value) {
        if (pref.key) nativeValues[pref.key] = pref.value ?? ''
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
    await api.saveSourcesSettings(props.extension.sourceId, {
      incognito_mode: behavior.incognito_mode,
      custom_base_url: behavior.custom_base_url.trim(),
      preferred_quality: behavior.preferred_quality,
      preferred_voice: behavior.preferred_voice,
      default_server: behavior.default_server,
    })
    if (props.extension.androidSourceId && nativeChanged.size > 0) {
      const patch = Object.fromEntries([...nativeChanged].map((k) => [k, nativeValues[k]]))
      await api.androidSource(props.extension.androidSourceId, 'set_preferences', patch)
    }
    notifications.notify('Paramètres enregistrés.', 'success')
    emit('saved')
    emit('close')
  } catch (err: unknown) {
    error.value = err instanceof Error ? err.message : 'Erreur lors de la sauvegarde.'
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
  background: var(--panel);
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
  gap: 18px;
}
.ext-settings-hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 6px;
}
.ext-settings-hero h3 {
  margin: 4px 0 0;
  font-size: 1.18rem;
}
.ext-settings-pkg {
  margin: 0;
  font-size: 0.78rem;
  color: var(--muted);
}
.ext-settings-metrics {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 20px;
  margin-top: 8px;
}
.ext-settings-metrics > div {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}
.ext-settings-metrics strong {
  font-size: 0.92rem;
}
.ext-settings-metrics span {
  font-size: 0.75rem;
  color: var(--muted);
}
.ext-metric-divider {
  width: 1px;
  height: 28px;
  background: var(--line-strong);
}
.ext-settings-hero-actions {
  display: flex;
  gap: 10px;
  width: 100%;
  margin-top: 10px;
}
.ext-settings-hero-actions > button {
  flex: 1;
  border-radius: 9999px;
}
.ext-settings-section h4 {
  margin: 0 0 8px 4px;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
}
.ext-settings-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  border-radius: 16px;
  background: var(--bg-soft);
  border: 1px solid var(--line);
}
.ext-setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.ext-setting-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.ext-setting-copy strong {
  font-size: 0.92rem;
}
.ext-setting-copy span {
  font-size: 0.78rem;
  color: var(--muted);
}
.ext-setting-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 0.85rem;
  font-weight: 500;
}
.ext-native-group {
  display: block;
  font-size: 0.8rem;
  color: var(--accent);
  margin-top: 4px;
}
.ext-settings-muted {
  font-size: 0.85rem;
  color: var(--muted);
  margin: 0;
}
.ext-settings-error {
  margin: 0;
  color: var(--red);
  font-size: 0.85rem;
}
.ext-settings-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid var(--line);
  background: var(--panel);
  flex-shrink: 0;
  position: relative;
  z-index: 2;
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
  width: 44px;
  height: 26px;
  border-radius: 9999px;
  background: var(--surface);
  border: 1.5px solid var(--muted);
  position: relative;
  transition: all 0.18s ease;
}
.m3-switch-track::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 17px;
  height: 17px;
  border-radius: 9999px;
  background: var(--muted);
  transition: all 0.18s ease;
}
.m3-switch-wrap input:checked + .m3-switch-track {
  background: var(--accent);
  border-color: var(--accent);
}
.m3-switch-wrap input:checked + .m3-switch-track::after {
  left: 21px;
  background: var(--on-accent);
}
</style>
