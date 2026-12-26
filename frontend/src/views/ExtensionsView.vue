<template>
  <div class="extensions-view settings-page-layout fade-in">
    <!-- En-tête style Anikku -->
    <header class="anikku-ext-topbar">
      <div class="anikku-ext-heading">
        <h1 class="page-title">{{ $t('ui.explore') }}</h1>
        <p class="page-sub">
          {{ $t('ui.install_and_enable_third_party_extensions_to_add') }}
        </p>
      </div>

      <div class="anikku-ext-topbar-actions" @click.stop>
        <button
          type="button"
          class="anikku-topbar-icon-btn"
          :aria-label="$t('ui.open_search')"
          :title="$t('ui.open_search')"
          data-testid="extensions-search-toggle"
          @click="emit('open-palette')"
        >
          <Search :size="19" aria-hidden="true" />
        </button>

        <button
          type="button"
          class="anikku-nsfw-btn"
          :class="{ active: extensionFilters.showNsfw }"
          :aria-pressed="extensionFilters.showNsfw"
          :title="$t('ui.show_nsfw_extensions')"
          data-testid="extensions-nsfw-toggle"
          @click="extensionFilters.toggleNsfw()"
        >
          18
        </button>

        <div class="anikku-overflow-wrap">
          <button
            type="button"
            class="anikku-topbar-icon-btn"
            :aria-label="$t('ui.more_options')"
            :title="$t('ui.more_options')"
            :aria-expanded="isTopMenuOpen"
            data-testid="extensions-overflow-btn"
            @click="isTopMenuOpen = !isTopMenuOpen"
          >
            <MoreVertical :size="19" aria-hidden="true" />
          </button>

          <div
            v-if="isTopMenuOpen"
            class="anikku-overflow-menu"
            role="menu"
            data-testid="extensions-overflow-menu"
          >
            <button
              type="button"
              role="menuitem"
              class="anikku-overflow-item"
              :disabled="isImporting"
              @click="handleTopRefresh"
            >
              {{ $t('ui.refresh') }}
            </button>
            <button
              type="button"
              role="menuitem"
              class="anikku-overflow-item"
              data-testid="extensions-menu-filter"
              @click="openFilterDialog"
            >
              {{ $t('ui.filter') }}
            </button>
            <button
              v-if="ecosystem === 'aniyomi' && !isStandardAndroid"
              type="button"
              role="menuitem"
              class="anikku-overflow-item anikku-overflow-accent"
              data-testid="extensions-menu-directory"
              @click="openDirectoryModal"
            >
              {{ $t('ui.extension_directory') }}
            </button>
            <button
              v-if="ecosystem === 'aniyomi' && isDesktopRuntime && desktopJvmStatus?.supported"
              type="button"
              role="menuitem"
              class="anikku-overflow-item"
              data-testid="extensions-menu-desktop-jvm"
              @click="openDesktopJvmPanel"
            >
              {{ $t('ui.desktop_jvm_runtime_menu') }}
            </button>
          </div>
        </div>
      </div>
    </header>

    <ExplorerNavigation active="extensions" />
    <div class="ecosystem-tabs" role="tablist" :aria-label="$t('ui.extension_ecosystem')">
      <button
        type="button"
        role="tab"
        class="tab-btn"
        :class="{ active: ecosystem === 'native' }"
        :aria-selected="ecosystem === 'native'"
        data-testid="ecosystem-tab-native"
        @click="setEcosystem('native')"
      >
        {{ $t('ui.native_sources_tab') }}
      </button>
      <button
        v-if="!isStandardAndroid"
        type="button"
        role="tab"
        class="tab-btn"
        :class="{ active: ecosystem === 'aniyomi' }"
        :aria-selected="ecosystem === 'aniyomi'"
        data-testid="ecosystem-tab-aniyomi"
        @click="setEcosystem('aniyomi')"
      >
        {{ $t('ui.aniyomi') }}
      </button>
      <button
        type="button"
        role="tab"
        class="tab-btn"
        :class="{ active: ecosystem === 'seanime' }"
        :aria-selected="ecosystem === 'seanime'"
        data-testid="ecosystem-tab-seanime"
        @click="setEcosystem('seanime')"
      >
        {{ $t('ui.seanime') }}
      </button>
    </div>

    <template v-if="ecosystem === 'aniyomi' && !isStandardAndroid">
      <section
        v-if="shouldShowDesktopJvmBanner && desktopJvmStatus"
        class="desktop-jvm-banner"
        :class="{ 'is-ready': desktopJvmStatus.available && !desktopJvmStatus.installing }"
        role="region"
        :aria-label="$t('ui.desktop_jvm_runtime_title')"
        data-testid="desktop-jvm-banner"
      >
        <div class="desktop-jvm-banner-head">
          <div class="desktop-jvm-banner-copy">
            <strong>{{ $t('ui.desktop_jvm_runtime_title') }}</strong>
            <p v-if="desktopJvmStatus.installing" class="desktop-jvm-banner-desc">
              {{ desktopJvmPhaseLabel }}
              <span v-if="desktopJvmStatus.total_bytes > 0">
                · {{ (desktopJvmStatus.downloaded_bytes / 1048576).toFixed(1) }} /
                {{ (desktopJvmStatus.total_bytes / 1048576).toFixed(1) }} Mo
              </span>
              ({{ desktopJvmStatus.percent }}%)
            </p>
            <p v-else-if="desktopJvmStatus.available" class="desktop-jvm-banner-desc">
              {{ desktopJvmReadyText }}
            </p>
            <p v-else-if="desktopJvmStatus.system_java_available" class="desktop-jvm-banner-desc">
              {{ desktopJvmSystemNoBridgeText }}
            </p>
            <p v-else class="desktop-jvm-banner-desc">
              {{ $t('ui.desktop_jvm_missing_desc') }}
            </p>
            <p
              v-if="desktopJvmStatus.error && !desktopJvmStatus.installing"
              class="desktop-jvm-banner-error"
              role="alert"
            >
              {{ desktopJvmStatus.error }}
            </p>
          </div>
          <button
            v-if="!desktopJvmStatus.installing"
            type="button"
            class="desktop-jvm-close-btn"
            :aria-label="$t('ui.close')"
            @click="dismissDesktopJvmBanner"
          >
            <X :size="16" aria-hidden="true" />
          </button>
        </div>

        <div v-if="desktopJvmStatus.installing" class="desktop-jvm-progress-track">
          <div
            class="desktop-jvm-progress-fill"
            :style="{ width: `${Math.max(3, desktopJvmStatus.percent)}%` }"
          ></div>
        </div>

        <div class="desktop-jvm-banner-actions">
          <template v-if="desktopJvmStatus.installing">
            <button type="button" class="btn btn-secondary btn-sm" @click="cancelDesktopJvmInstall">
              {{ $t('ui.cancel') }}
            </button>
          </template>
          <template v-else-if="desktopJvmStatus.available">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="desktopJvmBusy"
              @click="startDesktopJvmInstall('auto')"
            >
              {{ $t('ui.desktop_jvm_update_btn') }}
            </button>
            <button
              v-if="desktopJvmStatus.managed_has_files"
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="desktopJvmBusy"
              @click="uninstallDesktopJvm"
            >
              {{ $t('ui.uninstall') }}
            </button>
          </template>
          <template v-else>
            <button
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="desktopJvmBusy"
              data-testid="desktop-jvm-install-btn"
              @click="startDesktopJvmInstall('auto')"
            >
              {{
                desktopJvmStatus.system_java_available
                  ? $t('ui.desktop_jvm_install_bridge_btn')
                  : $t('ui.desktop_jvm_install_full_btn')
              }}
            </button>
          </template>
        </div>
      </section>

      <label class="explorer-search">
        <span>{{ $t('ui.search_extensions') }}</span>
        <input
          v-model="searchQuery"
          type="search"
          class="input-premium"
          :placeholder="$t('ui.name_language_or_package')"
        />
      </label>
      <AndroidExtensionsPanel
        ref="androidPanel"
        :query="searchQuery"
        :catalogue="extensions"
        :filter-mode="filterLang"
        @changed="fetchExtensions({ silent: true, skipAndroidReload: true })"
        @open-settings="openAndroidExtensionSettings"
      />

      <!-- Écran plein-cadre Répertoire d'extensions (style Anikku) -->
      <Teleport to="body">
        <div
          v-if="isDirectoryModalOpen"
          class="ext-directory-fullscreen"
          role="dialog"
          aria-modal="true"
          :aria-label="$t('ui.extension_directory')"
        >
          <ExtensionRepositoriesPanel
            ref="repositoryPanel"
            @changed="fetchExtensions({ silent: true })"
            @close="isDirectoryModalOpen = false"
          />
        </div>
      </Teleport>

      <!-- Loading spinner -->
      <VerificationPrompt :challenges="extensionChallenges" />
      <p v-if="diagnoseFailure" role="alert">
        {{ tx(diagnoseFailure.message) }}
        <ProxyRotationButton
          :domain="diagnoseFailure.domain"
          :retry="() => diagnose(diagnoseFailure!.extension)"
        />
      </p>
      <div v-if="isLoading" class="loading-state" style="padding: 60px 20px; text-align: center">
        <div class="spinner" style="margin: 0 auto 16px"></div>
        <p style="color: var(--muted)">{{ $t('ui.loading_extension_catalog') }}</p>
      </div>

      <!-- Liste style Anikku : 1 ligne compacte par extension -->
      <div v-else-if="filteredExtensions.length > 0" class="extension-sections anikku-ext-sections">
        <section v-for="group in extensionGroups" :key="group.key" class="extension-section">
          <div class="anikku-section-header">
            <h2>
              {{ group.label }} <small>{{ group.items.length }}</small>
            </h2>
            <button
              v-if="group.key === 'updates'"
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="isUpdatingAll"
              @click="handleUpdateAll"
            >
              {{ isUpdatingAll ? $t('ui.updating') : $t('ui.update_all') }}
            </button>
          </div>

          <div class="anikku-ext-list">
            <article
              v-for="ext in group.items"
              :key="ext.id"
              class="ext-card ext-card-anikku"
              :class="{ 'is-torrent-disabled': isTorrentExtension(ext) }"
              :aria-disabled="isTorrentExtension(ext) ? 'true' : undefined"
              :data-testid="`ext-row-${ext.pkg}`"
              @click="isTorrentExtension(ext) ? notifyComingSoon() : undefined"
            >
              <ExtensionAvatar :name="ext.name" :src="ext.icon_url || ext.iconUrl" />

              <div class="anikku-ext-copy">
                <h3 class="anikku-ext-title" :title="tx(ext.name)">{{ tx(ext.name) }}</h3>
                <p class="anikku-ext-meta">
                  <span>{{ getLanguageInfo(ext.lang).flag }}</span>
                  <span>{{ getLanguageInfo(ext.lang).label }}</span>
                  <span>•</span>
                  <span v-if="hasExtensionUpdate(ext)" class="anikku-ext-upgrade">
                    {{ ext.installed_version || ext.version || '1.0' }} →
                    {{ ext.available_version || ext.version || '1.0' }}
                  </span>
                  <span v-else>{{ ext.installed_version || ext.version || '1.0' }}</span>
                  <template v-if="ext.repo_name">
                    <span class="anikku-ext-repo">{{ ext.repo_name }}</span>
                  </template>
                  <span v-if="ext.nsfw" class="anikku-nsfw-tag">• 18+</span>
                </p>
              </div>

              <div class="anikku-ext-actions">
                <template v-if="isTorrentExtension(ext)">
                  <button
                    type="button"
                    class="anikku-icon-btn anikku-torrent-btn"
                    :title="$t('ui.coming_soon')"
                    :aria-label="$t('ui.coming_soon')"
                    aria-disabled="true"
                    :data-testid="`ext-torrent-${ext.pkg}`"
                    @click.stop="notifyComingSoon()"
                  >
                    <Download :size="19" aria-hidden="true" />
                  </button>
                </template>
                <template v-else>
                  <!-- Logo navigateur WebView -->
                  <button
                    v-if="(ext.base_url || ext.baseUrl) && verification.canOpenWebView"
                    type="button"
                    class="anikku-icon-btn"
                    :title="$t('ui.open_extension_webview')"
                    :aria-label="$t('ui.open_extension_webview')"
                    @click="openExtensionWebView(ext)"
                  >
                    <Globe :size="18" aria-hidden="true" />
                  </button>

                  <!-- Mise à jour disponible -->
                  <button
                    v-if="hasExtensionUpdate(ext)"
                    type="button"
                    class="anikku-icon-btn anikku-icon-accent"
                    :disabled="busyExtensions.has(ext.id)"
                    :title="`${$t('ui.update')} (v${ext.available_version})`"
                    :aria-label="$t('ui.update')"
                    @click="handleUpdateExtension(ext)"
                  >
                    <Download :size="18" aria-hidden="true" />
                  </button>

                  <!-- Installée -> bouton Paramètres (⚙️) style Anikku -->
                  <button
                    v-if="isExtensionInstalled(ext)"
                    type="button"
                    class="anikku-icon-btn"
                    :title="$t('ui.extension_settings')"
                    :aria-label="$t('ui.extension_settings')"
                    :data-testid="`ext-settings-${ext.pkg}`"
                    @click="openExtensionSettings(ext)"
                  >
                    <Settings :size="19" aria-hidden="true" />
                  </button>

                  <!-- Non installée -> bouton Installer (⬇️) -->
                  <template v-else>
                    <button
                      v-if="busyExtensions.has(ext.id)"
                      type="button"
                      class="anikku-icon-btn"
                      disabled
                      :aria-label="$t('ui.downloading')"
                    >
                      <span class="spinner-sm" aria-hidden="true"></span>
                    </button>
                    <div
                      v-else-if="androidAvailable && activeAndroidOp(ext.pkg)"
                      class="ext-android-pending"
                    >
                      <span class="ext-pending-chip">
                        <span class="spinner-sm" aria-hidden="true"></span>
                        {{
                          activeAndroidOp(ext.pkg)!.state === 'permission_required'
                            ? $t('ui.permission_required')
                            : $t('ui.pending_2')
                        }}
                      </span>
                      <button
                        type="button"
                        class="btn btn-sm btn-secondary"
                        @click="androidPanel?.cancelOperation(activeAndroidOp(ext.pkg)!.id)"
                      >
                        {{ $t('ui.cancel') }}
                      </button>
                    </div>
                    <button
                      v-else
                      type="button"
                      class="anikku-icon-btn anikku-icon-accent"
                      :title="$t('ui.install')"
                      :aria-label="$t('ui.install')"
                      :data-testid="`ext-install-${ext.pkg}`"
                      @click="handleToggleExtension(ext, true)"
                    >
                      <Download :size="19" aria-hidden="true" />
                    </button>
                  </template>
                </template>
              </div>
            </article>
          </div>
        </section>
      </div>

      <!-- Empty State -->
      <div
        v-else-if="
          extensions.length === 0 || !androidAvailable || (androidPanel?.visibleCount ?? 0) === 0
        "
        class="empty-state"
        style="
          padding: 60px 20px;
          text-align: center;
          background: rgba(18, 22, 40, 0.4);
          border-radius: 16px;
          border: 1px dashed rgba(255, 255, 255, 0.1);
        "
      >
        <div style="font-size: 2.5rem; margin-bottom: 12px">📦</div>
        <h3 style="font-size: 1.25rem; font-weight: 600; color: #f3f4f6; margin-bottom: 6px">
          {{
            extensions.length === 0
              ? $t('ui.no_active_extension_store')
              : $t('ui.no_extensions_match_the_filters')
          }}
        </h3>
        <p style="color: #9ca3af; max-width: 460px; margin: 0 auto 20px auto; font-size: 0.9rem">
          {{
            extensions.length === 0
              ? $t('ui.import_an_aniyomi_extension_catalog_above_to_vie')
              : $t('ui.modify_your_search_or_select_another_language_fi')
          }}
        </p>
        <button
          v-if="extensions.length === 0"
          type="button"
          class="btn btn-primary"
          @click="openDirectoryModal"
        >
          <span>{{ $t('ui.core_edition_add_repo_cta') }}</span>
        </button>
      </div>

      <section
        v-if="editingExtension"
        class="settings-card-pro"
        style="padding: 20px; margin-top: 20px"
      >
        <h2>{{ $t('ui.recipe_for') }} {{ tx(editingExtension.name) }}</h2>
        <p>
          {{ $t('ui.update_the_website_address_and_selectors_if_it_h') }}
        </p>
        <textarea
          v-model="recipeText"
          class="input-premium"
          style="width: 100%; min-height: 240px"
          :aria-label="$t('ui.json_recipe')"
        ></textarea>
        <button
          class="btn btn-primary"
          :disabled="busyExtensions.has(editingExtension.id)"
          @click="saveRecipe"
        >
          {{ $t('ui.save') }}
        </button>
        <button class="btn" @click="editingExtension = null">{{ $t('ui.close') }}</button>
        <RecipeHistory
          :key="editingExtension.id"
          :extension-id="editingExtension.id"
          @restored="recipeRestored"
        />
      </section>
    </template>
    <NativeSourcesPanel v-else-if="ecosystem === 'native'" />
    <SeanimeExtensionsPanel v-else />

    <ExtensionFilterDialog
      :open="isFilterDialogOpen"
      :languages="availableLanguages"
      @close="isFilterDialogOpen = false"
    />
    <ExtensionSettingsDialog
      :open="Boolean(settingsTarget)"
      :extension="settingsTarget"
      @close="settingsTarget = null"
      @saved="fetchExtensions({ silent: true })"
      @uninstall="handleUninstallFromSettings"
      @test="handleTestFromSettings"
    />
  </div>
