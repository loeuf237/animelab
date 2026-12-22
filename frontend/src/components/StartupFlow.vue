<template>
  <div v-if="flow.screen !== 'app'" class="startup-page">
    <aside class="startup-intro" aria-hidden="true">
      <img :src="brandIcon" alt="" />
      <span class="intro-eyebrow">ANIMELAB</span>
      <h2>{{ $t('ui.your_library_your_pace') }}</h2>
      <p>{{ $t('ui.a_home_for_your_series_downloads_and_next_episod') }}</p>
      <span class="intro-caption">{{ $t('ui.android_desktop_browser') }}</span>
    </aside>
    <section class="setup-window" :aria-label="$t('ui.set_up_animelab')" :aria-busy="flow.saving">
      <header class="setup-top">
        <button
          v-if="canGoBack"
          class="setup-back"
          type="button"
          :aria-label="$t('ui.back_2')"
          @click="back"
        >
          <ArrowLeft />
        </button>
        <span v-else class="setup-wordmark">AnimeLab</span>
        <span v-if="stepIndex >= 0" class="setup-step-label">{{
          $t('ui.step_of', { p0: stepIndex + 1, p1: steps.length })
        }}</span>
        <span v-else class="setup-step-label">{{ flow.snapshot?.currentVersion }}</span>
      </header>
      <main class="setup-content" id="setup-content" tabindex="-1">
        <template v-if="flow.screen === 'loading'">
          <RefreshCw class="setup-hero-icon checking-icon" aria-hidden="true" />
          <h1>{{ $t('ui.just_a_moment') }}</h1>
          <p class="setup-description" role="status">
            {{
              flow.engineStarting
                ? $t('ui.starting_the_engine')
                : flow.checking
                  ? $t('ui.checking_for_a_new_version')
                  : $t('ui.preparing_your_space')
            }}
          </p>
          <div class="setup-card">
            <p>
              {{
                flow.engineStarting
                  ? $t('ui.the_local_engine_is_starting_in_the_background')
                  : $t('ui.the_check_only_retrieves_release_information_no')
              }}
            </p>
          </div>
        </template>
        <template v-else-if="flow.screen === 'update' || flow.screen === 'updated'">
          <BadgeInfo class="setup-hero-icon" aria-hidden="true" />
          <h1>
            {{
              flow.screen === 'update'
                ? $t('ui.new_version_available')
                : $t('ui.updated_to_version', { p0: flow.snapshot?.currentVersion || '' })
            }}
          </h1>
          <p class="setup-description">
            {{ displayRelease?.version }}
            <span class="release-chip">{{
              flow.snapshot?.preferences.updateChannel === 'beta'
                ? $t('ui.beta_channel')
                : $t('ui.stable_channel')
            }}</span>
          </p>
          <div class="release-notes">
            <h2>AnimeLab {{ displayRelease?.version }}</h2>
            <p
              v-for="(line, index) in releaseNotes"
              :key="index"
              :class="{ 'note-heading': line.heading, 'note-item': line.item }"
            >
              {{ line.text }}
            </p>
            <a
              v-if="displayRelease"
              class="setup-text-link"
              :href="displayRelease.url"
              target="_blank"
              rel="noopener noreferrer"
              >{{ $t('ui.what_s_new') }} <ExternalLink
            /></a>
          </div>
          <label v-if="flow.screen === 'update' && downloadLinks.length > 1" class="setup-field"
            >{{ $t('ui.choose_a_download')
            }}<select v-model="selectedAsset">
              <option v-for="asset in downloadLinks" :key="asset.url" :value="asset.url">
                {{ asset.label }}
              </option>
            </select></label
          >
          <div
            v-if="
              flow.screen === 'update' && flow.installStatus && flow.installStatus.state !== 'idle'
            "
            class="update-progress-box"
            role="status"
          >
            <div class="update-progress-header">
              <span>{{
                flow.installStatus.message ? tx(flow.installStatus.message) : $t('ui.installing')
              }}</span>
              <span v-if="flow.installStatus.percent > 0">{{ flow.installStatus.percent }}%</span>
            </div>
            <div class="update-progress-track" aria-hidden="true">
              <div
                class="update-progress-fill"
                :style="{
                  width: `${Math.min(100, Math.max(0, flow.installStatus.percent || 0))}%`,
                }"
              ></div>
            </div>
            <p
              v-if="flow.installStatus.exportedPath"
              class="setup-fine-print"
              style="margin-top: 8px"
            >
              {{ $t('ui.downloaded_apk_saved_at', { p0: flow.installStatus.exportedPath }) }}
            </p>
            <div
              v-if="flow.installStatus.exportedPath"
              class="update-actions"
              style="margin-top: 8px"
            >
              <button
                v-if="flow.snapshot?.runtime === 'android'"
                type="button"
                class="btn btn-secondary"
                @click="nativeAction('open_downloads')"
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
            <p
              v-if="flow.installStatus.state === 'failed' && flow.installStatus.error"
              class="setup-error"
              role="alert"
            >
              {{ flow.installStatus.error }}
            </p>
          </div>
          <p v-if="flow.screen === 'update'" class="setup-fine-print">
            {{ $t('ui.download_the_release_then_follow_your_system_s_i') }}
          </p>
          <details
            v-if="flow.screen === 'update' && flow.snapshot?.runtime === 'android'"
            class="storage-guide play-protect-guide"
          >
            <summary>{{ $t('ui.play_protect_warning_title') }}</summary>
            <p>{{ $t('ui.play_protect_warning_body') }}</p>
            <p>{{ $t('ui.play_protect_verify_checksums') }}</p>
          </details>
        </template>
        <template v-else>
          <Rocket class="setup-hero-icon" aria-hidden="true" />
          <h1>{{ $t('ui.welcome') }}</h1>
          <p class="setup-description">
            {{ $t('ui.let_s_set_some_things_up_first_you_can_always_ch') }}
          </p>
          <div v-if="flow.screen === 'theme'" class="setup-card appearance-card">
            <h2>{{ $t('ui.make_it_yours') }}</h2>
            <ThemePicker />
            <label class="setup-field language-field"
              >{{ $t('ui.interface_language')
              }}<select :value="i18n.currentLang" @change="changeLanguage">
                <option v-for="loc in i18n.languages" :key="loc.code" :value="loc.code">
                  {{ loc.nativeName }}
                </option>
              </select></label
            >
          </div>
          <div v-else-if="flow.screen === 'storage'" class="setup-card">
            <FolderOpen class="setup-card-icon" aria-hidden="true" />
            <h2>{{ $t('ui.a_folder_for_your_episodes') }}</h2>
            <p>
              {{
                native?.android
                  ? $t('ui.choose_where_to_save_completed_videos_and_their')
                  : $t('ui.choose_where_the_animelab_engine_will_save_your')
              }}
            </p>
            <div class="chosen-folder">
              <Folder /><span>{{ native?.android ? native.destination : directory }}</span
              ><Check v-if="storageReady" />
            </div>
            <template v-if="native?.android">
              <button
                class="setup-primary"
                :disabled="busy || native.selectionPending"
                @click="nativeAction('choose_directory')"
              >
                {{
                  native.selectionPending ? $t('ui.selecting_a_folder') : $t('ui.select_a_folder')
                }}
              </button>
              <button
                class="setup-outlined"
                :disabled="busy || native.selectionPending"
                @click="nativeAction('use_downloads')"
              >
                {{ $t('ui.use_downloads_animelab') }}
              </button>
              <p v-if="native.selectionPending" role="status">
                {{ $t('ui.choose_a_subfolder_in_the_android_window_then_co') }}
              </p>
            </template>
            <template v-else-if="flow.snapshot?.storageEditable">
              <label class="setup-field"
                >{{ $t('ui.download_directory')
                }}<input
                  v-model="directory"
                  type="text"
                  autocomplete="off"
                  spellcheck="false"
                  @input="storageConfirmed = false"
              /></label>
              <button
                v-if="hasNativePicker"
                class="setup-outlined"
                :disabled="busy"
                @click="chooseDesktopDirectory"
              >
                {{ $t('ui.select_a_folder') }}
              </button>
              <button class="setup-primary" :disabled="busy" @click="confirmDirectory">
                {{ $t('ui.use_this_folder') }}
              </button>
            </template>
            <template v-else>
              <p>
                {{ $t('ui.storage_is_managed_by_the_server_this_browser_ca') }}
              </p>
              <button class="setup-primary" @click="storageConfirmed = true">
                {{ $t('ui.use_the_server_s_folder') }}
              </button>
            </template>
            <details class="storage-guide">
              <summary>{{ $t('ui.storage_guide') }}</summary>
              <p>
                {{ $t('ui.on_android_choose_a_subfolder_such_as_documents') }}
              </p>
              <p>{{ $t('ui.changing_folders_does_not_move_or_delete_your_ex') }}</p>
            </details>
            <p v-if="native?.error" role="alert">{{ tx(native.error) }}</p>
          </div>
          <div v-else-if="flow.screen === 'permissions'" class="setup-card permission-card">
            <div v-for="permission in permissions" :key="permission.action" class="permission-row">
              <component :is="permission.icon" aria-hidden="true" />
              <div>
                <h2>{{ tx(permission.title) }}</h2>
                <p>{{ tx(permission.description) }}</p>
              </div>
              <span v-if="permission.granted" class="permission-granted"
                ><Check />{{ $t('ui.granted') }}</span
              >
              <button
                v-else
                class="setup-grant"
                :disabled="busy"
                @click="nativeAction(permission.action)"
              >
                {{ $t('ui.grant') }}
              </button>
            </div>
            <p class="setup-fine-print">
              {{ $t('ui.these_permissions_are_optional_you_can_grant_the') }}
            </p>
          </div>
          <div v-if="isLastStep" class="setup-card community-card">
            <div class="community-card-head">
              <MessageCircle class="setup-card-icon" aria-hidden="true" />
              <div>
                <h2>{{ $t('ui.community_support') }}</h2>
                <p>
                  {{ $t('ui.join_the_official_animelab_telegram_group_for_su') }}
                </p>
              </div>
            </div>
            <a
              class="setup-outlined telegram-cta"
              href="https://t.me/AnimeLabGroup"
              target="_blank"
              rel="noopener noreferrer"
            >
              <MessageCircle aria-hidden="true" />
              <span>{{ $t('ui.join_the_telegram_group') }}</span>
              <ExternalLink aria-hidden="true" />
            </a>
            <p class="setup-fine-print">
              {{ $t('ui.optional_you_can_also_join_later_from_settings_a') }}
            </p>
          </div>
        </template>
        <p v-if="error || flow.error" class="setup-error" role="alert">
          {{ tx(error || flow.error) }}
        </p>
        <p
          v-if="flow.screen === 'theme' && flow.update?.status === 'offline'"
          class="setup-fine-print"
          role="status"
        >
          {{ $t('ui.update_checking_is_unavailable_you_can_continue') }}
        </p>
      </main>
      <footer class="setup-footer">
        <template v-if="flow.screen === 'loading'">
          <button v-if="flow.error" class="setup-primary" @click="flow.initialize()">
            {{ $t('ui.retry') }}
          </button>
          <button v-if="!flow.engineStarting" class="setup-outlined" @click="flow.skipCheck()">
            {{ $t('ui.continue_without_checking') }}
          </button>
        </template>
        <template v-else-if="flow.screen === 'updated'">
          <button class="setup-primary" :disabled="flow.saving" @click="flow.acknowledgeUpdate()">
            {{ $t('ui.continue') }}
          </button>
        </template>
        <template v-else-if="flow.screen === 'update'">
          <button
            v-if="applyActionLabel"
            type="button"
            class="setup-primary"
            :disabled="flow.installing"
            @click="flow.applyInstalledUpdate()"
          >
            <Rocket />{{ tx(applyActionLabel) }}
          </button>
          <button
            v-else-if="selectedAsset"
            type="button"
            class="setup-primary"
            :disabled="flow.installing"
            @click="startInAppInstall"
          >
            <Rocket />{{ flow.installing ? $t('ui.installing') : $t('ui.download_and_install') }}
          </button>
          <a
            :class="selectedAsset ? 'setup-outlined' : 'setup-primary'"
            :href="selectedAsset || flow.update?.release?.url"
            target="_blank"
            rel="noopener noreferrer"
            @click="downloadStarted = true"
            ><Download />{{ $t('ui.download') }}</a
          >
          <button class="setup-outlined" @click="flow.continueStartup()">
            {{ downloadStarted ? $t('ui.continue') : $t('ui.not_now') }}
          </button>
        </template>
        <template v-else>
          <div class="setup-dots" aria-hidden="true">
            <i
              v-for="(step, index) in steps"
              :key="step"
              :class="{ active: index === stepIndex, complete: index < stepIndex }"
            ></i>
          </div>
          <button
            class="setup-primary"
            :disabled="busy || flow.saving || (flow.screen === 'storage' && !storageReady)"
            @click="next"
          >
            {{ flow.saving ? $t('ui.saving_2') : isLastStep ? $t('ui.get_started') : $t('ui.next')
            }}<ArrowRight v-if="!isLastStep" />
          </button>
        </template>
      </footer>
    </section>
  </div>
