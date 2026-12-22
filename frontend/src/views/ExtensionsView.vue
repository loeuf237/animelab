<template>
  <div class="extensions-view settings-page-layout fade-in">
    <!-- En-tête -->
    <header
      class="page-header"
      style="
        margin-bottom: 28px;
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        flex-wrap: wrap;
        gap: 16px;
      "
    >
      <div>
        <h1 class="page-title" style="display: flex; align-items: center; gap: 12px">
          <svg
            width="28"
            height="28"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#a78bfa"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path
              d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"
            />
            <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
            <line x1="12" y1="22.08" x2="12" y2="12" />
          </svg>
          {{ $t('ui.explore') }}
        </h1>
        <p class="page-sub">
          {{ $t('ui.install_and_enable_third_party_extensions_to_add') }}
        </p>
      </div>

      <div
        v-if="!isStandardAndroid"
        style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap"
      >
        <span
          v-if="updatesCount > 0"
          class="badge"
          style="
            background: rgba(245, 158, 11, 0.18);
            color: #fcd34d;
            border: 1px solid rgba(245, 158, 11, 0.4);
            padding: 8px 14px;
            border-radius: 9999px;
            font-weight: 600;
          "
        >
          🔄 <strong>{{ tx(updatesCount) }}</strong> {{ $t('ui.update_s_available') }}
        </span>
        <span
          class="badge"
          style="
            background: rgba(139, 92, 246, 0.15);
            color: #c4b5fd;
            border: 1px solid rgba(139, 92, 246, 0.3);
            padding: 8px 14px;
            border-radius: 9999px;
            font-weight: 500;
          "
        >
          <strong>{{ tx(enabledCount) }}</strong> / {{ tx(totalCount) }}
          {{ $t('ui.active_sources') }}
        </span>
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
      />
      <details class="extension-management">
        <summary>{{ $t('ui.repositories_imports_and_updates') }}</summary>
        <ExtensionRepositoriesPanel
          ref="repositoryPanel"
          @changed="fetchExtensions({ silent: true })"
        />

        <!-- Carte d'importation d'un magasin -->
        <section class="settings-card-pro extension-repo-card">
          <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 12px">
            <div
              style="
                width: 40px;
                height: 40px;
                border-radius: 10px;
                background: rgba(139, 92, 246, 0.2);
                display: flex;
                align-items: center;
                justify-content: center;
                color: #a78bfa;
              "
            >
              <svg
                width="22"
                height="22"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242" />
                <path d="M12 12v9" />
                <path d="m8 17 4 4 4-4" />
              </svg>
            </div>
            <div>
              <h2 style="font-size: 1.15rem; font-weight: 600; color: var(--text); margin: 0">
                {{ $t('ui.aniyomi_extension_store') }}
              </h2>
              <p style="font-size: 0.85rem; color: var(--muted); margin: 2px 0 0 0">
                {{ $t('ui.add_a_repository_to_automatically_sync_streaming') }}
              </p>
            </div>
          </div>

          <!-- Barre d'import -->
          <form @submit.prevent="handleImportRepo" style="margin-top: 16px">
            <div style="display: flex; gap: 10px; flex-wrap: wrap">
              <input
                v-model="repoUrl"
                type="url"
                class="input-premium extension-repo-input"
                placeholder="https://raw.githubusercontent.com/yuzono/anime-repo/repo/index.min.json"
                required
              />
              <button
                type="submit"
                class="btn btn-primary"
                :disabled="isImporting"
                style="
                  padding: 12px 24px;
                  font-weight: 600;
                  display: flex;
                  align-items: center;
                  gap: 8px;
                "
              >
                <div v-if="isImporting" class="spinner-sm"></div>
                <span>{{ isImporting ? $t('ui.importing_2') : $t('ui.import_repository_2') }}</span>
              </button>
            </div>
          </form>

          <!-- Raccourcis Dépôts Populaires -->
          <div
            style="
              margin-top: 14px;
              display: flex;
              align-items: center;
              gap: 8px;
              flex-wrap: wrap;
              font-size: 0.85rem;
              color: #9ca3af;
            "
          >
            <span>{{ $t('ui.recommended_repositories') }}</span>
            <button
              type="button"
              class="speed-preset-chip"
              @click="
                setRepoPreset(
                  'https://raw.githubusercontent.com/yuzono/anime-repo/repo/index.min.json',
                )
              "
            >
              <Zap :size="13" aria-hidden="true" /> Yuzono Anime Repo
            </button>
            <button
              type="button"
              class="speed-preset-chip"
              @click="
                setRepoPreset(
                  'https://raw.githubusercontent.com/aniyomiorg/aniyomi-extensions/repo/index.min.json',
                )
              "
            >
              📦 Anikku Repo
            </button>
          </div>

          <!-- Message d'information de règles -->
          <div
            style="
              margin-top: 16px;
              padding: 10px 14px;
              background: rgba(59, 130, 246, 0.08);
              border-left: 3px solid #60a5fa;
              border-radius: 4px;
              font-size: 0.82rem;
              color: #bfdbfe;
            "
          >
            ℹ️ <strong>{{ $t('ui.visibility_rule') }}</strong>
            {{ $t('ui.enabled_repositories_are_grouped_here_installed') }}
            <strong>{{ $t('ui.disabled_3') }}</strong>
            {{ $t('ui.manually_enable_only_those_you_want_to_use_for_s') }}
          </div>
        </section>

        <!-- Informations sur le magasin actuellement actif -->
        <div
          v-if="activeRepo"
          style="
            display: flex;
            justify-content: space-between;
            align-items: center;
            background: var(--panel);
            border: 1px solid var(--line);
            padding: 14px 20px;
            border-radius: 12px;
            margin-bottom: 20px;
            flex-wrap: wrap;
            gap: 10px;
          "
        >
          <div style="display: flex; align-items: center; gap: 10px">
            <span
              style="
                display: inline-block;
                width: 10px;
                height: 10px;
                border-radius: 50%;
                background: #10b981;
                box-shadow: 0 0 8px #10b981;
              "
            ></span>
            <div>
              <span
                style="
                  font-size: 0.8rem;
                  text-transform: uppercase;
                  letter-spacing: 0.05em;
                  color: var(--muted);
                "
                >{{ $t('ui.last_visited_repository') }}</span
              >
              <strong style="color: var(--text); margin-left: 6px; font-size: 0.95rem">{{
                tx(activeRepo.name)
              }}</strong>
            </div>
          </div>
          <div
            style="
              font-size: 0.85rem;
              color: #9ca3af;
              display: flex;
              align-items: center;
              gap: 10px;
              flex-wrap: wrap;
            "
          >
            <button
              class="btn btn-sm"
              :disabled="isCheckingUpdates || isImporting"
              @click="checkUpdates"
            >
              {{ isCheckingUpdates ? $t('ui.checking_2') : $t('ui.check_for_updates') }}
            </button>
            <button
              v-if="updatesCount > 0"
              class="btn btn-sm btn-primary"
              :disabled="isUpdatingAll"
              @click="handleUpdateAll"
            >
              {{ isUpdatingAll ? $t('ui.updating') : $t('ui.update_all') }} ({{ tx(updatesCount) }})
            </button>
            <button class="btn btn-sm" :disabled="isImporting" @click="refreshRepo">
              {{ $t('ui.refresh_repository_2') }}
            </button>
            <span>{{ $t('ui.catalog') }} {{ tx(totalCount) }} sources</span>
            <span>{{ $t('ui.active_3') }} {{ tx(enabledCount) }}</span>
          </div>
        </div>
      </details>
      <!-- Barre d'outils de filtrage & Recherche instantanée -->
      <div
        style="
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 12px;
          margin-bottom: 20px;
          flex-wrap: wrap;
        "
      >
        <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center">
          <button
            type="button"
            class="tab-btn"
            :class="{ active: filterLang === 'all' }"
            @click="filterLang = 'all'"
          >
            {{ $t('ui.all_3') }}{{ tx(totalCount) }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: filterLang === 'fr' }"
            @click="filterLang = 'fr'"
          >
            {{ $t('ui.french') }}{{ tx(frCount) }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: filterLang === 'active' }"
            @click="filterLang = 'active'"
          >
            {{ $t('ui.active_sources_only') }}{{ tx(enabledCount) }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: filterLang === 'updates' }"
            @click="filterLang = 'updates'"
          >
            {{ $t('ui.updates_2') }}{{ tx(updatesCount) }})
          </button>
        </div>
      </div>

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

      <!-- Grille des extensions compacte et fluide -->
      <div v-else-if="filteredExtensions.length > 0" class="extension-sections">
        <section v-for="group in extensionGroups" :key="group.label" class="extension-section">
          <h2>
            {{ tx(group.label) }} <small>{{ group.items.length }}</small>
          </h2>
          <article v-for="ext in group.items" :key="ext.id" class="ext-card ext-card-compact">
            <div class="ext-compact-left ext-main-info">
              <ExtensionAvatar :name="ext.name" :src="ext.icon_url || ext.iconUrl" />

              <div style="flex: 1; min-width: 0">
                <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap">
                  <h3 class="ext-title-text" :title="tx(ext.name)">{{ tx(ext.name) }}</h3>
                  <span
                    class="version-badge"
                    :style="{
                      fontSize: '0.68rem',
                      padding: '1px 5px',
                      background:
                        ext.lang === 'fr' ? '#2563eb' : ext.lang === 'all' ? '#7c3aed' : '#4b5563',
                    }"
                  >
                    {{ (ext.lang || 'ALL').toUpperCase() }}
                  </span>
                  <span
                    v-if="hasExtensionUpdate(ext)"
                    class="version-badge"
                    style="
                      font-size: 0.68rem;
                      padding: 1px 6px;
                      background: #d97706;
                      color: #fffbeb;
                      font-weight: 600;
                    "
                  >
                    {{ $t('ui.update_available') }}
                  </span>
                </div>

                <div
                  style="
                    display: flex;
                    align-items: center;
                    gap: 8px;
                    font-size: 0.75rem;
                    color: #9ca3af;
                    margin-top: 2px;
                    flex-wrap: wrap;
                  "
                >
                  <span v-if="hasExtensionUpdate(ext)" style="color: #fbbf24; font-weight: 600">
                    v{{ ext.installed_version || ext.version || '1.0' }} → v{{
                      ext.available_version || ext.version || '1.0'
                    }}
                  </span>
                  <span v-else>v{{ ext.installed_version || ext.version || '1.0' }}</span>
                  <template v-if="ext.base_url || ext.baseUrl">
                    <span>•</span>
                    <a
                      :href="ext.base_url || ext.baseUrl!"
                      target="_blank"
                      rel="noopener noreferrer"
                      style="
                        color: #818cf8;
                        text-decoration: none;
                        overflow: hidden;
                        text-overflow: ellipsis;
                        max-width: 140px;
                        white-space: nowrap;
                      "
                      :title="tx(ext.base_url || ext.baseUrl!)"
                    >
                      {{ tx(formatDomain(ext.base_url || ext.baseUrl!)) }}
                    </a>
                  </template>
                </div>

                <div
                  v-if="ext.capabilities_summary"
                  style="display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px"
                >
                  <span
                    v-if="ext.capabilities_summary.popular"
                    style="
                      font-size: 0.68rem;
                      padding: 1px 6px;
                      border-radius: 999px;
                      background: rgba(16, 185, 129, 0.14);
                      color: #6ee7b7;
                      display: inline-flex;
                      align-items: center;
                      gap: 3px;
                    "
                  >
                    <Flame :size="11" aria-hidden="true" /> {{ $t('ui.popular') }}
                  </span>
                  <span
                    v-if="(ext.capabilities_summary.tags_count || 0) > 0"
                    style="
                      font-size: 0.68rem;
                      padding: 1px 6px;
                      border-radius: 999px;
                      background: var(--accent-container);
                      color: var(--on-accent-container);
                      display: inline-flex;
                      align-items: center;
                      gap: 3px;
                    "
                  >
                    <Tag :size="11" aria-hidden="true" />
                    {{ tx(ext.capabilities_summary.tags_count) }} {{ $t('ui.tags') }}
                  </span>
                  <span
                    v-for="feedLabel in (ext.capabilities_summary.custom_feeds || []).slice(0, 2)"
                    :key="feedLabel"
                    style="
                      font-size: 0.68rem;
                      padding: 1px 6px;
                      border-radius: 999px;
                      background: rgba(236, 72, 153, 0.14);
                      color: #f9a8d4;
                    "
                  >
                    ✨ {{ tx(feedLabel) }}
                  </span>
                </div>
              </div>
            </div>

            <div v-if="ext.health?.length" class="extension-health" role="status">
              <strong>{{
                ext.health[0]!.recipe_revision === ext.recipe_revision
                  ? tx(ext.health[0]!.messageKey)
                  : $t('ui.recipe_changed_test_required')
              }}</strong>
              <small
                >{{ $t('ui.last_checked') }} :
                {{ new Date(ext.health[0]!.checked_at).toLocaleString() }} ·
                {{ Math.round(ext.health[0]!.duration_ms) }} ms · r{{
                  ext.health[0]!.recipe_revision
                }}</small
              >
            </div>
            <div class="extension-actions">
              <button
                v-if="hasExtensionUpdate(ext)"
                class="btn btn-sm btn-primary"
                :disabled="busyExtensions.has(ext.id)"
                @click="handleUpdateExtension(ext)"
              >
                {{ $t('ui.update') }} (v{{ tx(ext.available_version) }})
              </button>
              <router-link
                v-if="isExtensionActive(ext) && ext.runtime !== 'android-apk'"
                :to="{ name: 'sources', params: { sourceId: ext.pkg } }"
                class="btn btn-sm"
              >
                {{ $t('ui.explore') }}
              </router-link>
              <details class="extension-row-tools">
                <summary
                  :aria-label="$t('ui.settings_3', { p0: ext.name })"
                  :title="$t('ui.settings_3', { p0: ext.name })"
                >
                  <Settings2 :size="22" />
                </summary>
                <button
                  class="btn btn-sm"
                  :disabled="busyExtensions.has(ext.id)"
                  @click="diagnose(ext)"
                >
                  {{ $t('ui.test') }}
                </button>
                <button
                  v-if="ext.runtime !== 'android-apk'"
                  class="btn btn-sm"
                  :disabled="busyExtensions.has(ext.id)"
                  @click="handleRecompileExtension(ext)"
                >
                  {{ $t('ui.recompile') }}
                </button>
                <button
                  v-if="ext.runtime !== 'android-apk'"
                  class="btn btn-sm"
                  @click="editRecipe(ext)"
                >
                  {{ $t('ui.configure') }}
                </button>
              </details>
              <template v-if="androidAvailable">
                <button
                  v-if="busyExtensions.has(ext.id)"
                  type="button"
                  class="btn btn-sm btn-secondary ext-install-btn"
                  disabled
                >
                  <span class="spinner-sm" aria-hidden="true"></span>
                  <span>{{ $t('ui.downloading') }}</span>
                </button>
                <div v-else-if="activeAndroidOp(ext.pkg)" class="ext-android-pending">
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
                  class="btn btn-sm btn-primary ext-install-btn"
                  @click="handleToggleExtension(ext, true)"
                >
                  <Download :size="15" aria-hidden="true" />
                  <span>{{ $t('ui.install') }}</span>
                </button>
              </template>
              <label v-else class="toggle-switch">
                <input
                  type="checkbox"
                  :aria-label="`${isExtensionActive(ext) ? 'Désactiver' : 'Installer ou activer'} ${ext.name}`"
                  :checked="isExtensionActive(ext)"
                  :disabled="busyExtensions.has(ext.id)"
                  @change="handleToggleExtension(ext, ($event.target as HTMLInputElement).checked)"
                />
                <span class="toggle-slider"></span>
              </label>
            </div>
          </article>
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
          @click="importDefaultRepo"
        >
          <Zap :size="15" aria-hidden="true" />
          <span>{{ $t('ui.import_yuzono_anime_repo_in_one_click') }}</span>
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
    <!-- Notification Toast -->
  </div>