</template>

<script setup lang="ts">
import { Download, Globe, MoreVertical, Search, Settings, X } from 'lucide-vue-next'
import RecipeHistory from '@/components/RecipeHistory.vue'
import ExplorerNavigation from '@/components/ExplorerNavigation.vue'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import ExtensionFilterDialog from '@/components/ExtensionFilterDialog.vue'
import ExtensionSettingsDialog, {
  type ExtensionSettingsTarget,
} from '@/components/ExtensionSettingsDialog.vue'
import VerificationPrompt from '@/components/VerificationPrompt.vue'
import ProxyRotationButton from '@/components/ProxyRotationButton.vue'
import NativeSourcesPanel from '@/components/NativeSourcesPanel.vue'
import SeanimeExtensionsPanel from '@/components/SeanimeExtensionsPanel.vue'
import { useVerificationStore, challengeFromError } from '@/stores/verification'
import { useExtensionFiltersStore } from '@/stores/extensionFilters'
import { usePullToRefresh } from '@/utils/pullRefresh'
import { getLanguageInfo } from '@/utils/languages'
import type { SourceChallenge } from '@/types'
import { tx } from '@/utils/locale'
import { useNotifications } from '@/stores/notifications'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/api/client'
import { useStartupStore } from '@/stores/startup'
import AndroidExtensionsPanel from '@/components/AndroidExtensionsPanel.vue'
import ExtensionRepositoriesPanel from '@/components/ExtensionRepositoriesPanel.vue'

