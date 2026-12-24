<template>
  <div
    class="settings-dashboard-pro settings-page-layout fade-in"
    :class="{ 'has-mobile-dirty-bar': isMobileViewport && !showMobileHub && hasUnsavedChanges }"
  >
    <!-- Header principal (Desktop) -->
    <header class="settings-header-pro">
      <div>
        <h1 class="page-title" style="margin: 0">{{ $t('ui.settings') }}</h1>
        <p class="page-sub" style="margin: 4px 0 0">
          {{ $t('ui.configure_the_interface_directories_bandwidth_an') }}
        </p>
      </div>

      <button type="button" class="btn btn-primary" :disabled="isSaving" @click="saveAll">
        <Save :size="16" aria-hidden="true" />
        <span>{{ isSaving ? $t('ui.saving') : $t('ui.save_settings') }}</span>
      </button>
    </header>

    <!-- Proposition A : Hub Material 3 natif sur mobile (/settings sans ?tab=...) -->
    <section v-if="showMobileHub" class="settings-mobile-hub" :aria-label="$t('ui.settings')">
      <div class="m3-hub-search-wrap">
        <Search :size="17" class="m3-hub-search-icon" aria-hidden="true" />
        <input
          v-model="settingsSearchQuery"
          type="search"
          class="m3-hub-search-input"
          :placeholder="$t('ui.search_settings')"
          :aria-label="$t('ui.search_settings')"
        />
        <button
          v-if="settingsSearchQuery"
          type="button"
          class="icon-button m3-hub-search-clear"
          :aria-label="$t('ui.close')"
          @click="settingsSearchQuery = ''"
        >
          <X :size="16" aria-hidden="true" />
        </button>
      </div>

      <div v-if="settingsSearchQuery.trim()" class="m3-hub-results">
        <h2 class="m3-hub-section-label">{{ $t('ui.results') }}</h2>
        <div v-if="filteredSettingHits.length === 0" class="m3-hub-empty">
          {{ $t('ui.no_settings_found') }}
        </div>
        <button
          v-for="hit in filteredSettingHits"
          :key="hit.id"
          type="button"
          class="m3-hub-row"
          @click="openMobileSection(hit.tab)"
        >
          <span class="m3-hub-row-icon">
            <component :is="hit.icon" :size="20" aria-hidden="true" />
          </span>
          <span class="m3-hub-row-text">
            <strong class="m3-hub-row-title">{{ hit.title }}</strong>
            <small class="m3-hub-row-sub">{{ hit.subtitle }}</small>
          </span>
          <ChevronRight :size="18" class="m3-hub-chevron" aria-hidden="true" />
        </button>
      </div>

      <nav v-else class="m3-hub-list" :aria-label="$t('ui.section')">
        <button
          v-for="sec in mobileHubSections"
          :key="sec.id"
          type="button"
          class="m3-hub-row"
          @click="openMobileSection(sec.id)"
        >
          <span class="m3-hub-row-icon">
            <component :is="sec.icon" :size="20" aria-hidden="true" />
          </span>
          <span class="m3-hub-row-text">
            <strong class="m3-hub-row-title">{{ sec.title }}</strong>
            <small class="m3-hub-row-sub">{{ sec.summary }}</small>
          </span>
          <ChevronRight :size="18" class="m3-hub-chevron" aria-hidden="true" />
        </button>
      </nav>
    </section>

    <div v-else class="settings-layout-grid">
      <nav class="settings-nav-tabs" :aria-label="$t('ui.section')">
        <button
          type="button"
          class="settings-nav-tab"
          :class="{ active: currentTab === 'general' }"
          @click="currentTab = 'general'"
        >
          <Globe :size="17" aria-hidden="true" />
          <span>{{ $t('ui.general') }}</span>
        </button>

        <button
          type="button"
          class="settings-nav-tab"
          :class="{ active: currentTab === 'downloads' }"
          @click="currentTab = 'downloads'"
        >
          <Download :size="17" aria-hidden="true" />
          <span>{{ $t('ui.downloads') }}</span>
        </button>

        <button
          type="button"
          class="settings-nav-tab"
          :class="{ active: currentTab === 'sources' }"
          @click="currentTab = 'sources'"
        >
          <Film :size="17" aria-hidden="true" />
          <span>Sources</span>
        </button>

        <button
          type="button"
          class="settings-nav-tab"
          :class="{ active: currentTab === 'storage' }"
          @click="currentTab = 'storage'"
        >
          <HardDrive :size="17" aria-hidden="true" />
          <span>{{ $t('ui.system_storage') }}</span>
        </button>

        <button
          type="button"
          class="settings-nav-tab"
          :class="{ active: currentTab === 'proxy' }"
          @click="currentTab = 'proxy'"
        >
          <Network :size="17" aria-hidden="true" />
          <span>{{ $t('ui.proxy_network') }}</span>
        </button>

        <button
          type="button"
          class="settings-nav-tab"
          :class="{ active: currentTab === 'about' }"
          @click="currentTab = 'about'"
        >
          <Info :size="17" aria-hidden="true" />
          <span>{{ $t('ui.about') }}</span>
        </button>
      </nav>

      <div class="settings-panes-col">
        <!-- Onglet 1 : Général & Réseau HTTP -->
        <div
          v-show="currentTab === 'general'"
          class="settings-tab-pane"
          :class="{ active: currentTab === 'general' }"
        >
          <section class="settings-card-pro">
            <div class="settings-card-header-pro">
              <div class="settings-card-icon-pro">
                <svg width="20" height="20" viewBox="0 0 24 24">
                  <circle cx="12" cy="12" r="10" />
                  <line x1="2" y1="12" x2="22" y2="12" />
                  <path
                    d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"
                  />
                </svg>
              </div>
              <div>
                <h2 class="settings-card-title-pro">{{ $t('ui.general') }}</h2>
                <p class="settings-card-sub-pro">
                  {{ $t('ui.interface_language_http_identity_and_media_organ') }}
                </p>
              </div>
            </div>

            <!-- Langue (Desktop select + Mobile Bottom Sheet) -->
            <div class="setting-row-pro setting-row-lang-desktop">
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.interface_language_2')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.choose_the_language_of_the_animelab_interface') }}
                </div>
                <div v-if="i18nStore.isCommunityLanguage" class="setting-lang-community">
                  <span class="badge">{{ $t('ui.community_translation_badge') }}</span>
                  <span
                    v-if="
                      i18nStore.currentMeta.completion !== undefined &&
                      i18nStore.currentMeta.completion < 100
                    "
                    class="setting-lang-coverage"
                  >
                    {{ $t('ui.translation_coverage', { p0: i18nStore.currentMeta.completion }) }}
                  </span>
                </div>
                <a
                  :href="i18nStore.contributeUrl"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="setting-lang-contribute"
                >
                  {{ $t('ui.contribute_translations') }} ↗
                </a>
              </div>
              <div class="setting-ctrl-pro">
                <select
                  :value="i18nStore.currentLang"
                  class="input-premium setting-select-pro"
                  :aria-label="$t('ui.interface_language_2')"
                  @change="onLanguageChange(($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="loc in i18nStore.languages" :key="loc.code" :value="loc.code">
                    {{
                      loc.completion !== undefined && loc.completion < 100
                        ? `${loc.nativeName} (${loc.completion}%)`
                        : loc.nativeName
                    }}
                  </option>
                </select>
              </div>
            </div>

            <button
              type="button"
              class="setting-row-lang-mobile"
              :aria-label="$t('ui.interface_language_2')"
              @click="langSheetOpen = true"
            >
              <span class="setting-row-lang-mobile-meta">
                <span class="setting-title-pro">{{ $t('ui.interface_language_2') }}</span>
                <span class="setting-desc-pro">{{ i18nStore.currentMeta.nativeName }}</span>
              </span>
              <ChevronRight :size="18" class="m3-hub-chevron" aria-hidden="true" />
            </button>

            <AppUpdateSettings />

            <!-- Thème d'affichage -->
            <div class="setting-row-pro setting-row-theme-picker">
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.display_theme')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.interface_color_scheme') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <ThemePicker @change="onThemeChange" />
              </div>
            </div>

            <!-- Appui long 0,5 s sur les cartes d'animé (Android uniquement) -->
            <div
              v-if="isAndroidRuntime"
              class="setting-row-pro"
              data-testid="setting-long-press-library"
            >
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.long_press_library_title')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.long_press_library_desc') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <label class="toggle-switch">
                  <input
                    type="checkbox"
                    :checked="longPressStore.enabled"
                    data-testid="toggle-long-press-library"
                    @change="longPressStore.setEnabled(($event.target as HTMLInputElement).checked)"
                  />
                  <span class="toggle-slider"></span>
                </label>
              </div>
            </div>

            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label class="setting-title-pro">{{ $t('ui.source_network_profile') }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.stable_chrome_profile_http_identity_matches_the') }}
                </div>
              </div>
            </div>

            <!-- Organisation Plex / Jellyfin -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.plex_jellyfin_organization')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.create_a_standard_directory_structure') }}
                  <code>{{ $t('ui.anime_name_season_01_s01exx_mp4') }}</code
                  >.
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <label class="toggle-switch">
                  <input v-model="plexOrganization" type="checkbox" />
                  <span class="toggle-slider"></span>
                </label>
              </div>
            </div>
          </section>
          <ExternalPlayerSettings />
        </div>

        <!-- Onglet 2 : Téléchargements & Bande Passante -->
        <div
          v-show="currentTab === 'downloads'"
          class="settings-tab-pane"
          :class="{ active: currentTab === 'downloads' }"
        >
          <section class="settings-card-pro">
            <div class="settings-card-header-pro">
              <div class="settings-card-icon-pro">
                <svg width="20" height="20" viewBox="0 0 24 24">
                  <path d="M12 3v11" />
                  <path d="m7 10 5 5 5-5" />
                  <path d="M5 20h14" />
                </svg>
              </div>
              <div>
                <h2 class="settings-card-title-pro">
                  {{ $t('ui.downloads_bandwidth') }}
                </h2>
                <p class="settings-card-sub-pro">
                  {{ $t('ui.manage_bandwidth_parallel_downloads_and_the_queu') }}
                </p>
              </div>
            </div>

            <!-- Téléchargements simultanés -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.maximum_concurrent_downloads')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.number_of_parallel_download_tasks_1_20') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <input
                  v-model.number="maxConcurrentDownloads"
                  type="number"
                  class="input-premium setting-input-sm"
                  min="1"
                  max="20"
                />
              </div>
            </div>

            <!-- Limite de vitesse globale -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.global_speed_limit')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.total_limit_shared_by_all_downloads_0_unlimited') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <div class="speed-ctrl-group">
                  <div class="speed-input-box">
                    <input
                      v-model.number="globalSpeedKb"
                      type="number"
                      class="input-premium setting-input-md"
                      placeholder="0"
                      min="0"
                    />
                    <span class="speed-unit-tag">{{ $t('ui.kb_s') }}</span>
                  </div>
                  <div class="speed-preset-chips">
                    <button type="button" class="speed-preset-chip" @click="globalSpeedKb = 0">
                      0
                    </button>
                    <button type="button" class="speed-preset-chip" @click="globalSpeedKb = 1024">
                      {{ $t('ui.k_1_mb_s') }}
                    </button>
                    <button type="button" class="speed-preset-chip" @click="globalSpeedKb = 3072">
                      {{ $t('ui.k_3_mb_s') }}
                    </button>
                    <button type="button" class="speed-preset-chip" @click="globalSpeedKb = 5120">
                      {{ $t('ui.k_5_mb_s') }}
                    </button>
                    <button type="button" class="speed-preset-chip" @click="globalSpeedKb = 10240">
                      {{ $t('ui.k_10_mb_s') }}
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- Allocation CPU maximale -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label
                  for="cpu-allocation-slider"
                  class="setting-title-pro"
                  style="display: block; cursor: pointer"
                >
                  {{ $t('ui.maximum_cpu_allocation') }}
                </label>
                <div class="setting-desc-pro">
                  {{ $t('ui.limits_the_share_of_cpu_capacity_used_for_video') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <div class="cpu-ctrl-group">
                  <div class="cpu-slider-row">
                    <input
                      id="cpu-allocation-slider"
                      v-model.number="cpuAllocationPercent"
                      type="range"
                      class="cpu-range-slider"
                      min="40"
                      max="100"
                      step="5"
                      :aria-label="$t('ui.maximum_cpu_allocation')"
                    />
                    <span class="cpu-value-pill">
                      {{ cpuAllocationPercent }}% · {{ estimatedCpuThreads }} /
                      {{ detectedCpuCores }} {{ $t('ui.threads') }}
                    </span>
                  </div>
                  <div class="speed-preset-chips">
                    <button
                      v-for="preset in [40, 60, 80, 100]"
                      :key="preset"
                      type="button"
                      class="speed-preset-chip"
                      :class="{ active: cpuAllocationPercent === preset }"
                      @click="cpuAllocationPercent = preset"
                    >
                      {{ preset }}%
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- Accélération matérielle GPU -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label
                  for="hardware-acceleration-toggle"
                  class="setting-title-pro"
                  style="display: block; cursor: pointer"
                >
                  {{
                    isAndroidRuntime
                      ? $t('ui.gpu_hardware_acceleration_mediacodec')
                      : $t('ui.gpu_hardware_acceleration')
                  }}
                </label>
                <div class="setting-desc-pro">
                  {{
                    isAndroidRuntime
                      ? $t('ui.uses_the_android_hardware_encoder_h264_mediacode')
                      : $t('ui.uses_your_gpu_hardware_encoder_nvenc_vaapi_quick')
                  }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <label class="toggle-switch">
                  <input
                    id="hardware-acceleration-toggle"
                    v-model="hardwareAcceleration"
                    type="checkbox"
                  />
                  <span class="toggle-slider"></span>
                </label>
              </div>
            </div>
          </section>
        </div>

        <!-- Onglet 3 : Paramètres par Source -->
        <div
          v-show="currentTab === 'sources'"
          class="settings-tab-pane"
          :class="{ active: currentTab === 'sources' }"
        >
          <section class="settings-card-pro">
            <div class="settings-card-header-pro">
              <div class="settings-card-icon-pro">
                <svg width="20" height="20" viewBox="0 0 24 24">
                  <polygon points="23 7 16 12 23 17 23 7" />
                  <rect x="1" y="5" width="15" height="14" rx="2" ry="2" />
                </svg>
              </div>
              <div>
                <h2 class="settings-card-title-pro">{{ $t('ui.source_settings') }}</h2>
                <p class="settings-card-sub-pro">
                  {{ $t('ui.individual_settings_for_each_source_voiranime_an') }}
                </p>
              </div>
            </div>

            <!-- Sous-onglets sources -->
            <div class="source-tabs-container">
              <button
                type="button"
                class="source-tab-btn"
                :class="{ active: activeSourceTab === 'voir-anime' }"
                @click="activeSourceTab = 'voir-anime'"
              >
                <span>VoirAnime</span>
                <span class="source-tab-badge">FR</span>
              </button>

              <button
                type="button"
                class="source-tab-btn"
                :class="{ active: activeSourceTab === 'animepahe' }"
                @click="activeSourceTab = 'animepahe'"
              >
                <span>AnimePahe</span>
                <span class="source-tab-badge">VOST</span>
              </button>

              <button
                type="button"
                class="source-tab-btn"
                :class="{ active: activeSourceTab === 'french-manga' }"
                @click="activeSourceTab = 'french-manga'"
              >
                <span>French-Manga</span>
                <span class="source-tab-badge">FR</span>
              </button>

              <button
                type="button"
                class="source-tab-btn"
                :class="{ active: activeSourceTab === 'french-stream' }"
                @click="activeSourceTab = 'french-stream'"
              >
                <span>French-Stream</span>
                <span class="source-tab-badge">FR</span>
              </button>
            </div>

            <!-- VoirAnime -->
            <div v-show="activeSourceTab === 'voir-anime'" style="padding: 10px 0">
              <div class="setting-row-pro">
                <div class="setting-meta-pro">
                  <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                    $t('ui.preferred_video_host')
                  }}</label>
                  <div class="setting-desc-pro">
                    {{ $t('ui.default_video_server_for_playback_or_downloads') }}
                  </div>
                </div>
                <div class="setting-ctrl-pro">
                  <select v-model="voiranimeDefaultServer" class="input-premium setting-select-pro">
                    <option value="auto">{{ $t('ui.auto_default') }}</option>
                    <option value="myTV">myTV (HLS)</option>
                    <option value="stape">Streamtape (Direct MP4)</option>
                    <option value="voe">VOE</option>
                    <option value="fhd1">FHD1</option>
                    <option value="moon">MOON</option>
                  </select>
                </div>
              </div>
            </div>

            <!-- AnimePahe -->
            <div
              v-show="activeSourceTab === 'animepahe'"
              style="padding: 28px 24px; text-align: center; color: var(--muted)"
            >
              <div style="font-weight: 600; color: var(--text); margin-bottom: 6px">
                AnimePahe (Kwik Stream)
              </div>
              <p>
                {{ $t('ui.fast_compact_video_streams_no_additional_setting') }}
              </p>
            </div>

            <!-- French-Manga -->
            <div
              v-show="activeSourceTab === 'french-manga'"
              style="padding: 28px 24px; text-align: center; color: var(--muted)"
            >
              <div style="font-weight: 600; color: var(--text); margin-bottom: 6px">
                French-Manga (Vidzy)
              </div>
              <p>{{ $t('ui.direct_vidzy_streams_with_synchronized_french_su') }}</p>
            </div>

            <!-- French-Stream -->
            <div
              v-show="activeSourceTab === 'french-stream'"
              style="padding: 28px 24px; text-align: center; color: var(--muted)"
            >
              <div style="font-weight: 600; color: var(--text); margin-bottom: 6px">
                French-Stream (fstream.net)
              </div>
              <p>
                {{ $t('ui.movies_tv_series_and_anime_in_vf_vostfr_linked_w') }}
              </p>
            </div>
          </section>
        </div>

        <!-- Onglet 4 : Stockage & Système -->
        <div
          v-show="currentTab === 'storage'"
          class="settings-tab-pane"
          :class="{ active: currentTab === 'storage' }"
        >
          <AndroidStorageSettings />
          <DiagnosticsExport />
          <section class="settings-card-pro">
            <div class="settings-card-header-pro">
              <div class="settings-card-icon-pro">
                <svg width="20" height="20" viewBox="0 0 24 24">
                  <rect x="2" y="2" width="20" height="8" rx="2" ry="2" />
                  <rect x="2" y="14" width="20" height="8" rx="2" ry="2" />
                  <line x1="6" y1="6" x2="6.01" y2="6" />
                  <line x1="6" y1="18" x2="6.01" y2="18" />
                </svg>
              </div>
              <div>
                <h2 class="settings-card-title-pro">{{ $t('ui.system_storage') }}</h2>
                <p class="settings-card-sub-pro">
                  {{ $t('ui.system_tools_and_local_storage_management') }}
                </p>
              </div>
            </div>

            <!-- FFmpeg status -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.ffmpeg_transcoding_tools') }}</div>
                <div class="setting-desc-pro">
                  {{ $t('ui.hls_muxing_audio_video_assembly_and_mp4_packagin') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <span
                  class="status-badge"
                  :class="ffmpegAvailable ? 'badge-ok' : 'badge-err'"
                  style="padding: 5px 12px; font-size: 0.82rem; border-radius: 6px"
                >
                  {{ ffmpegAvailable ? $t('ui.operational') : $t('ui.not_found_muxing_disabled') }}
                </span>
              </div>
            </div>

            <!-- Répertoire de téléchargement -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.download_directory_2') }}</div>
                <div class="setting-desc-pro">
                  {{ $t('ui.absolute_destination_path_on_the_server') }}
                </div>
              </div>
              <div class="setting-ctrl-pro" style="flex: 1; max-width: 380px">
                <input
                  type="text"
                  class="input-premium"
                  readonly
                  :value="storageInfo?.downloadDir || 'Chargement...'"
                  style="
                    width: 100%;
                    opacity: 0.85;
                    font-family: monospace;
                    font-size: 0.82rem;
                    cursor: default;
                  "
                />
              </div>
            </div>

            <!-- Espace disque -->
            <div
              class="setting-row-pro"
              style="flex-direction: column; align-items: stretch; gap: 12px"
            >
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.disk_space') }}</div>
                <div class="setting-desc-pro">
                  {{ $t('ui.total_capacity_and_available_disk_space') }}
                </div>
              </div>
              <div class="storage-card-box">
                <div class="storage-bar-labels">
                  <span class="storage-stat-highlight">
                    {{ tx(storageUsedGb) }} GB / {{ tx(storageTotalGb) }} GB ({{
                      tx(storageInfo?.usedPercent || 0)
                    }}%)
                  </span>
                  <span class="storage-stat-muted">
                    {{ tx(storageFreeGb) }} {{ $t('ui.gb_free') }}
                  </span>
                </div>
                <div class="storage-bar-track">
                  <div
                    class="storage-bar-fill"
                    :style="{
                      width: `${Math.min(100, Math.max(0, storageInfo?.usedPercent || 0))}%`,
                    }"
                  ></div>
                </div>
              </div>
            </div>
          </section>
        </div>

        <!-- Onglet 5 : Réseau & Proxy -->
        <div
          v-show="currentTab === 'proxy'"
          class="settings-tab-pane"
          :class="{ active: currentTab === 'proxy' }"
        >
          <BrowserVerificationSettings :active="currentTab === 'proxy'" />
          <ProxyPoolSettings :active="currentTab === 'proxy'" />
          <section class="settings-card-pro">
            <div class="settings-card-header-pro">
              <div class="settings-card-icon-pro">
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <rect x="16" y="16" width="6" height="6" rx="1" />
                  <rect x="2" y="16" width="6" height="6" rx="1" />
                  <rect x="9" y="2" width="6" height="6" rx="1" />
                  <path d="M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3" />
                  <path d="M12 12V8" />
                </svg>
              </div>
              <div>
                <h2 class="settings-card-title-pro">{{ $t('ui.manual_your_proxy_server') }}</h2>
                <p class="settings-card-sub-pro">
                  {{ $t('ui.route_requests_through_an_http_socks_proxy_to_ge') }}
                </p>
              </div>
            </div>

            <!-- Switch principal -->
            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                  $t('ui.enable_proxy_server')
                }}</label>
                <div class="setting-desc-pro">
                  {{ $t('ui.route_scraping_and_video_resolution_through_the') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <label class="toggle-switch">
                  <input v-model="proxySettings.enabled" type="checkbox" />
                  <span class="toggle-slider"></span>
                </label>
              </div>
            </div>

            <!-- Champs configurables -->
            <div style="display: flex; flex-direction: column">
              <!-- Protocole / Type -->
              <div class="setting-row-pro">
                <div class="setting-meta-pro">
                  <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                    $t('ui.protocol_proxy_type')
                  }}</label>
                  <div class="setting-desc-pro">{{ $t('ui.proxy_server_protocol') }}</div>
                </div>
                <div class="setting-ctrl-pro">
                  <select
                    v-model="proxySettings.proxy_type"
                    class="input-premium setting-select-pro"
                  >
                    <option value="socks5">{{ $t('ui.socks5_recommended_fast') }}</option>
                    <option value="socks5h">
                      {{ $t('ui.socks5h_remote_dns_dns_leak_protection') }}
                    </option>
                    <option value="http">HTTP</option>
                    <option value="https">HTTPS</option>
                    <option value="socks4">SOCKS4</option>
                  </select>
                </div>
              </div>

              <!-- Hôte et Port -->
              <div class="setting-row-pro">
                <div class="setting-meta-pro">
                  <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                    $t('ui.host_port')
                  }}</label>
                  <div class="setting-desc-pro">
                    {{ $t('ui.proxy_ip_address_or_hostname_and_listening_port') }}
                  </div>
                </div>
                <div
                  class="setting-ctrl-pro"
                  style="display: flex; gap: 10px; flex: 1; max-width: 440px"
                >
                  <input
                    v-model="proxySettings.host"
                    type="text"
                    class="input-premium"
                    style="flex: 2; min-width: 0"
                    :placeholder="$t('ui.k_127_0_0_1_or_proxy_example_com')"
                  />
                  <input
                    v-model.number="proxySettings.port"
                    type="number"
                    class="input-premium"
                    style="flex: 1; min-width: 80px; max-width: 110px"
                    placeholder="1080"
                    min="1"
                    max="65535"
                  />
                </div>
              </div>

              <!-- Authentification -->
              <div class="setting-row-pro">
                <div class="setting-meta-pro">
                  <div class="setting-title-pro">{{ $t('ui.authentication_optional') }}</div>
                  <div class="setting-desc-pro">
                    {{ $t('ui.credentials_if_the_proxy_requires_authentication') }}
                  </div>
                </div>
                <div
                  class="setting-ctrl-pro"
                  style="display: flex; gap: 10px; flex: 1; max-width: 440px"
                >
                  <input
                    v-model="proxySettings.username"
                    type="text"
                    class="input-premium"
                    style="flex: 1; min-width: 0"
                    :placeholder="$t('ui.username')"
                    autocomplete="off"
                  />
                  <div
                    style="
                      position: relative;
                      flex: 1;
                      min-width: 0;
                      display: flex;
                      align-items: center;
                    "
                  >
                    <input
                      v-model="proxySettings.password"
                      :type="showProxyPassword ? 'text' : 'password'"
                      class="input-premium"
                      style="width: 100%; padding-right: 36px"
                      :placeholder="$t('ui.password')"
                      autocomplete="new-password"
                    />
                    <button
                      type="button"
                      style="
                        position: absolute;
                        right: 8px;
                        background: none;
                        border: none;
                        color: var(--muted);
                        cursor: pointer;
                        padding: 4px;
                      "
                      @click="showProxyPassword = !showProxyPassword"
                    >
                      <svg
                        width="16"
                        height="16"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="2"
                      >
                        <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                        <circle cx="12" cy="12" r="3" />
                      </svg>
                    </button>
                  </div>
                </div>
              </div>

              <!-- URL Brute Override -->
              <div class="setting-row-pro">
                <div class="setting-meta-pro">
                  <label class="setting-title-pro" style="display: block; cursor: pointer">{{
                    $t('ui.custom_raw_url_override')
                  }}</label>
                  <div class="setting-desc-pro">
                    {{ $t('ui.override_the_automatic_host_port_address_when_pr') }}
                  </div>
                </div>
                <div class="setting-ctrl-pro" style="flex: 1; max-width: 440px">
                  <input
                    v-model="proxySettings.custom_url"
                    type="text"
                    class="input-premium"
                    style="width: 100%; font-family: monospace; font-size: 0.84rem"
                    placeholder="socks5://user:pass@127.0.0.1:1080"
                  />
                </div>
              </div>

              <!-- Live Resolved Proxy Preview Box -->
              <div
                class="setting-row-pro"
                style="
                  background: var(--panel-subtle);
                  border: 1px dashed var(--line);
                  border-radius: 8px;
                  padding: 12px 16px;
                  margin: 8px 24px;
                "
              >
                <div
                  style="
                    font-size: 0.82rem;
                    color: var(--muted);
                    display: flex;
                    align-items: center;
                    gap: 8px;
                  "
                >
                  <svg
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2"
                  >
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="16" x2="12" y2="12" />
                    <line x1="12" y1="8" x2="12.01" y2="8" />
                  </svg>
                  <span>{{ $t('ui.effective_url') }}</span>
                  <code style="color: var(--accent); font-weight: 600; word-break: break-all">
                    {{ tx(effectiveProxyUrl) }}
                  </code>
                </div>
              </div>

              <!-- Tester la connexion -->
              <div class="setting-row-pro" style="border-bottom: none">
                <div class="setting-meta-pro">
                  <div class="setting-title-pro">{{ $t('ui.test_connection') }}</div>
                  <div class="setting-desc-pro">
                    {{ $t('ui.send_a_test_http_request_through_the_proxy') }}
                  </div>
                </div>
                <div
                  class="setting-ctrl-pro"
                  style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap"
                >
                  <button
                    type="button"
                    class="btn btn-outline"
                    :disabled="isTestingProxy"
                    style="display: inline-flex; align-items: center; gap: 8px"
                    @click="testProxyConnection"
                  >
                    <svg
                      width="15"
                      height="15"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="2"
                    >
                      <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
                    </svg>
                    <span>{{
                      isTestingProxy ? $t('ui.testing_connection') : $t('ui.test_proxy')
                    }}</span>
                  </button>
                  <span
                    v-if="proxyTestResult"
                    class="status-badge"
                    :class="proxyTestResult.success ? 'badge-ok' : 'badge-err'"
                    style="padding: 6px 12px; border-radius: 6px; font-size: 0.82rem"
                  >
                    {{ tx(proxyTestResult.message) }}
                  </span>
                </div>
              </div>
            </div>
          </section>
        </div>

        <!-- Onglet 6 : À propos & Communauté -->
        <div
          v-show="currentTab === 'about'"
          class="settings-tab-pane"
          :class="{ active: currentTab === 'about' }"
        >
          <section class="settings-card-pro">
            <div class="settings-card-header-pro about-header-pro">
              <img :src="brandIcon" alt="" class="about-brand-icon" />
              <div>
                <h2 class="settings-card-title-pro">{{ $t('ui.about_animelab') }}</h2>
                <p class="settings-card-sub-pro">
                  {{ $t('ui.cross_platform_application_to_discover_watch_dow') }}
                </p>
              </div>
            </div>

            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.installed_version_2') }}</div>
                <div class="setting-desc-pro">
                  {{ $t('ui.active_version_of_the_engine_and_interface') }}
                </div>
              </div>
              <div class="setting-ctrl-pro">
                <span class="chip">{{ startupStore.snapshot?.currentVersion || '—' }}</span>
              </div>
            </div>

            <div class="setting-row-pro">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.platform') }}</div>
                <div class="setting-desc-pro">{{ $t('ui.current_runtime_environment') }}</div>
              </div>
              <div class="setting-ctrl-pro">
                <span class="chip chip-source">{{ platformLabel }}</span>
              </div>
            </div>

            <div class="setting-row-pro about-links-setting-row">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.community_support') }}</div>
                <div class="setting-desc-pro">
                  {{ $t('ui.join_the_official_animelab_telegram_group_for_su') }}
                </div>
              </div>
              <div class="setting-ctrl-pro about-links-row">
                <a
                  class="btn btn-primary about-link-btn"
                  href="https://t.me/AnimeLabGroup"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <MessageCircle :size="16" aria-hidden="true" />
                  <span>{{ $t('ui.join_the_telegram_group') }}</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
                <a
                  class="btn btn-secondary about-link-btn"
                  href="https://t.me/animelabchannel"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span>{{ $t('ui.telegram_announcements_channel') }}</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
              </div>
            </div>

            <div class="setting-row-pro about-links-setting-row">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.useful_links_license') }}</div>
                <div class="setting-desc-pro">GNU General Public License v3 (GPL-3.0-only)</div>
              </div>
              <div class="setting-ctrl-pro about-links-row">
                <a
                  class="btn btn-secondary btn-sm about-link-btn"
                  href="https://github.com/loeuf237/animelab"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span>GitHub</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
                <a
                  class="btn btn-secondary btn-sm about-link-btn"
                  href="https://github.com/loeuf237/animelab/releases"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span>{{ $t('ui.versions') }}</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
                <a
                  class="btn btn-secondary btn-sm about-link-btn"
                  href="https://github.com/loeuf237/animelab/issues"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span>Issues</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
                <a
                  class="btn btn-secondary btn-sm about-link-btn"
                  href="https://github.com/loeuf237/animelab/discussions"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span>Discussions</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
              </div>
            </div>

            <div class="setting-row-pro about-links-setting-row">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.help') }}</div>
                <div class="setting-desc-pro">{{ $t('ui.help_website_desc') }}</div>
              </div>
              <div class="setting-ctrl-pro about-links-row">
                <a
                  class="btn btn-secondary about-link-btn"
                  href="https://getanimelab.pages.dev"
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="about-help-link"
                >
                  <HelpCircle :size="16" aria-hidden="true" />
                  <span>{{ $t('ui.open_website') }}</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
              </div>
            </div>

            <div class="setting-row-pro about-links-setting-row" style="border-bottom: none">
              <div class="setting-meta-pro">
                <div class="setting-title-pro">{{ $t('ui.support_animelab') }}</div>
                <div class="setting-desc-pro">{{ $t('ui.support_animelab_desc') }}</div>
              </div>
              <div class="setting-ctrl-pro about-links-row">
                <a
                  class="btn about-support-btn about-link-btn"
                  href="https://paypal.me/viny237"
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="about-support-btn"
                >
                  <Heart :size="16" class="about-support-heart" aria-hidden="true" />
                  <span>{{ $t('ui.support_animelab') }}</span>
                  <ExternalLink :size="14" aria-hidden="true" />
                </a>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>

    <!-- Mobile Contextual Save Bar (visible uniquement si modifications en attente) -->
    <Teleport to="body">
      <div
        v-if="isMobileViewport && !showMobileHub && hasUnsavedChanges"
        class="mobile-dirty-save-bar"
      >
        <span class="mobile-dirty-label">{{ $t('ui.unsaved_changes') }}</span>
        <div class="mobile-dirty-actions">
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="isSaving"
            @click="discardUnsavedChanges"
          >
            {{ $t('ui.cancel') }}
          </button>
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="isSaving"
            @click="saveAll"
          >
            {{ isSaving ? $t('ui.saving') : $t('ui.save') }}
          </button>
        </div>
      </div>
    </Teleport>

    <MobileOptionSheet
      v-model:open="langSheetOpen"
      :title="$t('ui.interface_language_2')"
      :model-value="i18nStore.currentLang"
      :options="languageOptions"
      :footer-link="{
        label: $t('ui.contribute_translations'),
        href: i18nStore.contributeUrl,
      }"
      @select="(code) => onLanguageChange(code)"
    />

    <!-- Toast Notification -->
  </div>