</template>

<script setup lang="ts">
import { Download, Flame, Settings2, Tag, Zap } from 'lucide-vue-next'
import RecipeHistory from '@/components/RecipeHistory.vue'
import ExplorerNavigation from '@/components/ExplorerNavigation.vue'
import ExtensionAvatar from '@/components/ExtensionAvatar.vue'
import VerificationPrompt from '@/components/VerificationPrompt.vue'
import ProxyRotationButton from '@/components/ProxyRotationButton.vue'
import NativeSourcesPanel from '@/components/NativeSourcesPanel.vue'
import SeanimeExtensionsPanel from '@/components/SeanimeExtensionsPanel.vue'
import { useVerificationStore, challengeFromError } from '@/stores/verification'
import type { SourceChallenge } from '@/types'
import { tx } from '@/utils/locale'
import { useNotifications } from '@/stores/notifications'
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/api/client'
import { useStartupStore } from '@/stores/startup'
import AndroidExtensionsPanel from '@/components/AndroidExtensionsPanel.vue'
import ExtensionRepositoriesPanel from '@/components/ExtensionRepositoriesPanel.vue'

const route = useRoute()
const router = useRouter()
const startupStore = useStartupStore()
const isStandardAndroid = computed(
  () =>
    startupStore.snapshot?.runtime === 'android' &&
    (startupStore.snapshot.androidFlavor === 'standard' ||
      startupStore.snapshot.native?.apkInstallSupported === false),
)
function resolveEcosystem(raw: unknown): 'aniyomi' | 'seanime' | 'native' {
  if (raw === 'native') return 'native'
  if (raw === 'seanime') return 'seanime'
  return isStandardAndroid.value ? 'seanime' : 'aniyomi'
}
const ecosystem = ref<'aniyomi' | 'seanime' | 'native'>(resolveEcosystem(route.query.ecosystem))
watch([() => route.query.ecosystem, isStandardAndroid], ([val]) => {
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
const activeAndroidOp = (pkg: string) => androidPanel.value?.activeOperationsByPkg?.[pkg] || null
import { useAnimeStore } from '@/stores/anime'
const animeStore = useAnimeStore()
import type { ExtensionSource } from '@/types'

const extensions = ref<ExtensionSource[]>([])
const busyExtensions = ref(new Set<number | string>())
const editingExtension = ref<ExtensionSource | null>(null)
const recipeText = ref('')
const isCheckingUpdates = ref(false)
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
async function checkUpdates() {
  isCheckingUpdates.value = true
  try {
    const res = await api.checkExtensionUpdates()
    await fetchExtensions({ silent: true })
    showToast(
      res.message ||
        (res.count
          ? `${res.count} mise(s) à jour disponible(s).`
          : 'Toutes vos extensions installées sont à jour.'),
      res.count ? 'info' : 'success',
    )
    if (res.count && res.count > 0) {
      filterLang.value = 'updates'
    }
  } catch (e: any) {
    showToast(e.message || 'Erreur lors de la vérification des mises à jour.', 'error')
  } finally {
    isCheckingUpdates.value = false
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
async function handleRecompileExtension(ext: ExtensionSource) {
  busyExtensions.value.add(ext.id)
  try {
    const res = await api.recompileExtension(ext.id)
    animeStore.homeFeed = null
    await fetchExtensions({ silent: true })
    showToast(res.message || `Recette recompilée pour ${ext.name}.`, 'success')
  } catch (e: any) {
    showToast(e.message || 'Erreur lors de la recompilation.', 'error')
  } finally {
    busyExtensions.value.delete(ext.id)
  }
}
const activeRepo = ref<any>(null)
const isLoading = ref(false)
const isImporting = ref(false)
const repoUrl = ref('https://raw.githubusercontent.com/yuzono/anime-repo/repo/index.min.json')

const filterLang = ref<'all' | 'fr' | 'active' | 'updates'>('all')
const searchQuery = ref('')

const notifications = useNotifications()
function showToast(message: string, tone: 'success' | 'error' | 'info' = 'info') {
  notifications.notify(message, tone)
}

function formatDomain(url: string) {
  return url.replace('https://', '').replace('http://', '').replace(/\/$/, '')
}

function isExtensionActive(ext: ExtensionSource) {
  return Boolean(ext.is_enabled ?? ext.enabled)
}

function hasExtensionUpdate(ext: ExtensionSource) {
  return Boolean(ext.has_update)
}

const totalCount = computed(() => extensions.value.length)
const enabledCount = computed(() => extensions.value.filter(isExtensionActive).length)
const updatesCount = computed(() => extensions.value.filter(hasExtensionUpdate).length)
const frCount = computed(
  () => extensions.value.filter((e) => (e.lang || '').toLowerCase() === 'fr').length,
)

const filteredExtensions = computed(() => {
  return extensions.value.filter((ext) => {
    if (androidPanel.value?.installedPackages.includes(ext.pkg)) return false
    // Filter by language / active / updates tab
    if (filterLang.value === 'fr' && (ext.lang || '').toLowerCase() !== 'fr') {
      return false
    }
    if (filterLang.value === 'active' && !isExtensionActive(ext)) {
      return false
    }
    if (filterLang.value === 'updates' && !hasExtensionUpdate(ext)) {
      return false
    }

    // Filter by search query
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
  const groups = new Map<string, ExtensionSource[]>()
  for (const ext of filteredExtensions.value) {
    const label = hasExtensionUpdate(ext)
      ? 'Mises à jour disponibles'
      : ext.is_installed || ext.isInstalled || ext.installed_version
        ? 'Installées'
        : ({ fr: 'Français', en: 'English', all: 'Multilingue' } as Record<string, string>)[
            ext.lang || 'all'
          ] || (ext.lang || 'Multilingue').toUpperCase()
    if (!groups.has(label)) groups.set(label, [])
    groups.get(label)!.push(ext)
  }
  return [...groups]
    .sort(([a], [b]) => {
      const rank = (label: string) =>
        label === 'Mises à jour disponibles' ? 0 : label === 'Installées' ? 1 : 2
      return rank(a) - rank(b) || a.localeCompare(b)
    })
    .map(([label, items]) => ({
      label,
      items: [...items].sort((a, b) => a.name.localeCompare(b.name)),
    }))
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

function importDefaultRepo() {
  setRepoPreset('https://raw.githubusercontent.com/yuzono/anime-repo/repo/index.min.json')
  void handleImportRepo()
}

function setRepoPreset(url: string) {
  repoUrl.value = url
}

async function handleImportRepo() {
  const url = repoUrl.value.trim()
  if (!url) return

  isImporting.value = true
  try {
    const res = await api.importExtensionRepo(url)
    animeStore.homeFeed = null
    showToast(
      `Dépôt "${res.repo_name || 'Anikku'}" importé avec succès (${res.count || 0} extensions) !`,
      'success',
    )
    await fetchExtensions({ silent: true })
  } catch (e: any) {
    showToast(e.message || "Échec de l'importation du dépôt.", 'error')
  } finally {
    isImporting.value = false
  }
}

async function handleToggleExtension(ext: ExtensionSource, enabled: boolean) {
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
  fetchExtensions()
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
</style>