const emit = defineEmits<{ (event: 'open-palette'): void }>()
const route = useRoute()
const router = useRouter()
const startupStore = useStartupStore()
const isCoreEdition = computed(
  () =>
    startupStore.snapshot?.coreEdition === true || startupStore.snapshot?.androidFlavor === 'core',
)
const isStandardAndroid = computed(
  () =>
    startupStore.snapshot?.runtime === 'android' &&
    !isCoreEdition.value &&
    (startupStore.snapshot.androidFlavor === 'standard' ||
      startupStore.snapshot.native?.apkInstallSupported === false),
)
function resolveEcosystem(raw: unknown): 'aniyomi' | 'seanime' | 'native' {
  if (raw === 'native') return 'native'
  if (raw === 'seanime') return 'seanime'
  if (isCoreEdition.value) return 'native'
  return isStandardAndroid.value ? 'seanime' : 'aniyomi'
}
const ecosystem = ref<'aniyomi' | 'seanime' | 'native'>(resolveEcosystem(route.query.ecosystem))
watch([() => route.query.ecosystem, isStandardAndroid, isCoreEdition], ([val]) => {
  ecosystem.value = resolveEcosystem(val)
})
function setEcosystem(next: 'aniyomi' | 'seanime' | 'native') {
  const effective = isStandardAndroid.value && next === 'aniyomi' ? 'seanime' : next
  ecosystem.value = effective
  const nextQuery = { ...route.query }
  if (effective === 'seanime' || effective === 'native') {
    nextQuery.ecosystem = effective
  } else {
    delete nextQuery.ecosystem
  }
  void router.replace({ query: nextQuery })
}
const repositoryPanel = ref<InstanceType<typeof ExtensionRepositoriesPanel> | null>(null)
const androidPanel = ref<InstanceType<typeof AndroidExtensionsPanel> | null>(null)
const androidAvailable = computed(() => Boolean(androidPanel.value?.available))
const isDesktopRuntime = computed(
  () => startupStore.snapshot?.runtime !== 'android' && !androidAvailable.value,
)
const desktopJvmStatus = ref<import('@/types/extensions').DesktopJvmStatus | null>(null)
const desktopJvmBusy = ref(false)
const desktopJvmDismissed = ref(false)
const showDesktopJvmManager = ref(false)
let desktopJvmPollTimer: number | null = null
let wasDesktopJvmInstalling = false