</template>

<script setup lang="ts">
import DiagnosticsExport from '@/components/DiagnosticsExport.vue'
import MobileOptionSheet from '@/components/MobileOptionSheet.vue'
import brandIcon from '@/assets/brand-icon.png'
import {
  ChevronRight,
  Download,
  ExternalLink,
  Film,
  Globe,
  HardDrive,
  Heart,
  HelpCircle,
  Info,
  MessageCircle,
  Network,
  Save,
  Search,
  X,
} from 'lucide-vue-next'
import { tx } from '@/utils/locale'
import { themeMode, palette } from '@/stores/appearance'
import ThemePicker from '@/components/ThemePicker.vue'
import AppUpdateSettings from '@/components/AppUpdateSettings.vue'
import { useNotifications } from '@/stores/notifications'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { api } from '@/api/client'
import { useI18nStore } from '@/stores/i18n'
import { useStartupStore } from '@/stores/startup'
import { useLongPressLibraryStore } from '@/stores/longPressLibrary'
import { usePullToRefresh } from '@/utils/pullRefresh'
import ProxyPoolSettings from '@/components/ProxyPoolSettings.vue'
import BrowserVerificationSettings from '@/components/BrowserVerificationSettings.vue'
import AndroidStorageSettings from '@/components/AndroidStorageSettings.vue'
import ExternalPlayerSettings from '@/components/ExternalPlayerSettings.vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