</template>
<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  ArrowRight,
  BadgeInfo,
  BatteryCharging,
  Bell,
  Check,
  Download,
  ExternalLink,
  Folder,
  FolderOpen,
  MessageCircle,
  RefreshCw,
  Rocket,
} from 'lucide-vue-next'
import brandIcon from '@/assets/brand-icon.png'
import ThemePicker from './ThemePicker.vue'
import { getUpdateApplyActionLabel, useStartupStore } from '@/stores/startup'
import { useI18nStore } from '@/stores/i18n'
import { api, type AndroidStorageState } from '@/api/client'
import { tx } from '@/utils/locale'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const flow = useStartupStore()
const applyActionLabel = computed(() => getUpdateApplyActionLabel(flow.installStatus))
const i18n = useI18nStore()
const router = useRouter()
const native = ref<AndroidStorageState | null>(null)
const directory = ref('')
const storageConfirmed = ref(false)
const busy = ref(false)
const error = ref('')
const downloadStarted = ref(false)
const selectedAsset = ref('')
type PickerWindow = Window & {
  pywebview?: { api?: { choose_download_directory?: () => Promise<string | null> } }
}
const hasNativePicker = ref(false)
const steps = computed(() =>
  native.value?.android ? ['theme', 'storage', 'permissions'] : ['theme', 'storage'],
)
const stepIndex = computed(() => steps.value.indexOf(flow.screen))
const canGoBack = computed(() => stepIndex.value > 0)
const isLastStep = computed(() => stepIndex.value === steps.value.length - 1)
const storageReady = computed(() =>
  native.value?.android
    ? native.value.authorized &&
      !native.value.selectionPending &&
      (native.value.storageChosen || storageConfirmed.value)
    : storageConfirmed.value,
)
const permissions = computed(() => [
  {
    action: 'notifications',
    title: 'Notifications',
    description: 'Pour suivre vos téléchargements et les nouveaux épisodes.',
    icon: Bell,
    granted: native.value?.notificationsGranted,
  },
  {
    action: 'battery',
    title: 'Activité en arrière-plan',
    description:
      'Pour limiter les interruptions pendant les longs téléchargements et les mises à jour de la bibliothèque.',
    icon: BatteryCharging,
    granted: native.value?.batteryUnrestricted,
  },
])
const downloadLinks = computed(() => {
  const assets = flow.update?.release?.assets || []
  if (flow.snapshot?.runtime === 'android')
    return assets.filter((a) => a.name.toLowerCase().endsWith('.apk'))
  if (flow.snapshot?.runtime !== 'desktop') return assets
  const os = flow.snapshot.os
  const arch = flow.snapshot.architecture
  return assets.filter((a) => {
    const name = a.name.toLowerCase()
    if (os === 'windows') return name.includes('windows')
    if (os === 'darwin')
      return name.includes('macos') && (arch === 'arm64') === name.includes('arm64')
    return name.includes('linux')
  })
})
const displayRelease = computed(() => {
  const release = flow.update?.release
  if (
    flow.screen === 'updated' &&
    release?.version.replace(/^(?:android-)?v/, '') !==
      flow.snapshot?.currentVersion.replace(/^(?:android-)?v/, '')
  )
    return null
  return release
})
const releaseNotes = computed(() =>
  (displayRelease.value?.notes || t('ui.see_the_release_page_to_discover_what_s_new'))
    .split('\n')
    .filter(Boolean)
    .slice(0, 140)
    .map((line) => ({
      heading: /^#{1,6}\s/.test(line),
      item: /^[-*]\s/.test(line),
      text: line.replace(/^#{1,6}\s+|^[-*]\s+/g, '').replace(/\*\*/g, ''),
    })),
)
function isStandardAndroidApk(name: string): boolean {
  const lower = name.toLowerCase()
  return lower.endsWith('.apk') && (lower.includes('-standard-') || lower.endsWith('-standard.apk'))
}

function preferredDownloadAsset(assets: typeof downloadLinks.value) {
  if (!assets.length) return null
  if (flow.snapshot?.runtime === 'android') {
    const flavor =
      flow.snapshot.androidFlavor ||
      (flow.snapshot.native?.apkInstallSupported === false ? 'standard' : 'full')
    const wantStandard = flavor === 'standard'
    const matched = assets.find((asset) => isStandardAndroidApk(asset.name) === wantStandard)
    if (matched) return matched
  }
  return assets[0]
}

watch(
  [
    downloadLinks,
    () => flow.snapshot?.androidFlavor,
    () => flow.snapshot?.native?.apkInstallSupported,
  ],
  ([assets]) => {
    selectedAsset.value = preferredDownloadAsset(assets)?.url || ''
  },
  { immediate: true },
)
async function startInAppInstall() {
  downloadStarted.value = true
  await flow.installUpdate(selectedAsset.value || undefined)
}
watch(
  () => flow.snapshot,
  (state) => {
    if (state) {
      native.value = state.native
      directory.value = state.downloadDirectory
    }
  },
)
watch(
  () => flow.screen,
  async () => {
    error.value = ''
    await nextTick()
    document.getElementById('setup-content')?.focus()
  },
)
function back() {
  flow.screen = steps.value[stepIndex.value - 1] as 'theme' | 'storage'
}
async function next() {
  if (busy.value || flow.saving) return
  if (isLastStep.value) {
    busy.value = true
    try {
      if (await flow.finish()) {
        await router.replace('/library')
        flow.screen = 'app'
      }
    } finally {
      busy.value = false
    }
  } else flow.screen = steps.value[stepIndex.value + 1] as 'storage' | 'permissions'
}
async function changeLanguage(event: Event) {
  await i18n.changeLanguage((event.target as HTMLSelectElement).value)
}
let refreshingNative = false
async function refreshNative() {
  if (!native.value?.android || !['storage', 'permissions'].includes(flow.screen)) return
  if (refreshingNative) return
  refreshingNative = true
  try {
    native.value = await api.getAndroidStorage()
  } catch {
    /* The next user action reports transport errors. */
  } finally {
    refreshingNative = false
  }
}
async function nativeAction(action: string) {
  busy.value = true
  error.value = ''
  try {
    native.value = await api.androidStorageAction(action)
    if (action === 'use_downloads') storageConfirmed.value = true
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  } finally {
    busy.value = false
  }
}
async function confirmDirectory() {
  busy.value = true
  error.value = ''
  try {
    directory.value = (await api.saveDownloadDirectory(directory.value)).downloadDirectory
    storageConfirmed.value = true
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  } finally {
    busy.value = false
  }
}
async function chooseDesktopDirectory() {
  error.value = ''
  try {
    const selected = await (window as PickerWindow).pywebview?.api?.choose_download_directory?.()
    if (selected) {
      directory.value = selected
      storageConfirmed.value = false
      await confirmDirectory()
    }
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : String(failure)
  }
}
function pickerReady() {
  hasNativePicker.value = !!(window as PickerWindow).pywebview?.api?.choose_download_directory
}
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void flow.initialize()
  pickerReady()
  window.addEventListener('pywebviewready', pickerReady)
  window.addEventListener('focus', refreshNative)
  timer = setInterval(refreshNative, 2500)
})
onUnmounted(() => {
  if (timer) clearInterval(timer)
  window.removeEventListener('focus', refreshNative)
  window.removeEventListener('pywebviewready', pickerReady)
})
</script>
<style scoped src="./startup-flow.css"></style>