const shouldShowDesktopJvmBanner = computed(() => {
  const st = desktopJvmStatus.value
  if (!isDesktopRuntime.value || !st || !st.supported || st.disabled) return false
  if (st.installing || showDesktopJvmManager.value) return true
  if (st.available) return false
  return !desktopJvmDismissed.value
})

const desktopJvmPhaseLabel = computed(() => {
  const phase = desktopJvmStatus.value?.phase || 'downloading'
  const key = `ui.desktop_jvm_phase_${phase}`
  const translated = tUi(key)
  return translated === key ? tUi('ui.desktop_jvm_phase_downloading') : translated
})

const desktopJvmReadyText = computed(() => {
  const st = desktopJvmStatus.value
  if (!st) return ''
  const origin =
    st.jre_kind === 'system'
      ? tUi('ui.desktop_jvm_origin_system')
      : tUi('ui.desktop_jvm_origin_managed')
  return tUi('ui.desktop_jvm_ready_desc')
    .replace('{version}', String(st.java_version || 17))
    .replace('{origin}', origin)
})

const desktopJvmSystemNoBridgeText = computed(() => {
  const ver = desktopJvmStatus.value?.system_java_version || 17
  return tUi('ui.desktop_jvm_system_no_bridge_desc').replace('{version}', String(ver))
})

function stopDesktopJvmPolling() {
  if (desktopJvmPollTimer !== null) {
    window.clearInterval(desktopJvmPollTimer)
    desktopJvmPollTimer = null
  }
}

function startDesktopJvmPolling() {
  if (desktopJvmPollTimer !== null) return
  desktopJvmPollTimer = window.setInterval(() => {
    void fetchDesktopJvmStatus(false)
  }, 600)
}

async function fetchDesktopJvmStatus(refresh = false) {
  if (!isDesktopRuntime.value) return
  try {
    const st = await api.desktopJvmStatus(refresh)
    desktopJvmStatus.value = st
    if (st.installing) {
      wasDesktopJvmInstalling = true
      startDesktopJvmPolling()
    } else {
      stopDesktopJvmPolling()
      if (wasDesktopJvmInstalling) {
        wasDesktopJvmInstalling = false
        if (st.available) {
          showDesktopJvmManager.value = false
          showToast(tUi('ui.desktop_jvm_install_success'), 'success')
          await fetchExtensions({ silent: true })
        } else if (st.error) {
          showToast(st.error, 'error')
        }
      }
    }
  } catch {
    /* Non-fatal on older servers or offline probes */
  }
}

async function startDesktopJvmInstall(mode: 'auto' | 'bridge' | 'full' = 'auto') {
  if (desktopJvmBusy.value) return
  desktopJvmBusy.value = true
  desktopJvmDismissed.value = false
  try {
    const st = await api.installDesktopJvm(mode)
    desktopJvmStatus.value = st
    if (st.installing) {
      wasDesktopJvmInstalling = true
      startDesktopJvmPolling()
    } else if (st.available) {
      showToast(tUi('ui.desktop_jvm_install_success'), 'success')
      await fetchExtensions({ silent: true })
    }
  } catch (e: any) {
    showToast(e.message || tUi('ui.desktop_jvm_install_failed'), 'error')
  } finally {
    desktopJvmBusy.value = false
  }
}

async function cancelDesktopJvmInstall() {
  try {
    const st = await api.cancelDesktopJvmInstall()
    desktopJvmStatus.value = st
    showToast(tUi('ui.desktop_jvm_install_cancelled'), 'info')
  } catch (e: any) {
    showToast(e.message || tUi('ui.desktop_jvm_install_failed'), 'error')
  }
}