type SettingsTab = 'general' | 'downloads' | 'sources' | 'storage' | 'proxy' | 'about'
const VALID_TABS: readonly SettingsTab[] = [
  'general',
  'downloads',
  'sources',
  'storage',
  'proxy',
  'about',
]

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const i18nStore = useI18nStore()
const startupStore = useStartupStore()
const longPressStore = useLongPressLibraryStore()
usePullToRefresh(async () => {
  await startupStore.initialize()
})

function parseTab(raw: unknown): SettingsTab | null {
  const val = String(raw || '')
  return (VALID_TABS as readonly string[]).includes(val) ? (val as SettingsTab) : null
}

const currentTab = ref<SettingsTab>(parseTab(route.query.tab) || 'general')
const activeMobileTab = computed(() => parseTab(route.query.tab))

const isMobileViewport = ref(
  typeof window !== 'undefined' ? window.matchMedia('(max-width: 768px)').matches : false,
)
let mobileMediaQuery: MediaQueryList | null = null
function onViewportChange(event: MediaQueryListEvent) {
  isMobileViewport.value = event.matches
}

const showMobileHub = computed(() => isMobileViewport.value && activeMobileTab.value === null)
const settingsSearchQuery = ref('')
const langSheetOpen = ref(false)

watch(
  () => route.query.tab,
  (nextTab) => {
    const parsed = parseTab(nextTab)
    if (parsed) currentTab.value = parsed
  },
)