async function uninstallDesktopJvm() {
  if (desktopJvmBusy.value) return
  desktopJvmBusy.value = true
  try {
    const st = await api.uninstallDesktopJvm()
    desktopJvmStatus.value = st
    showToast(tUi('ui.desktop_jvm_uninstalled'), 'success')
    await fetchExtensions({ silent: true })
  } catch (e: any) {
    showToast(e.message || tUi('ui.desktop_jvm_install_failed'), 'error')
  } finally {
    desktopJvmBusy.value = false
  }
}

function openDesktopJvmPanel() {
  isTopMenuOpen.value = false
  desktopJvmDismissed.value = false
  showDesktopJvmManager.value = true
  void fetchDesktopJvmStatus(true)
}

function dismissDesktopJvmBanner() {
  desktopJvmDismissed.value = true
  showDesktopJvmManager.value = false
}
const activeAndroidOp = (pkg: string) => androidPanel.value?.activeOperationsByPkg?.[pkg] || null
import { useAnimeStore } from '@/stores/anime'
const animeStore = useAnimeStore()
import type { ExtensionSource } from '@/types'

const extensions = ref<ExtensionSource[]>([])
const busyExtensions = ref(new Set<number | string>())
const editingExtension = ref<ExtensionSource | null>(null)
const recipeText = ref('')
const isUpdatingAll = ref(false)

function editRecipe(ext: ExtensionSource) {
  editingExtension.value = ext
  recipeText.value = JSON.stringify(
    ext.recipe_json
      ? JSON.parse(ext.recipe_json)
      : {
          base_url: ext.base_url || '',
          search_request_path: '/?s={query}',
          search_selector: 'article',
          episode_list_selector: '.episodes a',
        },
    null,
    2,
  )
}
async function recipeRestored() {
  animeStore.homeFeed = null
  await fetchExtensions({ silent: true })
  const updated = extensions.value.find((ext) => ext.id === editingExtension.value?.id)
  if (updated) editRecipe(updated)
}
async function saveRecipe() {
  const ext = editingExtension.value
  if (!ext) return
  busyExtensions.value.add(ext.id)
  try {
    await api.configureExtension(ext.id, JSON.parse(recipeText.value))
    animeStore.homeFeed = null
    await fetchExtensions({ silent: true })
    editingExtension.value = null
    showToast('Recette enregistrée.', 'success')
  } catch (e: any) {
    showToast(e.message, 'error')
  } finally {
    busyExtensions.value.delete(ext.id)
  }
}
const extensionChallenges = ref<SourceChallenge[]>([])
const diagnoseFailure = ref<{ domain: string; message: string; extension: ExtensionSource } | null>(
  null,
)
function showDiagnoseFailure(ext: ExtensionSource, message: string) {
  try {
    const url = new URL(ext.base_url || ext.baseUrl || '')
    if (['http:', 'https:'].includes(url.protocol) && !url.username && !url.password)
      diagnoseFailure.value = { domain: url.hostname, message, extension: ext }
  } catch {
    /* An invalid recipe has no source session to rotate. */
  }
}
async function diagnose(ext: ExtensionSource) {
  busyExtensions.value.add(ext.id)
  extensionChallenges.value = []
  diagnoseFailure.value = null
  try {
    const result = await api.diagnoseExtension(ext.id)
    if (!result.success) showDiagnoseFailure(ext, result.message)
    showToast(`${ext.name} : ${tx(result.message)}`, result.success ? 'success' : 'error')
  } catch (e: any) {
    const challenge = challengeFromError(e)
    if (challenge) {
      extensionChallenges.value = [challenge]
      useVerificationStore().waitForVerification('extension-diagnose', [challenge], async () => {
        await diagnose(ext)
      })
    } else {
      showDiagnoseFailure(ext, e.message)
      showToast(e.message, 'error')
    }
  } finally {
    await fetchExtensions({ silent: true })
    busyExtensions.value.delete(ext.id)
  }
}
async function refreshRepo() {
  isImporting.value = true
  try {
    await api.refreshExtensions()
    animeStore.homeFeed = null
    await fetchExtensions({ silent: true })
    showToast('Dépôt actualisé.', 'success')
  } catch (e: any) {
    showToast(e.message, 'error')
  } finally {
    isImporting.value = false
  }
}
async function handleUpdateExtension(ext: ExtensionSource) {
  const perform = async () => {
    busyExtensions.value.add(ext.id)
    try {
      const res = await api.updateExtension(ext.id)
      animeStore.homeFeed = null
      await fetchExtensions({ silent: true })
      showToast(res.message || `${ext.name} mis à jour.`, 'success')
    } catch (e: any) {
      showToast(e.message || 'Erreur lors de la mise à jour.', 'error')
    } finally {
      busyExtensions.value.delete(ext.id)
    }
  }
  if (androidAvailable.value && androidPanel.value) {
    await androidPanel.value.ensureInstallPermission(perform)
  } else {
    await perform()
  }
}
async function handleUpdateAll() {
  const perform = async () => {
    isUpdatingAll.value = true
    try {
      const res = await api.updateAllExtensions()
      animeStore.homeFeed = null
      await fetchExtensions({ silent: true })
      const failed = res.failed?.length || 0
      const pending = res.pending_ids?.length || 0
      showToast(
        res.message ||
          `${res.count || 0} mise(s) à jour terminée(s), ${pending} en attente Android, ${failed} échec(s).`,
        failed ? 'error' : 'success',
      )
    } catch (e: any) {
      showToast(e.message || 'Erreur lors de la mise à jour globale.', 'error')
    } finally {
      isUpdatingAll.value = false
    }
  }
  if (androidAvailable.value && androidPanel.value) {
    await androidPanel.value.ensureInstallPermission(perform)
  } else {
    await perform()
  }
}
const activeRepo = ref<any>(null)
const isLoading = ref(false)
const isImporting = ref(false)

const filterLang = ref<'all' | 'fr' | 'active' | 'updates'>('all')
const searchQuery = ref('')

const notifications = useNotifications()
const verification = useVerificationStore()
const extensionFilters = useExtensionFiltersStore()
const { t: tUi } = useI18n()