function openMobileSection(tab: SettingsTab) {
  currentTab.value = tab
  settingsSearchQuery.value = ''
  void router.push({ path: '/settings', query: { tab } })
}

const languageOptions = computed(() =>
  i18nStore.languages.map((loc) => ({
    value: loc.code,
    label: loc.nativeName,
    description:
      loc.completion !== undefined && loc.completion < 100
        ? t('ui.translation_coverage', { p0: loc.completion })
        : undefined,
  })),
)

const platformLabel = computed(() => {
  const parts = [startupStore.snapshot?.runtime, startupStore.snapshot?.os].filter(Boolean)
  return parts.length ? parts.join(' · ') : 'web'
})
const isAndroidRuntime = computed(() => startupStore.snapshot?.runtime === 'android')
const activeSourceTab = ref<'voir-anime' | 'animepahe' | 'french-manga' | 'french-stream'>(
  'voir-anime',
)

const uaSelection = ref('Random (Rotator)')
const customUa = ref('')
const plexOrganization = ref(false)

const maxConcurrentDownloads = ref(3)
const globalSpeedKb = ref(0)
const cpuAllocationPercent = ref(80)
const hardwareAcceleration = ref(true)
const voiranimeDefaultServer = ref('auto')
const ffmpegAvailable = ref(true)

const detectedCpuCores = computed(() => {
  const fromServer = startupStore.snapshot?.cpuCores
  if (fromServer && fromServer > 0) return fromServer
  if (typeof navigator !== 'undefined' && navigator.hardwareConcurrency > 0) {
    return navigator.hardwareConcurrency
  }
  return 4
})

const estimatedCpuThreads = computed(() =>
  Math.max(
    1,
    Math.min(
      detectedCpuCores.value,
      Math.floor((detectedCpuCores.value * cpuAllocationPercent.value) / 100 + 0.5),
    ),
  ),
)

const storageInfo = ref<any>(null)

const proxySettings = ref({
  enabled: false,
  proxy_type: 'socks5',
  host: '',
  port: 1080,
  username: '',
  password: '',
  custom_url: '',
})

const showProxyPassword = ref(false)
const isTestingProxy = ref(false)
const proxyTestResult = ref<{ success: boolean; message: string } | null>(null)
const isSaving = ref(false)

const notifications = useNotifications()
function showToast(message: string, tone: 'success' | 'error' | 'info' = 'info') {
  notifications.notify(message, tone)
}

const storageUsedGb = computed(() => {
  if (!storageInfo.value || !storageInfo.value.usedBytes) return '0.0'
  return (storageInfo.value.usedBytes / 1024 ** 3).toFixed(1)
})