const isTopMenuOpen = ref(false)
const isFilterDialogOpen = ref(false)
const isDirectoryModalOpen = ref(false)
const settingsTarget = ref<ExtensionSettingsTarget | null>(null)
const settingsExtensionRef = ref<ExtensionSource | null>(null)

function closeTopMenu() {
  isTopMenuOpen.value = false
}
function openFilterDialog() {
  isTopMenuOpen.value = false
  isFilterDialogOpen.value = true
}
function openDirectoryModal() {
  isTopMenuOpen.value = false
  isDirectoryModalOpen.value = true
}
async function handleTopRefresh() {
  isTopMenuOpen.value = false
  if (ecosystem.value === 'aniyomi') {
    await refreshRepo()
  }
}
function openExtensionWebView(ext: ExtensionSource) {
  const url = ext.base_url || ext.baseUrl
  if (url) void verification.openWebView(url)
}
function isExtensionInstalled(ext: ExtensionSource) {
  return Boolean(
    ext.is_installed || ext.isInstalled || ext.installed_version || isExtensionActive(ext),
  )
}
function openExtensionSettings(ext: ExtensionSource) {
  const androidTarget = androidPanel.value?.getPackageTarget?.(ext.pkg)
  if (androidTarget) {
    settingsExtensionRef.value = ext
    settingsTarget.value = androidTarget
    return
  }
  settingsExtensionRef.value = ext
  settingsTarget.value = {
    sourceId: ext.pkg,
    name: ext.name,
    pkg: ext.pkg,
    lang: ext.lang,
    version: ext.installed_version || ext.version || '',
    baseUrl: ext.base_url || ext.baseUrl || '',
    iconUrl: ext.icon_url || ext.iconUrl || '',
    canUninstall: true,
    canTest: true,
  }
}
function openAndroidExtensionSettings(target: ExtensionSettingsTarget) {
  settingsExtensionRef.value = null
  settingsTarget.value = target
}
async function handleUninstallFromSettings() {
  const ext = settingsExtensionRef.value
  if (ext) {
    settingsTarget.value = null
    await handleToggleExtension(ext, false)
  } else if (settingsTarget.value?.pkg) {
    const pkg = settingsTarget.value.pkg
    settingsTarget.value = null
    await api.uninstallAndroidExtension(pkg)
    await fetchExtensions({ silent: true })
  }
}
async function handleTestFromSettings() {
  const ext = settingsExtensionRef.value
  if (ext) {
    settingsTarget.value = null
    await diagnose(ext)
  }
}

const availableLanguages = computed(() => extensions.value.map((e) => e.lang || 'all'))

function showToast(
  message: string,
  tone: 'success' | 'error' | 'info' = 'info',
  durationMs?: number,
) {
  notifications.notify(message, tone, undefined, durationMs)
}

function isTorrentExtension(ext: ExtensionSource) {
  if (ext.is_torrent) return true
  const nameLow = (ext.name || '').toLowerCase()
  return nameLow.includes('(torrent') || nameLow.includes('torrent /')
}

function notifyComingSoon() {
  showToast(tUi('ui.coming_soon'), 'info', 1000)
}

function isExtensionActive(ext: ExtensionSource) {
  return Boolean(ext.is_enabled ?? ext.enabled)
}

function hasExtensionUpdate(ext: ExtensionSource) {
  return Boolean(ext.has_update) && !isTorrentExtension(ext) && !ext.awaiting_approval
}

const filteredExtensions = computed(() => {
  return extensions.value.filter((ext) => {
    if (androidAvailable.value) {
      if (
        androidPanel.value?.installedPackages.includes(ext.pkg) ||
        ext.is_installed ||
        ext.awaiting_approval ||
        ext.native_state === 'untrusted'
      ) {
        return false
      }
    }
    if (!extensionFilters.showNsfw && Boolean(ext.nsfw)) return false
    if (!extensionFilters.isLangEnabled(ext.lang)) return false

    if (searchQuery.value.trim()) {
      const q = searchQuery.value.trim().toLowerCase()
      const matchName = (ext.name || '').toLowerCase().includes(q)
      const matchPkg = `${ext.pkg || ''} ${ext.lang || ''}`.toLowerCase().includes(q)
      if (!matchName && !matchPkg) return false
    }

    return true
  })
})

const extensionGroups = computed(() => {
  const updates: ExtensionSource[] = []
  const installed: ExtensionSource[] = []
  const byLang = new Map<string, ExtensionSource[]>()

  for (const ext of filteredExtensions.value) {
    if (hasExtensionUpdate(ext)) {
      updates.push(ext)
    } else if (isExtensionInstalled(ext)) {
      installed.push(ext)
    } else {
      const info = getLanguageInfo(ext.lang)
      const key = `lang:${info.code}`
      if (!byLang.has(key)) byLang.set(key, [])
      byLang.get(key)!.push(ext)
    }
  }

  const sortByName = (list: ExtensionSource[]) =>
    [...list].sort((a, b) => a.name.localeCompare(b.name))

  const groups: { key: string; label: string; items: ExtensionSource[] }[] = []
  if (updates.length) {
    groups.push({
      key: 'updates',
      label: tUi('ui.updates_available_section'),
      items: sortByName(updates),
    })
  }
  if (installed.length) {
    groups.push({
      key: 'installed',
      label: tUi('ui.installed_section'),
      items: sortByName(installed),
    })
  }
  const langKeys = [...byLang.keys()].sort((a, b) => {
    const order = (k: string) =>
      k === 'lang:all' ? 0 : k === 'lang:fr' ? 1 : k === 'lang:en' ? 2 : 3
    return order(a) - order(b) || a.localeCompare(b)
  })
  for (const key of langKeys) {
    const code = key.replace('lang:', '')
    const info = getLanguageInfo(code)
    groups.push({
      key,
      label: `${info.flag} ${info.label}`,
      items: sortByName(byLang.get(key)!),
    })
  }
  return groups
})

async function fetchExtensions(options: { silent?: boolean; skipAndroidReload?: boolean } = {}) {
  const { silent = false, skipAndroidReload = false } = options
  if (!silent && extensions.value.length === 0) {
    isLoading.value = true
  }
  try {
    const res = await api.getExtensions()
    if (res) {
      activeRepo.value = res.active_repo || null
      extensions.value = res.extensions || res.installed || []
      await Promise.all([
        repositoryPanel.value?.reload(),
        skipAndroidReload ? Promise.resolve() : androidPanel.value?.reload(),
      ])
    }
  } catch (e: any) {
    if (!silent) {
      showToast(e.message || 'Erreur lors du chargement des extensions.', 'error')
    }
  } finally {
    isLoading.value = false
  }
}