const storageTotalGb = computed(() => {
  if (!storageInfo.value || !storageInfo.value.totalBytes) return '0.0'
  return (storageInfo.value.totalBytes / 1024 ** 3).toFixed(1)
})

const storageFreeGb = computed(() => {
  if (!storageInfo.value || !storageInfo.value.freeBytes) return '0.0'
  return (storageInfo.value.freeBytes / 1024 ** 3).toFixed(1)
})

const effectiveProxyUrl = computed(() => {
  if (!proxySettings.value.enabled) return 'Proxy désactivé'
  if (proxySettings.value.custom_url) return proxySettings.value.custom_url
  if (!proxySettings.value.host) return 'Non configuré'

  const type = proxySettings.value.proxy_type || 'socks5'
  const auth = proxySettings.value.username
    ? `${proxySettings.value.username}:${proxySettings.value.password}@`
    : ''
  const port = proxySettings.value.port || 1080
  return `${type}://${auth}${proxySettings.value.host}:${port}`
})

const savedSnapshot = ref('')

function buildEditableSnapshot(): string {
  return JSON.stringify({
    uaSelection: uaSelection.value,
    customUa: customUa.value,
    plexOrganization: plexOrganization.value,
    maxConcurrentDownloads: maxConcurrentDownloads.value,
    globalSpeedKb: globalSpeedKb.value,
    cpuAllocationPercent: cpuAllocationPercent.value,
    hardwareAcceleration: hardwareAcceleration.value,
    voiranimeDefaultServer: voiranimeDefaultServer.value,
    proxy: proxySettings.value,
  })
}

const currentSnapshot = computed(() => buildEditableSnapshot())
const hasUnsavedChanges = computed(
  () => savedSnapshot.value !== '' && currentSnapshot.value !== savedSnapshot.value,
)

function discardUnsavedChanges() {
  if (!savedSnapshot.value) return
  try {
    const prev = JSON.parse(savedSnapshot.value)
    uaSelection.value = prev.uaSelection
    customUa.value = prev.customUa
    plexOrganization.value = prev.plexOrganization
    maxConcurrentDownloads.value = prev.maxConcurrentDownloads
    globalSpeedKb.value = prev.globalSpeedKb
    cpuAllocationPercent.value = prev.cpuAllocationPercent
    hardwareAcceleration.value = prev.hardwareAcceleration
    voiranimeDefaultServer.value = prev.voiranimeDefaultServer
    proxySettings.value = { ...prev.proxy }
  } catch {
    // ignore malformed snapshot
  }
}

const mobileHubSections = computed(() => {
  const modeKey =
    themeMode.value === 'light'
      ? 'ui.theme_light'
      : themeMode.value === 'system'
        ? 'ui.theme_system'
        : 'ui.theme_dark'
  const channelKey =
    (startupStore.snapshot?.preferences.updateChannel || 'beta') === 'stable'
      ? 'ui.stable'
      : 'ui.beta'
  const speedSummary =
    globalSpeedKb.value > 0 ? t('ui.kb_s_2', { p0: globalSpeedKb.value }) : t('ui.unlimited_speed')
  const freeDisk = storageInfo.value?.freeBytes ? `${storageFreeGb.value} ${t('ui.gb_free')}` : ''
  const proxySummary = proxySettings.value.enabled
    ? effectiveProxyUrl.value
    : t('ui.direct_connection')

  return [
    {
      id: 'general' as SettingsTab,
      title: t('ui.general'),
      icon: Globe,
      summary: `${i18nStore.currentMeta.nativeName} · ${t(modeKey)} · ${t(channelKey)}`,
    },
    {
      id: 'downloads' as SettingsTab,
      title: t('ui.downloads'),
      icon: Download,
      summary: `${t('ui.concurrent_tasks_short', { p0: maxConcurrentDownloads.value })} · ${speedSummary}`,
    },
    {
      id: 'sources' as SettingsTab,
      title: 'Sources',
      icon: Film,
      summary: `${voiranimeDefaultServer.value} · VoirAnime · AnimePahe · French-Manga`,
    },
    {
      id: 'storage' as SettingsTab,
      title: t('ui.system_storage'),
      icon: HardDrive,
      summary: [startupStore.snapshot?.downloadDirectory || '', freeDisk]
        .filter(Boolean)
        .join(' · '),
    },
    {
      id: 'proxy' as SettingsTab,
      title: t('ui.proxy_network'),
      icon: Network,
      summary: proxySummary,
    },
    {
      id: 'about' as SettingsTab,
      title: t('ui.about'),
      icon: Info,
      summary: `${startupStore.snapshot?.currentVersion || '0.4.0'} · Telegram · GitHub`,
    },
  ]
})