async function handleToggleExtension(ext: ExtensionSource, enabled: boolean) {
  if (isTorrentExtension(ext)) {
    notifyComingSoon()
    return
  }
  if (busyExtensions.value.has(ext.id)) return
  if (
    enabled &&
    androidAvailable.value &&
    (ext.awaiting_approval ||
      ext.native_state === 'untrusted' ||
      androidPanel.value?.installedPackages.includes(ext.pkg) ||
      activeAndroidOp(ext.pkg))
  ) {
    return
  }
  const perform = async () => {
    busyExtensions.value.add(ext.id)
    try {
      const result = await api.toggleExtension(ext.id, enabled)
      animeStore.homeFeed = null
      await fetchExtensions({ silent: true })
      showToast(
        result.pending
          ? result.message ||
              'Confirmez l’installation dans Android, puis approuvez le paquet installé.'
          : `${ext.name} ${enabled ? 'activée' : 'désactivée'}.`,
        'success',
      )
    } catch (e: any) {
      showToast(e.message || "Erreur lors de l'activation/désactivation de l'extension.", 'error')
      await fetchExtensions({ silent: true })
    } finally {
      busyExtensions.value.delete(ext.id)
    }
  }
  if (enabled && androidAvailable.value && androidPanel.value) {
    await androidPanel.value.ensureInstallPermission(perform)
  } else {
    await perform()
  }
}

onMounted(() => {
  window.addEventListener('click', closeTopMenu)
  fetchExtensions()
  void fetchDesktopJvmStatus(false)
})
usePullToRefresh(() => fetchExtensions({ silent: false }))
onUnmounted(() => {
  window.removeEventListener('click', closeTopMenu)
  stopDesktopJvmPolling()
})
</script>

<style scoped>
.extensions-view {
  max-width: 1200px;
  padding: 24px 20px;
}
.extension-repo-card {
  margin-bottom: 28px;
  padding: 24px;
}
.extension-repo-input {
  flex: 1;
  min-width: min(320px, 100%);
  padding: 12px 16px;
  font-size: 0.95rem;
}
.extension-filter-field {
  position: relative;
  min-width: min(260px, 100%);
  flex: 1;
  max-width: 360px;
}
@media (max-width: 768px) {
  .extensions-view {
    padding: 0;
  }
  .extension-repo-card {
    padding: 14px;
    margin-bottom: 0;
  }
  .extension-repo-input {
    width: 100%;
    min-width: 0;
    flex-basis: 100%;
  }
  .extension-filter-field {
    min-width: 0;
    width: 100%;
    flex-basis: 100%;
  }
  .extension-actions .btn {
    min-height: 44px;
  }
}

.extension-health {
  min-width: 0;
  display: grid;
  gap: 4px;
  font-size: 0.78rem;
  overflow-wrap: anywhere;
}
.extension-health small {
  color: var(--text-secondary);
}
.toast-notification {
  position: fixed;
  bottom: 24px;
  right: 24px;
  padding: 12px 20px;
  border-radius: var(--radius-sm);
  background: rgba(15, 23, 42, 0.95);
  border: 1px solid var(--border-highlight);
  color: #fff;
  font-size: 0.9rem;
  font-weight: 600;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
  z-index: 500;
  animation: slideUp 0.25s ease;
}

.toast-success {
  border-left: 4px solid #10b981;
}

.toast-error {
  border-left: 4px solid #ef4444;
}

.toast-info {
  border-left: 4px solid var(--accent);
}

@keyframes slideUp {
  from {
    transform: translateY(20px);
    opacity: 0;
  }
  to {
    transform: translateY(0);
    opacity: 1;
  }
}

.spinner-sm {
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.3);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  display: inline-block;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.extensions-grid.results-grid {
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)) !important;
  gap: 12px !important;
}
.extensions-grid .ext-card-compact {
  min-width: 0;
  flex-direction: column !important;
  align-items: stretch !important;
}
.ext-main-info {
  width: 100%;
  min-width: 0;
}
.ext-title-text {
  white-space: normal !important;
  overflow-wrap: anywhere;
}
.extension-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.extension-actions .toggle-switch {
  margin-left: auto;
  flex-shrink: 0;
}
.ext-main-info .version-badge {
  flex-shrink: 0;
}
</style>

<style scoped>
.extension-management {
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 1rem;
  margin-bottom: 1.5rem;
}
.extension-management > summary {
  cursor: pointer;
  color: var(--accent);
  font-weight: 600;
  padding: 0.35rem;
}
.extension-management[open] > summary {
  margin-bottom: 1.5rem;
}
.explorer-search {
  display: grid;
  gap: 0.5rem;
  margin-bottom: 1.5rem;
}
.explorer-search span {
  color: var(--muted);
  font-size: 0.85rem;
}
.extension-section h2 {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  font-size: 1rem;
  color: var(--muted);
  margin: 1.5rem 0 0.5rem;
}
.extension-section h2 small {
  border-radius: 99px;
  padding: 0.2rem 0.5rem;
  background: var(--panel);
}
.extension-section .ext-card {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1rem 0.5rem;
  background: transparent;
  box-shadow: none;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
}
.extension-section .ext-main-info {
  flex: 1;
  min-width: min(260px, 100%);
}
.extension-section .extension-actions {
  margin: 0;
  border: 0;
  padding: 0;
  flex-wrap: wrap;
}
.extension-section .extension-health {
  width: 100%;
  order: 2;
}
</style>