const filteredSettingHits = computed(() => {
  const q = settingsSearchQuery.value.trim().toLowerCase()
  const entries = [
    {
      id: 'lang',
      tab: 'general' as SettingsTab,
      icon: Globe,
      title: t('ui.interface_language_2'),
      subtitle: `${t('ui.general')} · ${i18nStore.currentMeta.nativeName}`,
    },
    {
      id: 'updates',
      tab: 'general' as SettingsTab,
      icon: Globe,
      title: t('ui.application_and_updates'),
      subtitle: `${t('ui.general')} · ${startupStore.snapshot?.currentVersion || '0.4.0'}`,
    },
    {
      id: 'theme',
      tab: 'general' as SettingsTab,
      icon: Globe,
      title: t('ui.display_theme'),
      subtitle: `${t('ui.general')} · ${t('ui.color_palette')}`,
    },
    {
      id: 'plex',
      tab: 'general' as SettingsTab,
      icon: Globe,
      title: t('ui.plex_jellyfin_organization'),
      subtitle: t('ui.general'),
    },
    {
      id: 'dl_concurrent',
      tab: 'downloads' as SettingsTab,
      icon: Download,
      title: t('ui.maximum_concurrent_downloads'),
      subtitle: `${t('ui.downloads')} · ${t('ui.concurrent_tasks_short', { p0: maxConcurrentDownloads.value })}`,
    },
    {
      id: 'dl_speed',
      tab: 'downloads' as SettingsTab,
      icon: Download,
      title: t('ui.downloads_bandwidth'),
      subtitle: t('ui.downloads'),
    },
    {
      id: 'sources_cfg',
      tab: 'sources' as SettingsTab,
      icon: Film,
      title: t('ui.source_settings'),
      subtitle: 'Sources · VoirAnime / French-Manga / AnimePahe',
    },
    {
      id: 'storage_dir',
      tab: 'storage' as SettingsTab,
      icon: HardDrive,
      title: t('ui.download_directory_2'),
      subtitle: t('ui.system_storage'),
    },
    {
      id: 'storage_ffmpeg',
      tab: 'storage' as SettingsTab,
      icon: HardDrive,
      title: t('ui.ffmpeg_transcoding_tools'),
      subtitle: t('ui.system_storage'),
    },
    {
      id: 'proxy_cfg',
      tab: 'proxy' as SettingsTab,
      icon: Network,
      title: t('ui.manual_your_proxy_server'),
      subtitle: t('ui.proxy_network'),
    },
    {
      id: 'about_links',
      tab: 'about' as SettingsTab,
      icon: Info,
      title: t('ui.about_animelab'),
      subtitle: `${t('ui.about')} · Telegram / GitHub / GPL-3.0`,
    },
  ]
  if (!q) return entries
  return entries.filter((item) => `${item.title} ${item.subtitle}`.toLowerCase().includes(q))
})

async function onThemeChange() {
  try {
    await api.saveAppPreferences({ theme: themeMode.value, palette: palette.value })
  } catch {
    showToast('Apparence enregistrée uniquement dans ce navigateur.', 'info')
  }
}

async function onLanguageChange(lang: string) {
  await i18nStore.changeLanguage(lang)
  showToast(i18nStore.t('ui.language_updated'))
}

async function loadSettings() {
  try {
    const dl = await api.getDownloadSettings()
    if (dl) {
      maxConcurrentDownloads.value = dl.maxConcurrentDownloads || 3
      globalSpeedKb.value = dl.globalSpeedLimit ? Math.round(dl.globalSpeedLimit / 1024) : 0
      plexOrganization.value = Boolean(dl.plexOrganization)
      voiranimeDefaultServer.value = dl.voiranimeDefaultServer || 'auto'
      ffmpegAvailable.value = dl.ffmpegAvailable !== false

      const ua = dl.selectedUserAgent || 'Random (Rotator)'
      const standard = ['Random (Rotator)', 'Chrome', 'Firefox', 'Safari', 'Edge']
      if (standard.includes(ua)) {
        uaSelection.value = ua
      } else {
        uaSelection.value = 'Custom'
        customUa.value = ua
      }
    }
  } catch (e) {
    console.debug('Failed to load dl settings:', e)
  }

  try {
    const startup = startupStore.snapshot || (await api.getStartup())
    if (startup) {
      if (!startupStore.snapshot) startupStore.snapshot = startup
      const savedCpu = startup.preferences?.cpuAllocationPercent
      if (typeof savedCpu === 'number' && Number.isFinite(savedCpu)) {
        cpuAllocationPercent.value = Math.max(40, Math.min(100, Math.round(savedCpu)))
      }
      hardwareAcceleration.value = startup.preferences?.hardwareAcceleration !== false
    }
  } catch (e) {
    console.debug('Failed to load startup cpu preferences:', e)
  }

  try {
    const px = await api.getProxySettings()
    if (px) {
      proxySettings.value = {
        enabled: Boolean(px.enabled),
        proxy_type: px.proxy_type || px.proxyType || 'socks5',
        host: px.host || '',
        port: px.port || 1080,
        username: px.username || '',
        password: px.password || '',
        custom_url: px.custom_url || px.customUrl || '',
      }
    }
  } catch (e) {
    console.debug('Failed to load proxy settings:', e)
  }

  try {
    const st = await api.getStorageInfo()
    if (st) {
      storageInfo.value = st
    }
  } catch (e) {
    console.debug('Failed to load storage info:', e)
  }

  savedSnapshot.value = buildEditableSnapshot()
}

async function testProxyConnection() {
  isTestingProxy.value = true
  proxyTestResult.value = null

  try {
    const res = await api.testProxy(undefined, proxySettings.value)
    if (res.success) {
      proxyTestResult.value = {
        success: true,
        message: `Connexion réussie (${res.latencyMs || 0}ms - IP: ${res.ip || 'OK'})`,
      }
    } else {
      proxyTestResult.value = {
        success: false,
        message: `Échec : ${res.error || 'Connexion impossible'}`,
      }
    }
  } catch (e: any) {
    proxyTestResult.value = {
      success: false,
      message: `Erreur : ${e.message || 'Serveur injoignable'}`,
    }
  } finally {
    isTestingProxy.value = false
  }
}

async function saveAll() {
  isSaving.value = true
  try {
    const finalUa = uaSelection.value === 'Custom' ? customUa.value.trim() : uaSelection.value
    const globalBytes = globalSpeedKb.value > 0 ? globalSpeedKb.value * 1024 : 0

    await api.saveDownloadSettings({
      maxConcurrentDownloads: maxConcurrentDownloads.value,
      globalSpeedLimit: globalBytes,
      plexOrganization: plexOrganization.value,
      selectedUserAgent: finalUa,
      voiranimeDefaultServer: voiranimeDefaultServer.value,
    })

    await startupStore.save({
      cpuAllocationPercent: cpuAllocationPercent.value,
      hardwareAcceleration: hardwareAcceleration.value,
    })

    await api.saveProxySettings(proxySettings.value)

    savedSnapshot.value = buildEditableSnapshot()
    showToast('Tous les paramètres ont été enregistrés avec succès !', 'success')
  } catch (e: any) {
    showToast(e.message || 'Erreur lors de la sauvegarde.', 'error')
  } finally {
    isSaving.value = false
  }
}

onMounted(() => {
  if (typeof window !== 'undefined') {
    mobileMediaQuery = window.matchMedia('(max-width: 768px)')
    isMobileViewport.value = mobileMediaQuery.matches
    mobileMediaQuery.addEventListener('change', onViewportChange)
  }
  loadSettings()
})

onUnmounted(() => {
  mobileMediaQuery?.removeEventListener('change', onViewportChange)
})
</script>

<style scoped>
.settings-dashboard-pro {
  padding: 24px 20px;
}
.settings-header-pro {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}
.setting-row-lang-mobile {
  display: none;
}
@media (max-width: 768px) {
  .settings-dashboard-pro {
    padding: 0;
    gap: 8px;
  }
  .settings-dashboard-pro.has-mobile-dirty-bar {
    padding-bottom: 72px;
  }
  .settings-header-pro,
  .settings-card-header-pro,
  .settings-nav-tabs,
  .setting-row-lang-desktop {
    display: none;
  }
  .setting-row-lang-mobile {
    width: 100%;
    min-height: 58px;
    padding: 12px 4px;
    border: 0;
    border-bottom: 1px solid var(--line);
    background: transparent;
    color: var(--text);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    text-align: left;
    cursor: pointer;
  }
  .setting-row-lang-mobile-meta {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }
  .settings-panes-col :deep(.settings-card-pro) {
    background: transparent;
    border: 0;
    border-radius: 0;
    box-shadow: none;
  }
  .settings-panes-col :deep(.setting-row-pro) {
    padding: 14px 4px;
    background: transparent;
  }
  .settings-mobile-hub {
    display: flex;
    flex-direction: column;
    margin: -6px -12px 0;
  }
  .m3-hub-search-wrap {
    margin: 10px 14px 6px;
    padding: 0 12px;
    height: 44px;
    border-radius: 999px;
    border: 1px solid var(--line-strong);
    background: var(--panel);
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .m3-hub-search-icon {
    color: var(--muted);
    flex-shrink: 0;
  }
  .m3-hub-search-input {
    flex: 1;
    min-width: 0;
    border: 0;
    background: transparent;
    color: var(--text);
    font-size: 14.5px;
    outline: none;
  }
  .m3-hub-search-clear {
    width: 30px;
    height: 30px;
    min-width: 30px;
    min-height: 30px;
  }
  .m3-hub-section-label {
    margin: 0;
    padding: 12px 18px 6px;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--accent);
  }
  .m3-hub-empty {
    padding: 28px 18px;
    text-align: center;
    font-size: 14px;
    color: var(--muted);
  }
  .m3-hub-list,
  .m3-hub-results {
    display: flex;
    flex-direction: column;
  }
  .m3-hub-row {
    width: 100%;
    min-height: 64px;
    padding: 14px 16px;
    border: 0;
    background: transparent;
    color: var(--text);
    display: flex;
    align-items: center;
    gap: 16px;
    text-align: left;
    cursor: pointer;
    transition: background var(--transition);
  }
  .m3-hub-row:hover {
    background: var(--panel-subtle);
  }
  .m3-hub-row-icon {
    width: 24px;
    height: 24px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--muted);
    flex-shrink: 0;
  }
  .m3-hub-row-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
    flex: 1;
    min-width: 0;
  }
  .m3-hub-row-title {
    font-size: 15.5px;
    font-weight: 600;
    color: var(--text);
    line-height: 1.25;
  }
  .m3-hub-row-sub {
    font-size: 13px;
    color: var(--muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .m3-hub-chevron {
    color: var(--faint);
    flex-shrink: 0;
  }
  .source-tabs-container {
    flex-wrap: wrap;
    padding: 12px;
    gap: 6px;
  }
  .source-tab-btn {
    flex: 1 1 auto;
    justify-content: center;
    min-height: 44px;
    padding: 6px 10px;
  }
  .source-tab-btn svg {
    flex-shrink: 0;
  }
  .toast-notification {
    bottom: calc(80px + env(safe-area-inset-bottom, 0px));
    left: 12px;
    right: 12px;
  }
}
.settings-tab-pane.active {
  display: block !important;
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

.badge-ok {
  background: rgba(16, 185, 129, 0.2);
  color: #34d399;
  border: 1px solid rgba(16, 185, 129, 0.3);
}

.badge-err {
  background: rgba(239, 68, 68, 0.2);
  color: #f87171;
  border: 1px solid rgba(239, 68, 68, 0.3);
}

.about-brand-icon {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  flex-shrink: 0;
}

.setting-row-pro.about-links-setting-row {
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 16px 24px;
}

.about-links-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-start;
  align-items: center;
  align-content: flex-start;
  flex: 1 1 280px;
  min-width: 0;
  max-width: 100%;
  gap: 10px;
}

.about-link-btn {
  text-decoration: none;
  white-space: nowrap;
  max-width: 100%;
  min-height: 40px;
}

@media (max-width: 820px) {
  .setting-row-pro.about-links-setting-row {
    flex-direction: column;
    align-items: stretch;
    gap: 12px;
  }

  .about-links-row {
    flex: 0 0 auto;
    width: 100%;
  }
}

@media (max-width: 480px) {
  .about-link-btn {
    white-space: normal;
  }
}

.cpu-ctrl-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
  max-width: 340px;
}

.cpu-slider-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.cpu-range-slider {
  flex: 1 1 auto;
  min-width: 140px;
  min-height: 44px;
  accent-color: var(--accent);
  cursor: pointer;
}

.cpu-value-pill {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--on-accent-container);
  background: var(--accent-container);
  border: 1px solid rgba(var(--accent-rgb), 0.25);
  border-radius: var(--radius-sm);
  padding: 5px 10px;
  white-space: nowrap;
}

.speed-preset-chip.active {
  color: var(--on-accent-container);
  background: var(--accent-container);
  border-color: var(--accent);
}

.setting-row-pro.setting-row-theme-picker {
  flex-direction: column;
  align-items: stretch;
  gap: 14px;
}

.setting-row-pro.setting-row-theme-picker .setting-ctrl-pro {
  width: 100%;
  max-width: 100%;
}
</style>

<style>
.mobile-dirty-save-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: calc(var(--mobile-nav-height) + env(safe-area-inset-bottom, 0px));
  z-index: 95;
  padding: 10px 14px;
  background: var(--panel-strong);
  border-top: 1px solid var(--line-strong);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  box-shadow: 0 -6px 20px rgba(0, 0, 0, 0.28);
}

.mobile-dirty-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.mobile-dirty-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
</style>