<style scoped>
.extensions-view .page-header {
  margin-bottom: 0 !important;
}
.extension-row-tools > summary {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  cursor: pointer;
  color: var(--muted);
  border-radius: 50%;
  list-style: none;
}
.extension-row-tools > summary:hover {
  background: var(--panel);
  color: var(--accent);
}
.extension-row-tools[open] > button {
  margin: 0.25rem;
}
.ext-install-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
}
.ext-android-pending {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.45rem;
}
.ext-pending-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.78rem;
  padding: 0.3rem 0.65rem;
  border-radius: 999px;
  background: var(--panel);
  border: 1px solid var(--line);
  color: var(--muted);
}
.ecosystem-tabs {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin: 4px 0 20px;
  padding: 5px;
  border-radius: 14px;
  background: var(--panel);
  border: 1px solid var(--line);
  flex-wrap: nowrap;
  max-width: 100%;
  overflow-x: auto;
  scrollbar-width: none;
}
.ecosystem-tabs::-webkit-scrollbar {
  display: none;
}
.ecosystem-tabs .tab-btn {
  min-height: 36px;
  padding: 7px 14px;
  border-radius: 10px;
  border-bottom: 2px solid transparent;
  font-size: 0.88rem;
  font-weight: 700;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
}
.ecosystem-tabs .tab-btn.active {
  background: rgba(20, 184, 166, 0.14);
  color: var(--accent);
  border-bottom-color: var(--accent);
}
@media (max-width: 480px) {
  .ecosystem-tabs {
    display: flex;
    width: 100%;
    gap: 4px;
    padding: 4px;
  }
  .ecosystem-tabs .tab-btn {
    flex: 1 1 0;
    min-width: 0;
    padding: 7px 8px;
    font-size: 0.82rem;
    text-align: center;
    justify-content: center;
  }
}

/* Anikku compact extensions layout */
.anikku-ext-topbar {
  display: flex;
  flex-direction: row;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.anikku-ext-heading {
  flex: 1 1 auto;
  min-width: 0;
  text-align: left;
}
.anikku-ext-heading .page-title {
  margin: 0;
}
.anikku-ext-heading .page-sub {
  margin: 4px 0 0;
}
.anikku-ext-topbar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  padding-top: 2px;
}
.anikku-topbar-icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.anikku-topbar-icon-btn:hover,
.anikku-topbar-icon-btn.active {
  background: var(--panel-subtle);
  color: var(--accent);
}
.anikku-nsfw-btn {
  min-width: 34px;
  height: 34px;
  padding: 0 7px;
  border-radius: 8px;
  border: 1.5px solid var(--line-strong);
  background: transparent;
  color: var(--muted);
  font-size: 0.78rem;
  font-weight: 700;
  text-decoration: line-through;
  opacity: 0.65;
}
.anikku-nsfw-btn.active {
  border-color: var(--red);
  color: var(--red);
  background: rgba(248, 113, 113, 0.1);
  text-decoration: none;
  opacity: 1;
}
.anikku-overflow-wrap {
  position: relative;
}
.anikku-overflow-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 6px);
  min-width: 220px;
  background: var(--panel-strong);
  border: 1px solid var(--line-strong);
  border-radius: 14px;
  padding: 6px;
  box-shadow: var(--shadow);
  z-index: 60;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.anikku-overflow-item {
  width: 100%;
  text-align: left;
  border: none;
  background: transparent;
  color: var(--text);
  padding: 10px 12px;
  border-radius: 9px;
  font-size: 0.9rem;
  font-weight: 500;
}
.anikku-overflow-item:hover {
  background: var(--panel-subtle);
}
.anikku-overflow-accent {
  color: var(--accent);
  font-weight: 600;
}
.anikku-ext-sections {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.anikku-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}
.anikku-section-header h2 {
  margin: 0;
  font-size: 0.88rem;
  font-weight: 700;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 6px;
}
.anikku-ext-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.ext-card.ext-card-anikku {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 12px;
  border-radius: 12px;
  border: 1px solid transparent;
  background: transparent;
  box-shadow: none;
  transition: background var(--transition);
}
.ext-card.ext-card-anikku:hover {
  background: var(--panel);
  border-color: var(--line);
}
.anikku-ext-copy {
  flex: 1;
  min-width: 0;
}
.anikku-ext-title {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.anikku-ext-meta {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.anikku-ext-upgrade {
  color: var(--accent);
  font-weight: 600;
}
.anikku-ext-repo {
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0.85;
}
.anikku-nsfw-tag {
  color: var(--red);
  font-weight: 700;
  flex-shrink: 0;
}
.anikku-ext-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.anikku-icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 9999px;
  border: none;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.anikku-icon-btn:hover {
  background: var(--panel-subtle);
  color: var(--text);
}
.anikku-icon-accent {
  color: var(--accent);
}
.ext-card-anikku.is-torrent-disabled {
  opacity: 0.48;
  filter: grayscale(0.85);
  cursor: not-allowed;
}
.ext-card-anikku.is-torrent-disabled .anikku-torrent-btn {
  opacity: 0.55;
  cursor: not-allowed;
}
.ext-directory-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: var(--bg);
}
.ext-directory-sheet {
  width: 100%;
  max-width: 720px;
  max-height: 88vh;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 20px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: var(--shadow);
}
.ext-directory-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--line);
}
.ext-directory-header h2 {
  margin: 0;
  font-size: 1.05rem;
}
.ext-directory-body {
  padding: 16px 18px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.ext-active-repo-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: var(--bg-soft);
  border: 1px solid var(--line);
  padding: 12px 16px;
  border-radius: 12px;
  flex-wrap: wrap;
  gap: 10px;
}
.ext-repo-dot {
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--green);
}
.ext-repo-overline {
  font-size: 0.76rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
}
.desktop-jvm-banner {
  margin: 0 0 14px;
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: var(--bg-soft);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.desktop-jvm-banner.is-ready {
  border-color: color-mix(in srgb, var(--green) 40%, var(--line));
}
.desktop-jvm-banner-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.desktop-jvm-banner-copy {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.desktop-jvm-banner-copy strong {
  font-size: 0.94rem;
}
.desktop-jvm-banner-desc {
  margin: 0;
  font-size: 0.84rem;
  color: var(--muted);
  line-height: 1.4;
}
.desktop-jvm-banner-error {
  margin: 2px 0 0;
  font-size: 0.82rem;
  color: var(--danger, #e5534b);
}
.desktop-jvm-close-btn {
  border: none;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  padding: 4px;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.desktop-jvm-close-btn:hover {
  background: var(--panel);
  color: var(--text);
}
.desktop-jvm-progress-track {
  width: 100%;
  height: 6px;
  border-radius: 999px;
  background: var(--panel);
  overflow: hidden;
}
.desktop-jvm-progress-fill {
  height: 100%;
  background: var(--accent);
  border-radius: 999px;
  transition: width 0.25s ease;
}
.desktop-jvm-banner-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
</style>
