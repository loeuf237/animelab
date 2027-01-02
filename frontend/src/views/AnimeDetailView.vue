<template>
  <div class="tachiyomi-container">
    <!-- Top Action Bar -->
    <header class="tachiyomi-topbar">
      <div class="tachiyomi-topbar-left">
        <button
          type="button"
          class="tachiyomi-back-btn"
          :aria-label="$t('ui.back_to_results')"
          :title="$t('ui.back_to_results')"
          @click="returnToResults"
        >
          <svg viewBox="0 0 24 24">
            <path
              d="m15 18-6-6 6-6"
              fill="none"
              stroke="currentColor"
              stroke-width="2.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
        <h1 class="tachiyomi-topbar-title">{{ tx(animeTitle) }}</h1>
      </div>

      <div class="tachiyomi-topbar-actions" v-if="detail">
        <!-- Bouton & Menu Téléchargement Massif -->
        <div ref="batchMenuWrapRef" class="tachiyomi-menu-wrap">
          <button
            type="button"
            class="tachiyomi-bar-btn"
            :title="$t('ui.bulk_download')"
            :aria-label="$t('ui.bulk_download')"
            :aria-expanded="isBatchMenuOpen"
            aria-haspopup="menu"
            data-testid="detail-batch-btn"
            @click="toggleBatchMenu"
          >
            <svg viewBox="0 0 24 24">
              <path
                d="M12 3v11m-4-4 4 4 4-4M5 20h14"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>

          <!-- Menu Déroulant Téléchargement Massif -->
          <div
            v-if="isBatchMenuOpen"
            class="tachiyomi-popup-menu"
            role="menu"
            data-testid="detail-batch-menu"
            style="display: block"
          >
            <button type="button" class="tachiyomi-menu-item" @click="triggerBatchPreset('next-1')">
              <span>{{ $t('ui.next_episode') }}</span>
              <small style="color: var(--muted)">{{ $t('ui.k_1_ep') }}</small>
            </button>
            <button type="button" class="tachiyomi-menu-item" @click="triggerBatchPreset('next-5')">
              <span>{{ $t('ui.next_5_episodes') }}</span>
              <small style="color: var(--muted)">{{ $t('ui.k_5_ep') }}</small>
            </button>
            <button
              type="button"
              class="tachiyomi-menu-item"
              @click="triggerBatchPreset('next-10')"
            >
              <span>{{ $t('ui.next_10_episodes') }}</span>
              <small style="color: var(--muted)">{{ $t('ui.k_10_ep') }}</small>
            </button>
            <button
              type="button"
              class="tachiyomi-menu-item"
              @click="triggerBatchPreset('next-25')"
            >
              <span>{{ $t('ui.next_25_episodes') }}</span>
              <small style="color: var(--muted)">{{ $t('ui.k_25_ep') }}</small>
            </button>
            <div class="tachiyomi-menu-divider"></div>
            <button
              type="button"
              class="tachiyomi-menu-item"
              @click="triggerBatchPreset('unwatched')"
            >
              <span>{{ $t('ui.unwatched') }}</span>
            </button>
            <button
              type="button"
              class="tachiyomi-menu-item"
              @click="triggerBatchPreset('not-downloaded')"
            >
              <span>{{ $t('ui.not_downloaded') }}</span>
            </button>
            <button type="button" class="tachiyomi-menu-item" @click="triggerBatchPreset('all')">
              <span>{{ $t('ui.all_episodes') }}</span>
            </button>
          </div>
        </div>

        <!-- Bouton Filtre / Trier / Affichage (style Anikku) -->
        <button
          type="button"
          class="tachiyomi-bar-btn"
          :class="{ active: hasActiveEpisodeFilters }"
          :title="$t('ui.filter')"
          :aria-label="$t('ui.filter')"
          data-testid="detail-filter-sheet-btn"
          @click="isFilterSheetOpen = true"
        >
          <ListFilter :size="19" aria-hidden="true" />
        </button>

        <!-- Overflow Button & Menu -->
        <div ref="overflowMenuWrapRef" class="tachiyomi-menu-wrap">
          <button
            type="button"
            class="tachiyomi-bar-btn"
            :title="$t('ui.more_options')"
            :aria-label="$t('ui.more_options')"
            :aria-expanded="isOverflowMenuOpen"
            aria-haspopup="menu"
            data-testid="detail-overflow-btn"
            @click="toggleOverflowMenu"
          >
            <svg viewBox="0 0 24 24">
              <circle cx="12" cy="6" r="1.8" fill="currentColor" />
              <circle cx="12" cy="12" r="1.8" fill="currentColor" />
              <circle cx="12" cy="18" r="1.8" fill="currentColor" />
            </svg>
          </button>

          <!-- Menu Déroulant Overflow -->
          <div
            v-if="isOverflowMenuOpen"
            class="tachiyomi-popup-menu"
            role="menu"
            data-testid="detail-overflow-menu"
            style="display: block; right: 0"
          >
            <button
              type="button"
              class="tachiyomi-menu-item"
              :disabled="Boolean(animeStore.isDetailRefreshing)"
              @click="refreshDetail"
            >
              <span>{{ $t('ui.refresh_details') }}</span>
            </button>
            <button type="button" class="tachiyomi-menu-item" @click="markAll(true)">
              <span>{{ $t('ui.mark_all_as_watched') }}</span>
            </button>
            <button type="button" class="tachiyomi-menu-item" @click="markAll(false)">
              <span>{{ $t('ui.mark_all_as_unwatched') }}</span>
            </button>
            <div class="tachiyomi-menu-divider"></div>
            <button
              type="button"
              class="tachiyomi-menu-item"
              data-testid="detail-overflow-identify-btn"
              @click="openLocalMetadataModal"
            >
              <span>{{ $t('ui.local_meta_identify_action') }}</span>
            </button>
            <button
              v-if="detail.isFavorite || detail.source === 'local'"
              type="button"
              class="tachiyomi-menu-item"
              data-testid="detail-overflow-cover-btn"
              @click="openCustomCoverModal"
            >
              <span>{{ $t('ui.custom_cover_action') }}</span>
            </button>
            <button
              v-if="detail.source !== 'local' && detail.anime.url && verification.canOpenWebView"
              type="button"
              class="tachiyomi-menu-item"
              @click="openSourceInWebView"
            >
              <span>{{ $t('ui.open_source_website') }}</span>
            </button>
            <a
              v-else-if="detail.source !== 'local' && detail.anime.url"
              :href="detail.anime.url"
              target="_blank"
              rel="noopener noreferrer"
              class="tachiyomi-menu-item"
              style="text-decoration: none"
            >
              <span>{{ $t('ui.open_source_website') }}</span>
            </a>
          </div>
        </div>
      </div>
    </header>

    <VerificationPrompt :challenges="animeStore.detailChallenges" />
    <!-- Loading -->
    <div v-if="animeStore.isDetailLoading" class="loading-state">
      <div class="spinner"></div>
      <p>{{ $t('ui.loading_anime_details') }}</p>
    </div>

    <!-- Error -->
    <div v-else-if="animeStore.error" class="error-state">
      <h3>{{ $t('ui.unable_to_load_this_anime') }}</h3>
      <p>{{ tx(animeStore.error) }}</p>
      <button class="btn btn-primary" style="margin-top: 14px" @click="fetchDetail">
        {{ $t('ui.retry') }}
      </button>
    </div>

    <!-- Detail Content -->
    <div v-else-if="detail" class="anikku-detail-root">
      <!-- Immersive Anikku Full-Bleed Hero + Actions -->
      <section class="anikku-hero-bleed fade-in" :style="{ '--hero-bg-img': heroBgImg }">
        <div class="anikku-hero-row">
          <div class="anikku-cover-wrap">
            <img
              v-if="coverSrc && !coverBroken"
              class="anikku-cover"
              :src="coverSrc"
              :alt="tx(detail.anime.title)"
              @error="onCoverError"
            />
            <GenericCoverArtwork v-else :title="detail.anime.title" class="anikku-cover" />
            <button
              v-if="detail.isFavorite || detail.source === 'local'"
              type="button"
              class="anikku-cover-edit-btn"
              :title="$t('ui.custom_cover_action')"
              :aria-label="$t('ui.custom_cover_action')"
              data-testid="detail-edit-cover-btn"
              @click.stop="openCustomCoverModal"
            >
              <ImagePlus :size="14" aria-hidden="true" />
            </button>
          </div>

          <div class="anikku-meta">
            <h1 class="anikku-main-title">{{ tx(detail.anime.title) }}</h1>
            <div
              v-if="
                detail.source === 'local' &&
                detail.anime.originalTitle &&
                detail.anime.originalTitle !== detail.anime.title
              "
              class="anikku-meta-line"
            >
              <Folder :size="14" class="anikku-meta-icon" aria-hidden="true" />
              <span>{{ tx(detail.anime.originalTitle) }}</span>
            </div>
            <div class="anikku-meta-line">
              <Building2 :size="14" class="anikku-meta-icon" aria-hidden="true" />
              <span>{{
                detail.anime.studio || detail.anime.type
                  ? tx(detail.anime.studio || detail.anime.type)
                  : $t('ui.unknown_author')
              }}</span>
            </div>
            <div class="anikku-meta-line">
              <Clock :size="14" class="anikku-meta-icon" aria-hidden="true" />
              <span
                >{{ tx(detail.anime.status || nativeStatus) }} •
                {{ tx(detail.sourceName || detail.source) }}</span
              >
            </div>
            <div v-if="detail.anime.version" class="anikku-meta-line">
              <Languages :size="14" class="anikku-meta-icon" aria-hidden="true" />
              <span>{{ tx(detail.anime.version) }}</span>
            </div>
            <div
              v-if="detail.fromCache || animeStore.isOfflineSnapshot"
              class="anikku-meta-line tachiyomi-cache-line"
            >
              <HardDrive :size="13" class="anikku-meta-icon" aria-hidden="true" />
              <span>
                {{
                  animeStore.isOfflineSnapshot
                    ? $t('ui.offline_saved_locally')
                    : $t('ui.saved_locally')
                }}<template v-if="formattedCachedAt"> · {{ formattedCachedAt }}</template>
              </span>
            </div>
          </div>
        </div>

        <!-- 4 Borderless Anikku Quick Actions -->
        <div class="anikku-actions-strip">
          <button
            type="button"
            class="anikku-action-btn"
            :class="{ active: detail.isFavorite }"
            @click="toggleFav"
          >
            <svg
              viewBox="0 0 24 24"
              :fill="detail.isFavorite ? 'currentColor' : 'none'"
              stroke="currentColor"
              stroke-width="2"
            >
              <path
                d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"
              />
            </svg>
            <span>{{ detail.isFavorite ? $t('ui.in_library') : $t('ui.add') }}</span>
          </button>

          <div class="anikku-action-btn anikku-action-static">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path
                d="M5 22h14M5 2h14M17 22v-4.172a2 2 0 0 0-.586-1.414L12 12l-4.414 4.414A2 2 0 0 0 7 17.828V22M7 2v4.172a2 2 0 0 0 .586 1.414L12 12l4.414-4.414A2 2 0 0 0 17 6.172V2"
              />
            </svg>
            <span>{{ tx(detail.anime.episodes.length) }} {{ $t('ui.ep') }}</span>
          </div>

          <template v-if="detail.source !== 'local'">
            <button
              v-if="detail.isFavorite"
              type="button"
              class="anikku-action-btn"
              :class="{ active: detail.autoDownload }"
              data-testid="detail-auto-dl-btn"
              @click="toggleAutoDl"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="7 10 12 15 17 10" />
                <line x1="12" y1="15" x2="12" y2="3" />
              </svg>
              <span>{{ detail.autoDownload ? $t('ui.auto_dl_on') : $t('ui.auto_dl_off') }}</span>
            </button>

            <button
              v-else-if="detail.anime.url && verification.canOpenWebView"
              type="button"
              class="anikku-action-btn"
              :disabled="verification.busy || !!verification.job"
              @click="verification.openWebView(detail.anime.url)"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
                <polyline points="15 3 21 3 21 9" />
                <line x1="10" y1="14" x2="21" y2="3" />
              </svg>
              <span>{{ $t('ui.web_source') }}</span>
            </button>
            <a
              v-else
              :href="detail.anime.url"
              target="_blank"
              rel="noopener noreferrer"
              class="anikku-action-btn"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
                <polyline points="15 3 21 3 21 9" />
                <line x1="10" y1="14" x2="21" y2="3" />
              </svg>
              <span>{{ $t('ui.web_source') }}</span>
            </a>
          </template>

          <button
            v-if="detail.source === 'local'"
            type="button"
            class="anikku-action-btn"
            data-testid="detail-identify-local-btn"
            @click="openLocalMetadataModal"
          >
            <Sparkles :size="20" aria-hidden="true" />
            <span>{{ $t('ui.local_meta_identify_short') }}</span>
          </button>
          <button
            v-else-if="detail.anime.url && verification.canOpenWebView"
            type="button"
            class="anikku-action-btn"
            :disabled="verification.busy || !!verification.job"
            @click="verification.openWebView(detail.anime.url)"
          >
            <Globe :size="20" aria-hidden="true" />
            <span>WebView</span>
          </button>
          <a
            v-else
            :href="detail.anime.url"
            target="_blank"
            rel="noopener noreferrer"
            class="anikku-action-btn"
          >
            <Globe :size="20" aria-hidden="true" />
            <span>{{ $t('ui.web_source') }}</span>
          </a>
        </div>
      </section>

      <!-- Synopsis with Anikku fade + centered chevron -->
      <section v-if="detail.anime.synopsis" class="anikku-synopsis-section">
        <div
          class="anikku-synopsis-wrap"
          :class="{ expanded: isSynopsisExpanded }"
          @click="isSynopsisExpanded = !isSynopsisExpanded"
        >
          <p class="anikku-synopsis-text">{{ tx(detail.anime.synopsis) }}</p>
          <button
            type="button"
            class="anikku-synopsis-toggle"
            :aria-expanded="isSynopsisExpanded"
            :aria-label="isSynopsisExpanded ? $t('ui.less') : $t('ui.more')"
          >
            <ChevronDown :size="18" :class="{ rotated: isSynopsisExpanded }" aria-hidden="true" />
          </button>
        </div>
      </section>

      <!-- Genres -->
      <section
        v-if="detail.anime.genres && detail.anime.genres.length"
        class="anikku-genres-section"
      >
        <div class="tachiyomi-tags">
          <span v-for="g in detail.anime.genres" :key="g" class="tachiyomi-tag">
            {{ tx(g) }}
          </span>
        </div>
      </section>

      <!-- Suggestions (Anikku related anime) -->
      <section
        v-if="detail.anime.relatedAnime && detail.anime.relatedAnime.length"
        class="section detail-related-section"
        data-testid="detail-suggestions-section"
      >
        <div class="detail-related-header">
          <h2 class="section-title" style="margin: 0">{{ $t('ui.suggestions') }}</h2>
          <button
            type="button"
            class="tachiyomi-bar-btn"
            :aria-label="$t('ui.view_recommendations')"
            @click="isRecsModalOpen = true"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M5 12h14m-6-6 6 6-6 6" />
            </svg>
          </button>
        </div>
        <div class="detail-related-carousel">
          <router-link
            v-for="rel in detail.anime.relatedAnime.slice(0, 12)"
            :key="`${rel.source}:${rel.url}`"
            :to="{ path: '/anime', query: { url: rel.url, source: rel.source || detail.source } }"
            class="detail-related-card"
          >
            <div
              class="detail-related-cover"
              :class="{ 'is-in-library': isRelatedInLibrary(rel.url) }"
            >
              <img
                v-if="rel.imageUrl"
                :src="resolveImageUrl(rel.imageUrl)"
                :alt="tx(rel.title)"
                loading="lazy"
              />
              <div v-else class="detail-related-fallback">
                {{ (rel.title || 'A').slice(0, 2).toUpperCase() }}
              </div>
              <span v-if="isRelatedInLibrary(rel.url)" class="detail-related-lib-badge">
                {{ $t('ui.in_library') }}
              </span>
            </div>
            <span class="detail-related-title" :title="tx(rel.title)">{{ tx(rel.title) }}</span>
          </router-link>
        </div>
        <button
          type="button"
          class="btn btn-secondary detail-recs-btn"
          @click="isRecsModalOpen = true"
        >
          <span>{{ $t('ui.view_recommendations') }}</span>
          <span aria-hidden="true">→</span>
        </button>
      </section>

      <!-- Saisons liées (Anikku seasons) -->
      <section
        v-if="detail.anime.relatedSeasons && detail.anime.relatedSeasons.length"
        class="section detail-related-section"
        data-testid="detail-seasons-section"
      >
        <div class="detail-related-header">
          <h2 class="section-title" style="margin: 0">
            {{ $t('ui.seasons_count', { p0: detail.anime.relatedSeasons.length }) }}
          </h2>
        </div>
        <div class="detail-seasons-carousel">
          <router-link
            v-for="season in detail.anime.relatedSeasons"
            :key="`${season.source}:${season.url}`"
            :to="{
              path: '/anime',
              query: { url: season.url, source: season.source || detail.source },
            }"
            class="detail-season-card"
            :class="{ active: season.url === detail.anime.url }"
          >
            <img
              v-if="season.imageUrl"
              :src="resolveImageUrl(season.imageUrl)"
              :alt="tx(season.title)"
              loading="lazy"
            />
            <div class="detail-season-scrim">
              <span v-if="season.episodeInfo" class="detail-season-pill">{{
                tx(season.episodeInfo)
              }}</span>
              <strong class="detail-season-title">{{ tx(season.title) }}</strong>
            </div>
          </router-link>
        </div>
      </section>

      <!-- Modale toutes les recommandations -->
      <Teleport to="body">
        <div
          v-if="isRecsModalOpen && detail.anime.relatedAnime?.length"
          class="dialog-overlay detail-recs-overlay"
          role="dialog"
          aria-modal="true"
          :aria-label="$t('ui.suggestions')"
          @click.self="isRecsModalOpen = false"
        >
          <div
            class="detail-recs-sheet"
            :style="
              recsDragOffset > 0 ? { transform: `translateY(${recsDragOffset}px)` } : undefined
            "
            @touchstart.passive="onRecsTouchStart"
            @touchmove.passive="onRecsTouchMove"
            @touchend="onRecsTouchEnd"
            @touchcancel="recsDragOffset = 0"
          >
            <header class="detail-recs-sheet-header">
              <h3>{{ $t('ui.suggestions') }} — {{ tx(detail.anime.title) }}</h3>
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                @click="isRecsModalOpen = false"
              >
                {{ $t('ui.close') }}
              </button>
            </header>
            <div class="detail-recs-grid">
              <router-link
                v-for="rel in detail.anime.relatedAnime"
                :key="`${rel.source}:${rel.url}`"
                :to="{
                  path: '/anime',
                  query: { url: rel.url, source: rel.source || detail.source },
                }"
                class="detail-related-card detail-related-card-grid"
                @click="isRecsModalOpen = false"
              >
                <div class="detail-related-cover">
                  <img
                    v-if="rel.imageUrl"
                    :src="resolveImageUrl(rel.imageUrl)"
                    :alt="tx(rel.title)"
                    loading="lazy"
                  />
                  <div v-else class="detail-related-fallback">
                    {{ (rel.title || 'A').slice(0, 2).toUpperCase() }}
                  </div>
                </div>
                <span class="detail-related-title" :title="tx(rel.title)">{{ tx(rel.title) }}</span>
              </router-link>
            </div>
          </div>
        </div>
      </Teleport>

      <!-- Section Épisodes (Anikku Style + Compact Batch Bar) -->
      <section class="section anikku-episodes-section">
        <div class="anikku-ep-section-head">
          <h2 class="anikku-ep-count">
            {{ tx(filteredEpisodes.length) }}
            <template v-if="filteredEpisodes.length !== detail.anime.episodes.length">
              / {{ tx(detail.anime.episodes.length) }}
            </template>
            {{ $t('ui.episodes_2') }}
            <small class="anikku-ep-watched-meta">
              ({{ tx(watchedCount) }} {{ $t('ui.watched') }})
            </small>
          </h2>

          <div class="anikku-ep-head-actions">
            <button
              type="button"
              class="anikku-mini-icon-btn"
              :class="{ active: epSearchOpen || Boolean(epFilter) }"
              :title="$t('ui.filter_episodes_by_number_or_title')"
              :aria-label="$t('ui.filter_episodes_by_number_or_title')"
              @click="epSearchOpen = !epSearchOpen"
            >
              <Search :size="16" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="anikku-mini-icon-btn"
              :class="{ active: hasActiveEpisodeFilters }"
              :title="$t('ui.filter')"
              :aria-label="$t('ui.filter')"
              @click="isFilterSheetOpen = true"
            >
              <ListFilter :size="16" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div v-if="epSearchOpen || epFilter" class="anikku-ep-search-row">
          <input
            v-model="epFilter"
            type="search"
            :placeholder="$t('ui.filter_by_number_or_title')"
            :aria-label="$t('ui.filter_episodes_by_number_or_title')"
            class="input-premium anikku-ep-search-input"
          />
        </div>

        <!-- Compact Batch / Format / Subtitles Bar -->
        <div class="batch-toolbar compact-batch-toolbar">
          <div class="compact-batch-controls">
            <select
              v-if="episodeVersions.length"
              v-model="versionFilter"
              class="input-premium compact-select"
              :aria-label="$t('ui.episode_version')"
            >
              <option value="">{{ $t('ui.all_versions') }}</option>
              <option v-for="version in episodeVersions" :key="version" :value="version">
                {{ tx(version) }}
              </option>
            </select>

            <div class="compact-profile-slot">
              <OutputProfilePicker v-model="outputProfile" />
            </div>

            <select
              v-model="batchQuality"
              :aria-label="$t('ui.requested_quality')"
              class="input-premium compact-select compact-quality-select"
            >
              <option value="auto">{{ $t('ui.quality_auto') }}</option>
              <option value="1080p">1080p</option>
              <option value="720p">720p</option>
              <option value="480p">480p</option>
            </select>

            <label
              class="subtitle-cb-label compact-sub-toggle"
              :class="{ active: batchSubtitles }"
              :title="$t('ui.subtitles_2')"
            >
              <input type="checkbox" v-model="batchSubtitles" @change="toggleBatchSubtitles" />
              <span class="compact-cc-tag">CC</span>
              <span class="compact-sub-text">{{ $t('ui.subtitles_2') }}</span>
            </label>
          </div>

          <div class="compact-batch-select-row">
            <div class="compact-select-pills">
              <button type="button" class="compact-pill-btn" @click="selectAllEpisodes">
                {{ $t('ui.all') }}
              </button>
              <button type="button" class="compact-pill-btn" @click="selectUnwatchedEpisodes">
                {{ $t('ui.unwatched') }}
              </button>
              <button type="button" class="compact-pill-btn" @click="selectNotDownloadedEpisodes">
                {{ $t('ui.not_downloaded') }}
              </button>
              <button type="button" class="compact-pill-btn" @click="invertSelection">
                {{ $t('ui.invert') }}
              </button>
            </div>

            <div class="compact-batch-download">
              <span v-if="selectedCount > 0" class="compact-selected-count">
                {{ tx(selectedCount) }} {{ $t('ui.selected') }}
              </span>
              <button
                type="button"
                class="btn btn-primary btn-sm compact-dl-btn"
                :disabled="selectedCount === 0 || isBatchDownloading"
                @click="downloadSelectedEpisodes"
              >
                <svg
                  viewBox="0 0 24 24"
                  style="
                    width: 14px;
                    height: 14px;
                    fill: none;
                    stroke: currentColor;
                    stroke-width: 2;
                  "
                >
                  <path d="M12 3v11" />
                  <path d="m7 10 5 5 5-5" />
                  <path d="M5 20h14" />
                </svg>
                <span>{{
                  isBatchDownloading ? $t('ui.starting') : $t('ui.download_selection')
                }}</span>
              </button>
            </div>
          </div>
        </div>

        <p v-if="hiddenSelectedCount" class="selection-hint" role="status">
          {{ tx(hiddenSelectedCount) }}
          {{ $t('ui.selected_episodes_are_hidden_by_the_filter_they') }}
        </p>

        <p v-if="!filteredEpisodes.length" class="episode-empty" role="status">
          {{
            detail.anime.episodes.length
              ? $t('ui.no_episodes_match_your_filters')
              : $t('ui.the_source_returned_no_episodes_for_this_series')
          }}
          <button
            v-if="!detail.anime.episodes.length"
            class="btn btn-secondary"
            @click="fetchDetail"
          >
            {{ $t('ui.retry') }}
          </button>
          <button
            v-else-if="hasActiveEpisodeFilters || epFilter"
            class="btn btn-secondary btn-sm"
            @click="resetEpisodeFilters"
          >
            {{ $t('ui.reset') }}
          </button>
        </p>

        <!-- Episodes List (Anikku Style) -->
        <div class="episode-list anikku-episode-list">
          <article
            v-for="ep in filteredEpisodes"
            :key="rowKey(ep)"
            class="anikku-ep-item"
            :class="{
              'ep-downloaded': isEpisodeDownloaded(ep),
              'ep-watched': isWatched(ep),
              'is-selected': !isEpisodeDownloaded(ep) && selectedEpisodes.has(rowKey(ep)),
            }"
            @click="playEpisode(ep)"
          >
            <div class="anikku-ep-top">
              <div v-if="showEpisodeThumbnails" class="anikku-ep-thumb-col">
                <div class="anikku-ep-thumb-wrap">
                  <img
                    v-if="ep.thumbnailUrl || (coverSrc && !coverBroken)"
                    :src="ep.thumbnailUrl ? proxyImageUrl(ep.thumbnailUrl) : coverSrc"
                    class="anikku-ep-thumb"
                    :class="{
                      'is-spoiler-blur': isEpisodeSpoilerHidden(ep) && Boolean(ep.thumbnailUrl),
                    }"
                    alt=""
                    loading="lazy"
                  />
                  <div v-else class="anikku-ep-thumb-fallback" aria-hidden="true">
                    <span>{{ tx(ep.number) }}</span>
                  </div>
                  <span v-if="ep.duration" class="anikku-ep-duration"
                    >{{ tx(ep.duration) }} min</span
                  >
                  <label
                    class="anikku-ep-check-overlay"
                    :class="{ 'is-disabled': isEpisodeDownloaded(ep) }"
                    @click.stop
                  >
                    <input
                      type="checkbox"
                      class="episode-check"
                      :aria-label="$t('ui.select_episode', { p0: ep.number, p1: ep.version || '' })"
                      :disabled="isEpisodeDownloaded(ep)"
                      :checked="!isEpisodeDownloaded(ep) && selectedEpisodes.has(rowKey(ep))"
                      @click.stop
                      @change="toggleEpisodeSelection(rowKey(ep))"
                    />
                  </label>
                </div>
              </div>
              <label
                v-else
                class="anikku-ep-check-inline"
                :class="{ 'is-disabled': isEpisodeDownloaded(ep) }"
                @click.stop
              >
                <input
                  type="checkbox"
                  class="episode-check"
                  :aria-label="$t('ui.select_episode', { p0: ep.number, p1: ep.version || '' })"
                  :disabled="isEpisodeDownloaded(ep)"
                  :checked="!isEpisodeDownloaded(ep) && selectedEpisodes.has(rowKey(ep))"
                  @click.stop
                  @change="toggleEpisodeSelection(rowKey(ep))"
                />
              </label>

              <div class="anikku-ep-info">
                <h3 class="anikku-ep-title" :title="ep.title ? tx(ep.title) : ''">
                  {{ formatEpisodeTitle(ep) }}
                </h3>
                <template v-if="showEpisodeSummaries && ep.synopsis">
                  <div
                    v-if="isEpisodeSpoilerHidden(ep)"
                    class="anikku-ep-spoiler-box"
                    data-testid="ep-spoiler-guard"
                  >
                    <span class="anikku-ep-spoiler-blurred" aria-hidden="true">
                      {{ tx(ep.synopsis) }}
                    </span>
                    <button
                      type="button"
                      class="anikku-ep-spoiler-btn"
                      data-testid="ep-reveal-spoiler-btn"
                      @click.stop="revealEpisodeSpoiler(rowKey(ep))"
                    >
                      <Eye :size="12" aria-hidden="true" />
                      <span>{{ $t('ui.metadata_reveal_spoiler') }}</span>
                    </button>
                  </div>
                  <div v-else class="anikku-ep-synopsis-wrap">
                    <p
                      class="anikku-ep-synopsis"
                      :class="{ expanded: expandedSummaries.has(rowKey(ep)) }"
                      data-testid="ep-synopsis-text"
                    >
                      {{ tx(ep.synopsis) }}
                    </p>
                    <button
                      v-if="ep.synopsis.length > 170"
                      type="button"
                      class="anikku-ep-synopsis-more"
                      data-testid="ep-synopsis-toggle"
                      @click.stop="toggleSummaryExpand(rowKey(ep))"
                    >
                      {{
                        expandedSummaries.has(rowKey(ep)) ? $t('ui.show_less') : $t('ui.read_more')
                      }}
                    </button>
                  </div>
                </template>
                <div
                  v-else-if="showEpisodeSummaries && isEnrichingMetadata"
                  class="anikku-ep-synopsis-skeleton"
                  aria-hidden="true"
                ></div>
              </div>
            </div>

            <div class="anikku-ep-footer">
              <div class="anikku-ep-meta">
                <span v-if="!isWatched(ep)" class="anikku-unread-dot" aria-hidden="true"></span>
                <span v-if="ep.releaseDate" class="anikku-ep-date">{{ tx(ep.releaseDate) }}</span>
                <span v-if="ep.releaseDate && ep.version" class="anikku-meta-sep">•</span>
                <span
                  v-if="ep.version"
                  class="anikku-ep-ver"
                  :class="ep.version.toLowerCase().includes('vostfr') ? 'ver-vostfr' : 'ver-vf'"
                >
                  {{ tx(ep.version) }}
                </span>
                <span
                  v-if="isEpisodeDownloaded(ep)"
                  class="anikku-ep-downloaded-tag"
                  :title="$t('ui.file_available_on_disk')"
                >
                  • {{ $t('ui.downloaded') }}
                </span>
              </div>

              <div class="anikku-ep-actions" @click.stop>
                <button
                  v-if="!isEpisodeDownloaded(ep)"
                  type="button"
                  class="anikku-cc-btn"
                  :class="{ active: isSubEnabled(ep) }"
                  :title="$t('ui.enable_disable_subtitles_download_for_this_episo')"
                  :aria-pressed="isSubEnabled(ep)"
                  @click.stop="toggleEpSub(ep)"
                >
                  CC
                </button>

                <button
                  v-if="isEpisodeDownloaded(ep)"
                  type="button"
                  class="anikku-circle-action anikku-delete-action"
                  :disabled="deletingEpisodeKey === rowKey(ep)"
                  :aria-label="
                    $t('ui.delete_download_for_episode', { p0: ep.number, p1: ep.version || '' })
                  "
                  :title="$t('ui.delete_downloaded_episode')"
                  @click.stop="promptDeleteDownloaded(ep)"
                >
                  <Trash2 :size="14" aria-hidden="true" />
                </button>

                <span
                  v-if="isEpisodeDownloaded(ep)"
                  class="anikku-circle-action is-downloaded"
                  role="img"
                  :title="$t('ui.already_downloaded')"
                  :aria-label="$t('ui.already_downloaded')"
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <circle
                      cx="12"
                      cy="12"
                      r="9.5"
                      fill="rgba(255,255,255,0.08)"
                      stroke="currentColor"
                      stroke-width="1.8"
                    />
                    <path
                      d="m8.5 12 2.2 2.2 4.8-4.8"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="2"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </span>

                <button
                  v-else
                  type="button"
                  class="anikku-circle-action btn-download-ep"
                  :class="{ 'is-loading': downloadingEpisodes.has(rowKey(ep)) }"
                  :disabled="downloadingEpisodes.has(rowKey(ep))"
                  :aria-label="$t('ui.download_episode', { p0: ep.number, p1: ep.version || '' })"
                  :title="$t('ui.download_episode_2')"
                  @click.stop="downloadEp(ep)"
                >
                  <svg v-if="!downloadingEpisodes.has(rowKey(ep))" viewBox="0 0 24 24">
                    <circle
                      cx="12"
                      cy="12"
                      r="9.5"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.8"
                    />
                    <path
                      d="M12 7.5v7m-3-3 3 3 3-3M8.5 17h7"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.9"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                  <span v-else class="spinner-sm"></span>
                </button>
              </div>
            </div>
          </article>
        </div>

        <!-- Floating Action Button (FAB) Anikku -->
        <button
          v-if="nextUnwatchedEpisode"
          type="button"
          class="tachiyomi-fab"
          :title="tx(fabText)"
          @click="onFabClick"
        >
          <svg viewBox="0 0 24 24"><path d="M8 5v14l11-7Z" fill="currentColor" /></svg>
          <span class="tachiyomi-fab-text">{{ tx(fabText) }}</span>
        </button>
      </section>
    </div>

    <!-- Anikku 3-Tab Filter / Sort / Display Bottom Sheet -->
    <Teleport to="body">
      <div
        v-if="isFilterSheetOpen"
        class="anikku-sheet-backdrop"
        role="dialog"
        aria-modal="true"
        :aria-label="$t('ui.filter')"
        @click.self="isFilterSheetOpen = false"
      >
        <div
          class="anikku-sheet"
          :style="
            sheetDragOffset > 0 ? { transform: `translateY(${sheetDragOffset}px)` } : undefined
          "
          @touchstart.passive="onSheetTouchStart"
          @touchmove.passive="onSheetTouchMove"
          @touchend="onSheetTouchEnd"
        >
          <div class="anikku-sheet-handle" aria-hidden="true"></div>
          <div class="anikku-sheet-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: filterSheetTab === 'filter' }"
              :aria-selected="filterSheetTab === 'filter'"
              @click="filterSheetTab = 'filter'"
            >
              {{ $t('ui.filter') }}
            </button>
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: filterSheetTab === 'sort' }"
              :aria-selected="filterSheetTab === 'sort'"
              @click="filterSheetTab = 'sort'"
            >
              {{ $t('ui.sort') }}
            </button>
            <button
              type="button"
              role="tab"
              class="anikku-sheet-tab"
              :class="{ active: filterSheetTab === 'display' }"
              :aria-selected="filterSheetTab === 'display'"
              @click="filterSheetTab = 'display'"
            >
              {{ $t('ui.display') }}
            </button>
            <button
              v-if="hasActiveEpisodeFilters"
              type="button"
              class="anikku-sheet-reset-btn"
              :title="$t('ui.reset')"
              :aria-label="$t('ui.reset')"
              @click="resetEpisodeFilters"
            >
              <RotateCcw :size="16" aria-hidden="true" />
            </button>
          </div>

          <div class="anikku-sheet-body">
            <!-- Tab 1: Filtre -->
            <div v-if="filterSheetTab === 'filter'" class="anikku-sheet-list">
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterDownloaded" />
                <span>{{ $t('ui.downloaded') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterUnwatched" />
                <span>{{ $t('ui.unwatched') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterSelected" />
                <span>{{ $t('ui.selected_only') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="filterSubtitles" />
                <span>{{ $t('ui.with_subtitles') }}</span>
              </label>
            </div>

            <!-- Tab 2: Trier -->
            <div v-else-if="filterSheetTab === 'sort'" class="anikku-sheet-list">
              <button
                type="button"
                class="anikku-sheet-sort-row"
                :class="{ active: sortBy === 'source' }"
                @click="selectSort('source')"
              >
                <span class="anikku-sort-arrow">
                  <template v-if="sortBy === 'source'">
                    <ArrowDown v-if="sortDir === 'desc'" :size="18" aria-hidden="true" />
                    <ArrowUp v-else :size="18" aria-hidden="true" />
                  </template>
                </span>
                <span>{{ $t('ui.sort_by_source') }}</span>
              </button>
              <button
                type="button"
                class="anikku-sheet-sort-row"
                :class="{ active: sortBy === 'number' }"
                @click="selectSort('number')"
              >
                <span class="anikku-sort-arrow">
                  <template v-if="sortBy === 'number'">
                    <ArrowDown v-if="sortDir === 'desc'" :size="18" aria-hidden="true" />
                    <ArrowUp v-else :size="18" aria-hidden="true" />
                  </template>
                </span>
                <span>{{ $t('ui.sort_by_episode_number') }}</span>
              </button>
              <button
                type="button"
                class="anikku-sheet-sort-row"
                :class="{ active: sortBy === 'alpha' }"
                @click="selectSort('alpha')"
              >
                <span class="anikku-sort-arrow">
                  <template v-if="sortBy === 'alpha'">
                    <ArrowDown v-if="sortDir === 'desc'" :size="18" aria-hidden="true" />
                    <ArrowUp v-else :size="18" aria-hidden="true" />
                  </template>
                </span>
                <span>{{ $t('ui.sort_alphabetically') }}</span>
              </button>
            </div>

            <!-- Tab 3: Affichage -->
            <div v-else class="anikku-sheet-list">
              <label class="anikku-sheet-radio-row">
                <input
                  type="radio"
                  name="anikku-ep-title-mode"
                  value="source"
                  v-model="displayTitleMode"
                />
                <span>{{ $t('ui.source_title') }}</span>
              </label>
              <label class="anikku-sheet-radio-row">
                <input
                  type="radio"
                  name="anikku-ep-title-mode"
                  value="number"
                  v-model="displayTitleMode"
                />
                <span>{{ $t('ui.episode_number_label') }}</span>
              </label>
              <div class="anikku-sheet-divider"></div>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="showEpisodeThumbnails" />
                <span>{{ $t('ui.episode_thumbnails') }}</span>
              </label>
              <label class="anikku-sheet-check-row">
                <input type="checkbox" v-model="showEpisodeSummaries" />
                <span>{{ $t('ui.episode_summaries') }}</span>
              </label>
            </div>
          </div>
        </div>
      </div>
    </Teleport>

    <ConfirmDialog
      :open="!!pendingBatch"
      :title="$t('ui.verify_download')"
      :confirm-label="$t('ui.add_to_queue')"
      :busy="isBatchDownloading"
      @cancel="pendingBatch = null"
      @confirm="confirmBatchDownload"
    >
      <template v-if="pendingBatch">
        <p>
          <strong>{{ tx(pendingBatch.animeName) }}</strong>
        </p>
        <dl class="batch-summary">
          <div>
            <dt>Versions</dt>
            <dd>{{ tx(batchVersionSummary) }}</dd>
          </div>
          <div>
            <dt>{{ $t('ui.requested_quality') }}</dt>
            <dd>
              {{
                pendingBatch.preferredQuality
                  ? tx(pendingBatch.preferredQuality)
                  : $t('ui.automatic')
              }}
            </dd>
          </div>
          <div>
            <dt>{{ $t('ui.requested_subtitles') }}</dt>
            <dd>
              {{ tx(pendingBatch.episodes.filter((ep) => ep.downloadSubtitles).length) }} /
              {{ tx(pendingBatch.episodes.length) }} {{ $t('ui.episodes_3') }}
            </dd>
          </div>
        </dl>
        <p v-if="pendingBatch.episodes[0]?.outputProfile" class="source-hint">
          {{ $t('ui.output_format') }} : {{ pendingBatch.episodes[0].outputProfile.mode }}
        </p>
        <p class="source-hint">
          {{ $t('ui.quality_and_subtitles_depend_on_the_tracks_avail') }}
        </p>
        <ul class="batch-preview-list">
          <li v-for="(ep, index) in pendingBatch.episodes" :key="index">
            <template v-if="(ep.isStandalone || ep.preserveTitle) && ep.title">
              {{ tx(ep.title) }}
            </template>
            <template v-else>
              {{ $t('ui.episode') }} {{ tx(ep.number) }}
              <span v-if="ep.title">· {{ tx(ep.title) }}</span>
            </template>
            ·
            {{ ep.version ? tx(ep.version) : $t('ui.unspecified_version') }}
            <span v-if="ep.downloadSubtitles">{{ $t('ui.subtitles_requested') }}</span>
          </li>
        </ul>
      </template>
    </ConfirmDialog>

    <ConfirmDialog
      :open="!!pendingDeleteEpisode"
      :title="$t('ui.delete_downloaded_episode')"
      :confirm-label="$t('ui.delete')"
      :busy="!!deletingEpisodeKey"
      :danger="true"
      @cancel="pendingDeleteEpisode = null"
      @confirm="confirmDeleteDownloaded"
    >
      <template v-if="pendingDeleteEpisode">
        <p>
          {{
            $t('ui.permanently_delete_the_local_file_for_episode', {
              p0: pendingDeleteEpisode.number,
              p1: pendingDeleteEpisode.version ? ` (${pendingDeleteEpisode.version})` : '',
            })
          }}
        </p>
        <p class="source-hint">
          {{ $t('ui.the_video_file_and_its_local_subtitles_will_be_r') }}
        </p>
      </template>
    </ConfirmDialog>
    <LocalMetadataModal
      v-if="detail"
      :open="isLocalMetaModalOpen"
      :series-url="detail.anime.url"
      :source="detail.source"
      :current-title="detail.anime.title"
      :original-title="detail.anime.originalTitle"
      @close="isLocalMetaModalOpen = false"
      @updated="onLocalMetadataUpdated"
    />
    <CustomCoverModal
      v-if="detail"
      :open="isCustomCoverModalOpen"
      :series-url="detail.anime.url"
      :series-title="detail.anime.title"
      :current-image-url="detail.anime.imageUrl"
      :has-custom-cover="Boolean(detail.anime.hasCustomCover)"
      @close="isCustomCoverModalOpen = false"
      @updated="onCustomCoverUpdated"
    />
  </div>
</template>

<script setup lang="ts">
import { language, tx } from '@/utils/locale'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  ArrowDown,
  ArrowUp,
  Building2,
  ChevronDown,
  Clock,
  Eye,
  Folder,
  Globe,
  HardDrive,
  ImagePlus,
  Languages,
  ListFilter,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-vue-next'
import { api } from '@/api/client'
import { useAnimeStore } from '@/stores/anime'
import { usePlayerStore } from '@/stores/player'
import { useDownloadStore } from '@/stores/downloads'
import { useLibraryStore } from '@/stores/library'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import CustomCoverModal from '@/components/CustomCoverModal.vue'
import GenericCoverArtwork from '@/components/GenericCoverArtwork.vue'
import LocalMetadataModal from '@/components/LocalMetadataModal.vue'
import { useSearchContext } from '@/stores/searchContext'
import { useNotifications } from '@/stores/notifications'
import { buildEpisodeRowKeys, episodeKey, episodeFileName } from '@/utils/episodes'
import { canFallbackToImageProxy, proxyImageUrl, resolveImageUrl } from '@/utils/media'
import type {
  AnimeDetailResponse,
  Episode,
  MetadataEpisodeItem,
  OutputProfile,
  UniversalMetadataEnrichResponse,
} from '@/types'
import OutputProfilePicker from '@/components/OutputProfilePicker.vue'
import VerificationPrompt from '@/components/VerificationPrompt.vue'
import { useVerificationStore } from '@/stores/verification'
import { usePullToRefresh } from '@/utils/pullRefresh'
import { useClickOutside, useEscapeKey } from '@/utils/clickOutside'
import { useI18n } from 'vue-i18n'

const { t: tUi } = useI18n()
const searchContext = useSearchContext()
const notifications = useNotifications()
const verification = useVerificationStore()
if (!verification.options) void verification.refresh()
const router = useRouter()
const route = useRoute()
const animeStore = useAnimeStore()
const playerStore = usePlayerStore()
const downloadStore = useDownloadStore()
const libraryStore = useLibraryStore()

const isBatchMenuOpen = ref(false)
const isOverflowMenuOpen = ref(false)
const batchMenuWrapRef = ref<HTMLElement | null>(null)
const overflowMenuWrapRef = ref<HTMLElement | null>(null)
const isLocalMetaModalOpen = ref(false)
const isSynopsisExpanded = ref(false)
const isRecsModalOpen = ref(false)
const isFilterSheetOpen = ref(false)
function toggleBatchMenu() {
  const next = !isBatchMenuOpen.value
  isOverflowMenuOpen.value = false
  isBatchMenuOpen.value = next
}
function toggleOverflowMenu() {
  const next = !isOverflowMenuOpen.value
  isBatchMenuOpen.value = false
  isOverflowMenuOpen.value = next
}
useClickOutside(batchMenuWrapRef, isBatchMenuOpen, () => {
  isBatchMenuOpen.value = false
})
useClickOutside(overflowMenuWrapRef, isOverflowMenuOpen, () => {
  isOverflowMenuOpen.value = false
})
useEscapeKey(isFilterSheetOpen, () => {
  isFilterSheetOpen.value = false
})
useEscapeKey(isRecsModalOpen, () => {
  isRecsModalOpen.value = false
})
const filterSheetTab = ref<'filter' | 'sort' | 'display'>('filter')
const epSearchOpen = ref(false)
usePullToRefresh(() => refreshDetail())
const epFilter = ref('')
const episodeOrder = ref('source')
const versionFilter = ref('')

function readDetailPref(key: string, fallback: string): string {
  try {
    return globalThis.localStorage?.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}
function writeDetailPref(key: string, value: string): void {
  try {
    globalThis.localStorage?.setItem(key, value)
  } catch {
    /* ignore storage failures */
  }
}

const filterDownloaded = ref(false)
const filterUnwatched = ref(false)
const filterSelected = ref(false)
const filterSubtitles = ref(false)
const sortBy = ref<'source' | 'number' | 'alpha'>('source')
const sortDir = ref<'asc' | 'desc'>('desc')
const displayTitleMode = ref<'source' | 'number'>(
  readDetailPref('animelab_detail_title_mode', 'source') === 'number' ? 'number' : 'source',
)
const showEpisodeThumbnails = ref(readDetailPref('animelab_detail_show_thumbs', '1') !== '0')
const showEpisodeSummaries = ref(readDetailPref('animelab_detail_show_summaries', '1') !== '0')
const isEnrichingMetadata = ref(false)
const antiSpoilerEnabled = ref(readDetailPref('animelab_metadata_antispoiler', '0') === '1')
const revealedSpoilers = ref<Set<string>>(new Set())
const expandedSummaries = ref<Set<string>>(new Set())
let metadataEnrichSeq = 0
let lastEnrichedSignature = ''

const GENERIC_EP_TITLE_RE =
  /^(?:episode|épisode|ep\.?|episodio|folge|puntata|episódio|серия)\s*0*\d+(?:\s*[-–—:.]?\s*0*\d+)?$|^第\s*\d+\s*[話回集]$|^\d+$|^s\d{1,2}e\d{1,3}$/i

function isGenericEpisodeTitle(title?: string | null): boolean {
  const clean = (title || '').trim()
  return !clean || GENERIC_EP_TITLE_RE.test(clean)
}

function isEpisodeSpoilerHidden(ep: Episode): boolean {
  return (
    antiSpoilerEnabled.value &&
    !isWatched(ep) &&
    !revealedSpoilers.value.has(rowKey(ep)) &&
    Boolean(ep.synopsis)
  )
}

function revealEpisodeSpoiler(key: string): void {
  const next = new Set(revealedSpoilers.value)
  next.add(key)
  revealedSpoilers.value = next
}

function toggleSummaryExpand(key: string): void {
  const next = new Set(expandedSummaries.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedSummaries.value = next
}

function applyMetadataPatch(
  patch: UniversalMetadataEnrichResponse,
  options: { overwriteExisting?: boolean } = {},
): void {
  if (!detail.value || !detail.value.anime) return
  if (typeof patch.antiSpoiler === 'boolean') {
    antiSpoilerEnabled.value = patch.antiSpoiler
    writeDetailPref('animelab_metadata_antispoiler', patch.antiSpoiler ? '1' : '0')
  }
  const anime = detail.value.anime
  const series = patch.series || {}
  const forceOverwrite = Boolean(options.overwriteExisting)

  const newTitle = typeof series.title === 'string' ? series.title.trim() : ''
  if (newTitle && forceOverwrite && detail.value.source === 'local') {
    anime.title = newTitle
  }
  const syn = typeof series.synopsis === 'string' ? series.synopsis.trim() : ''
  if (syn && (forceOverwrite || !anime.synopsis || anime.synopsis.trim().length < 40)) {
    anime.synopsis = syn
  }
  const banner = typeof series.bannerUrl === 'string' ? series.bannerUrl.trim() : ''
  if (banner && (forceOverwrite || !anime.bannerUrl)) {
    anime.bannerUrl = banner
    anime.backdropUrl = banner
  }
  const cover = typeof series.coverUrl === 'string' ? series.coverUrl.trim() : ''
  if (cover && !anime.hasCustomCover && (forceOverwrite || !anime.imageUrl)) {
    anime.imageUrl = cover
  }
  if (
    Array.isArray(series.genres) &&
    series.genres.length &&
    (forceOverwrite || !anime.genres?.length)
  ) {
    anime.genres = series.genres.map(String)
  }
  const studio = typeof series.studio === 'string' ? series.studio.trim() : ''
  if (studio && (forceOverwrite || !anime.studio)) {
    anime.studio = studio
  }
  const releaseDate = String(series.releaseDate || series.year || '').trim()
  if (releaseDate && (forceOverwrite || !anime.releaseDate)) {
    anime.releaseDate = releaseDate
  }
  if (typeof series.score === 'number' && series.score > 0 && (forceOverwrite || !anime.score)) {
    anime.score = series.score
  }
  if (typeof patch.provider === 'string' && patch.provider) {
    anime.metadataProvider = patch.provider
  }

  const epMaps = patch.episodes || {}
  const relMap = (epMaps.relative || {}) as Record<string, MetadataEpisodeItem>
  const absMap = (epMaps.absolute || {}) as Record<string, MetadataEpisodeItem>
  const episodes = anime.episodes || []
  if (!episodes.length || (!Object.keys(relMap).length && !Object.keys(absMap).length)) {
    return
  }

  let relHits = 0
  let absHits = 0
  for (const ep of episodes) {
    if (ep.isStandalone || ep.preserveTitle) continue
    const k = String(Number(ep.number))
    if (relMap[k]) relHits++
    if (absMap[k]) absHits++
  }
  const preferAbs = absHits > relHits
  const seriesCover = (anime.imageUrl || '').trim()

  for (const ep of episodes) {
    if (ep.isStandalone || ep.preserveTitle) continue
    const k = String(Number(ep.number))
    const meta = preferAbs ? absMap[k] || relMap[k] : relMap[k] || absMap[k]
    if (!meta) continue

    const metaTitle = (meta.title || '').trim()
    if (metaTitle && (forceOverwrite || isGenericEpisodeTitle(ep.title))) {
      ep.title = metaTitle
    }
    const metaSyn = (meta.synopsis || '').trim()
    if (metaSyn && (forceOverwrite || !ep.synopsis || ep.synopsis.trim().length < 20)) {
      ep.synopsis = metaSyn
    }
    const metaThumb = (meta.thumbnailUrl || '').trim()
    if (
      metaThumb &&
      (forceOverwrite || !ep.thumbnailUrl || (seriesCover && ep.thumbnailUrl === seriesCover))
    ) {
      ep.thumbnailUrl = metaThumb
    }
    const metaDate = (meta.releaseDate || '').trim()
    if (metaDate && (forceOverwrite || !ep.releaseDate)) {
      ep.releaseDate = metaDate
    }
    if (
      typeof meta.duration === 'number' &&
      meta.duration > 0 &&
      (forceOverwrite || !ep.duration)
    ) {
      ep.duration = meta.duration
    }
  }
}

async function runProgressiveMetadataEnrichment(target: AnimeDetailResponse, force = false) {
  if (!target?.anime?.url) return
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return
  const effectiveLang = (language.value || 'en').trim()
  const sig = `${target.anime.url}|${target.source || ''}|${effectiveLang}`
  if (!force && sig === lastEnrichedSignature) return
  lastEnrichedSignature = sig

  const seq = ++metadataEnrichSeq
  isEnrichingMetadata.value = true
  try {
    const res = await api.enrichAnimeMetadata({
      url: target.anime.url,
      source: target.source || target.anime.source || '',
      title: target.anime.originalTitle || target.anime.title || '',
      lang: effectiveLang,
      episodeCount: target.anime.episodes?.length || undefined,
      force,
    })
    if (seq !== metadataEnrichSeq) return
    if (!detail.value || detail.value.anime.url !== target.anime.url) return
    if (res && res.status === 'ready') {
      applyMetadataPatch(res)
      detail.value.metadataEnrichmentStatus = 'ready'
    } else if (res?.status) {
      detail.value.metadataEnrichmentStatus = res.status
    }
  } catch {
    /* keep raw source detail gracefully when enrichment endpoint fails or is offline */
  } finally {
    if (seq === metadataEnrichSeq) {
      isEnrichingMetadata.value = false
    }
  }
}

watch(displayTitleMode, (v) => writeDetailPref('animelab_detail_title_mode', v))
watch(showEpisodeThumbnails, (v) => writeDetailPref('animelab_detail_show_thumbs', v ? '1' : '0'))
watch(showEpisodeSummaries, (v) => writeDetailPref('animelab_detail_show_summaries', v ? '1' : '0'))

const hasActiveEpisodeFilters = computed(
  () =>
    filterDownloaded.value ||
    filterUnwatched.value ||
    filterSelected.value ||
    filterSubtitles.value ||
    sortBy.value !== 'source' ||
    Boolean(versionFilter.value),
)

function selectSort(mode: 'source' | 'number' | 'alpha') {
  if (sortBy.value === mode) {
    sortDir.value = sortDir.value === 'desc' ? 'asc' : 'desc'
  } else {
    sortBy.value = mode
    sortDir.value = mode === 'alpha' ? 'asc' : 'desc'
  }
  episodeOrder.value =
    sortBy.value === 'source' ? 'source' : sortDir.value === 'desc' ? 'desc' : 'asc'
}

function resetEpisodeFilters() {
  filterDownloaded.value = false
  filterUnwatched.value = false
  filterSelected.value = false
  filterSubtitles.value = false
  versionFilter.value = ''
  epFilter.value = ''
  sortBy.value = 'source'
  sortDir.value = 'desc'
  episodeOrder.value = 'source'
}

function formatEpisodeTitle(ep: Episode): string {
  const rawTitle = (ep.title || '').trim()
  if ((ep.isStandalone || ep.preserveTitle) && rawTitle) {
    return tx(rawTitle)
  }
  const numLabel = `${tUi('ui.episode')} ${ep.number}`
  if (displayTitleMode.value === 'number') return numLabel
  if (!rawTitle || rawTitle.toLowerCase() === numLabel.toLowerCase()) return numLabel
  if (
    rawTitle.toLowerCase().startsWith(`episode ${ep.number}`) ||
    rawTitle.toLowerCase().startsWith(`épisode ${ep.number}`)
  ) {
    return tx(rawTitle)
  }
  return `${numLabel} - ${tx(rawTitle)}`
}

function hasScrolledInner(target: EventTarget | null, boundary: EventTarget | null): boolean {
  let el = target instanceof HTMLElement ? target : null
  const stop = boundary instanceof HTMLElement ? boundary : null
  while (el && el !== stop) {
    if (el.scrollTop > 2) return true
    el = el.parentElement
  }
  return Boolean(stop && stop.scrollTop > 2)
}

const sheetDragOffset = ref(0)
let sheetTouchStartY = 0
let sheetTracking = false
function onSheetTouchStart(e: TouchEvent) {
  if (e.touches.length !== 1 || hasScrolledInner(e.target, e.currentTarget)) {
    sheetTracking = false
    return
  }
  sheetTracking = true
  sheetTouchStartY = e.touches[0]?.clientY ?? 0
  sheetDragOffset.value = 0
}
function onSheetTouchMove(e: TouchEvent) {
  if (!sheetTracking || e.touches.length !== 1) return
  const dy = (e.touches[0]?.clientY ?? 0) - sheetTouchStartY
  if (dy > 0) sheetDragOffset.value = dy
}
function onSheetTouchEnd() {
  if (sheetDragOffset.value > 72) {
    isFilterSheetOpen.value = false
  }
  sheetTracking = false
  sheetDragOffset.value = 0
}

const recsDragOffset = ref(0)
let recsTouchStartY = 0
let recsTracking = false
function onRecsTouchStart(e: TouchEvent) {
  if (e.touches.length !== 1 || hasScrolledInner(e.target, e.currentTarget)) {
    recsTracking = false
    return
  }
  recsTracking = true
  recsTouchStartY = e.touches[0]?.clientY ?? 0
  recsDragOffset.value = 0
}
function onRecsTouchMove(e: TouchEvent) {
  if (!recsTracking || e.touches.length !== 1) return
  const dy = (e.touches[0]?.clientY ?? 0) - recsTouchStartY
  if (dy > 0) recsDragOffset.value = dy
}
function onRecsTouchEnd() {
  if (recsDragOffset.value > 72) {
    isRecsModalOpen.value = false
  }
  recsTracking = false
  recsDragOffset.value = 0
}
const episodeVersions = computed(() =>
  [...new Set(detail.value?.anime.episodes.map((ep) => ep.version || '') || [])].filter(Boolean),
)

const epSubtitles = ref<Record<string, boolean>>({})
const batchSubtitles = ref(false)
const batchQuality = ref('auto')
const outputProfile = ref<OutputProfile | undefined>(undefined)
const selectedEpisodes = ref<Set<string>>(new Set())
const downloadingEpisodes = ref<Set<string>>(new Set())
const isBatchDownloading = ref(false)

const pendingBatch = ref<Parameters<typeof downloadStore.startBatchDownload>[0] | null>(null)
const pendingDeleteEpisode = ref<Episode | null>(null)
const deletingEpisodeKey = ref<string | null>(null)
const batchVersionSummary = computed(() => {
  const counts = new Map<string, number>()
  for (const ep of pendingBatch.value?.episodes || [])
    counts.set(ep.version || 'Non précisée', (counts.get(ep.version || 'Non précisée') || 0) + 1)
  return [...counts].map(([version, count]) => `${version} : ${count}`).join(' · ')
})
function showToast(message: string, tone: 'success' | 'error' | 'info' = 'info') {
  notifications.notify(message, tone)
}
function notifyQueued(message: string) {
  notifications.notify(message, 'success', {
    label: 'Voir la file',
    run: () => router.push('/downloads'),
  })
}
function returnToResults() {
  const state = router.options.history.state
  searchContext.restore(String(route.query.url || ''))
  if (state.back) router.back()
  else void router.push('/sources')
}

function isRelatedInLibrary(url?: string | null): boolean {
  const target = (url || '').trim().replace(/\/+$/, '').toLowerCase()
  if (!target) return false
  return libraryStore.favorites.some(
    (fav) => (fav.url || '').trim().replace(/\/+$/, '').toLowerCase() === target,
  )
}

const detail = computed(() => animeStore.currentDetail)
const episodeRowKeys = computed(() => buildEpisodeRowKeys(detail.value?.anime.episodes || []))
function rowKey(ep: Episode): string {
  return episodeRowKeys.value.get(ep) || episodeKey(ep)
}
function episodeSeason(ep: Episode): number {
  const val = Number(ep.nativeMetadata?.season)
  return Number.isInteger(val) && val > 0 ? val : 0
}
const coverUseProxy = ref(false)
const coverBroken = ref(false)
const coverSrc = computed(() => {
  const raw = detail.value?.anime.imageUrl
  if (!raw) return ''
  return coverUseProxy.value || detail.value?.isFavorite ? proxyImageUrl(raw) : resolveImageUrl(raw)
})
const heroBgImg = computed(() => {
  const raw = detail.value?.anime.backdropUrl || detail.value?.anime.imageUrl
  if (!raw) return 'none'
  const resolved =
    detail.value?.isFavorite || (coverUseProxy.value && raw === detail.value?.anime.imageUrl)
      ? proxyImageUrl(raw)
      : resolveImageUrl(raw)
  return resolved ? `url("${resolved.replace(/"/g, '\\"')}")` : 'none'
})
const formattedCachedAt = computed(() => {
  const raw = detail.value?.cachedAt
  if (!raw) return ''
  const dt = new Date(raw)
  if (Number.isNaN(dt.getTime())) return ''
  return dt.toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })
})
function onCoverError() {
  const raw = detail.value?.anime.imageUrl
  if (!coverUseProxy.value && canFallbackToImageProxy(raw, coverSrc.value)) {
    coverUseProxy.value = true
    return
  }
  coverBroken.value = true
}
watch(
  () => detail.value?.anime.imageUrl,
  () => {
    coverUseProxy.value = false
    coverBroken.value = false
  },
)
const nativeStatus = computed(
  () =>
    (({ 1: 'En cours', 2: 'Terminé', 4: 'En pause', 5: 'Annulé' }) as Record<number, string>)[
      Number(detail.value?.anime.nativeMetadata?.status)
    ] || 'Inconnu',
)
watch(
  () => libraryStore.favorites,
  (favorites) => {
    if (detail.value)
      detail.value.isFavorite = favorites.some((fav) => fav.url === detail.value!.anime.url)
  },
)
const animeTitle = computed(() => detail.value?.anime.title || 'Fiche animé')

const watchedCount = computed(() => {
  if (!detail.value) return 0
  return detail.value.anime.episodes.filter((e) => isWatched(e)).length
})

const filteredEpisodes = computed(() => {
  if (!detail.value) return []
  let list = detail.value.anime.episodes.filter((ep) => {
    if (versionFilter.value && ep.version !== versionFilter.value) return false
    if (filterDownloaded.value && !isEpisodeDownloaded(ep)) return false
    if (filterUnwatched.value && isWatched(ep)) return false
    if (filterSelected.value && !selectedEpisodes.value.has(rowKey(ep))) return false
    if (filterSubtitles.value && !ep.subtitleUrl && !isSubEnabled(ep)) return false
    return true
  })
  if (sortBy.value === 'number' || episodeOrder.value !== 'source') {
    const dir = sortBy.value === 'number' ? sortDir.value : episodeOrder.value
    list = [...list].sort(
      (a, b) =>
        ((episodeSeason(a) - episodeSeason(b)) * 100000 + (Number(a.number) - Number(b.number))) *
        (dir === 'desc' ? -1 : 1),
    )
  } else if (sortBy.value === 'alpha') {
    const mul = sortDir.value === 'desc' ? -1 : 1
    list = [...list].sort((a, b) => {
      const ta = String(a.title || a.number)
      const tb = String(b.title || b.number)
      return ta.localeCompare(tb, undefined, { numeric: true, sensitivity: 'base' }) * mul
    })
  } else if (sortBy.value === 'source' && sortDir.value === 'asc') {
    list = [...list].reverse()
  }
  if (!epFilter.value.trim()) return list
  const q = epFilter.value.trim().toLowerCase()
  return list.filter(
    (e) =>
      String(e.number).includes(q) ||
      (e.title && e.title.toLowerCase().includes(q)) ||
      (e.synopsis && e.synopsis.toLowerCase().includes(q)),
  )
})

const selectedCount = computed(() => selectedEpisodes.value.size)
const hiddenSelectedCount = computed(() =>
  Math.max(
    0,
    selectedCount.value -
      filteredEpisodes.value.filter((ep) => selectedEpisodes.value.has(rowKey(ep))).length,
  ),
)

const nextUnwatchedEpisode = computed(() => {
  if (!detail.value) return null
  const episodes = [...detail.value.anime.episodes]
    .filter((ep) => !versionFilter.value || ep.version === versionFilter.value)
    .sort((a, b) => episodeSeason(a) - episodeSeason(b) || Number(a.number) - Number(b.number))
  return episodes.find((e) => !isWatched(e)) || episodes[0]
})

const fabText = computed(() => {
  if (!detail.value || !detail.value.anime.episodes.length) return 'Commencer'
  if (watchedCount.value === 0) return 'Commencer'
  if (nextUnwatchedEpisode.value) return `Reprendre (Ep. ${nextUnwatchedEpisode.value.number})`
  return 'Revoir (Ep. 1)'
})

function onFabClick() {
  if (nextUnwatchedEpisode.value) {
    playEpisode(nextUnwatchedEpisode.value)
  }
}

function isWatched(ep: Episode) {
  if (!detail.value) return false
  const version = ep.version || detail.value.anime.version || ''
  const override = libraryStore.isWatched(detail.value.anime.url, ep.number, version)
  return (
    override ??
    ep.isWatched ??
    detail.value.watchedEpisodes.map(String).includes(`${ep.number}-${version}`)
  )
}

function isSubEnabled(ep: Episode) {
  const num = rowKey(ep)
  if (epSubtitles.value[num] !== undefined) {
    return epSubtitles.value[num]
  }
  return batchSubtitles.value
}

function toggleEpSub(ep: Episode) {
  const num = rowKey(ep)
  const current = isSubEnabled(ep)
  epSubtitles.value[num] = !current
}

function toggleBatchSubtitles() {
  const val = batchSubtitles.value
  if (detail.value) {
    for (const ep of filteredEpisodes.value) {
      epSubtitles.value[rowKey(ep)] = val
    }
  }
}

function normalizeVersionKey(version?: string | null): string {
  return (version || '').trim().toUpperCase()
}

function equivalentUrlStem(url?: string | null): string {
  return (url || '').trim().replace(/\/+$/, '')
}

function findCompletedDownloadTask(ep: Episode) {
  const taskList = Array.isArray(downloadStore.tasks) ? downloadStore.tasks : []
  if (!taskList.length || !detail.value) return undefined
  const epNum = Number(ep.number)
  const epVer = normalizeVersionKey(ep.version || detail.value.anime.version || '')
  const epUrls = new Set([ep.downloadPageUrl, ep.playerUrl].map(equivalentUrlStem).filter(Boolean))
  const curAnimeName = (detail.value.anime.title || '').trim().toLowerCase()
  const curAnimeUrl = equivalentUrlStem(detail.value.anime.url)
  return taskList.find((t) => {
    const st = String(t.rawStatus || t.status || '').toUpperCase()
    if (st !== 'COMPLETED') return false
    if (Number(t.episodeNumber) !== epNum) return false
    const taskVer = normalizeVersionKey(t.version)
    if (epVer && taskVer && taskVer !== epVer) return false
    if (epVer && !taskVer && !epUrls.has(equivalentUrlStem(t.fileUrl))) return false
    if (epUrls.size && epUrls.has(equivalentUrlStem(t.fileUrl))) return true
    if (curAnimeUrl && equivalentUrlStem(t.animeUrl) === curAnimeUrl) {
      return !epVer || taskVer === epVer
    }
    return (
      Boolean(curAnimeName) &&
      (t.animeName || '').trim().toLowerCase() === curAnimeName &&
      (!epVer || taskVer === epVer)
    )
  })
}

function isEpisodeDownloaded(ep: Episode): boolean {
  return Boolean(ep.isDownloaded || findCompletedDownloadTask(ep))
}

function resolvedDownloadTaskId(ep: Episode): string | number | null {
  if (ep.downloadTaskId != null) return ep.downloadTaskId
  const match = findCompletedDownloadTask(ep)
  return match?.id ?? null
}

function episodeByRowKey(key: string): Episode | undefined {
  return detail.value?.anime.episodes.find((ep) => rowKey(ep) === key)
}

function enrichEpisodeForPlayback(ep: Episode): Episode {
  const taskId = resolvedDownloadTaskId(ep)
  const downloaded = isEpisodeDownloaded(ep)
  if (ep.downloadTaskId === taskId && Boolean(ep.isDownloaded) === downloaded) return ep
  return {
    ...ep,
    isDownloaded: downloaded,
    downloadTaskId: taskId,
  }
}

function toggleEpisodeSelection(num: string) {
  const target = episodeByRowKey(num)
  if (target && isEpisodeDownloaded(target)) {
    selectedEpisodes.value.delete(num)
    return
  }
  if (selectedEpisodes.value.has(num)) {
    selectedEpisodes.value.delete(num)
  } else {
    selectedEpisodes.value.add(num)
  }
}

function selectAllEpisodes() {
  if (!detail.value) return
  for (const ep of filteredEpisodes.value) {
    if (!isEpisodeDownloaded(ep)) {
      selectedEpisodes.value.add(rowKey(ep))
    }
  }
}

function selectUnwatchedEpisodes() {
  if (!detail.value) return
  selectedEpisodes.value.clear()
  for (const ep of filteredEpisodes.value) {
    if (!isWatched(ep) && !isEpisodeDownloaded(ep)) {
      selectedEpisodes.value.add(rowKey(ep))
    }
  }
}

function selectNotDownloadedEpisodes() {
  if (!detail.value) return
  selectedEpisodes.value.clear()
  for (const ep of filteredEpisodes.value) {
    if (!isEpisodeDownloaded(ep)) {
      selectedEpisodes.value.add(rowKey(ep))
    }
  }
}

function invertSelection() {
  if (!detail.value) return
  for (const ep of filteredEpisodes.value) {
    const num = rowKey(ep)
    if (isEpisodeDownloaded(ep)) {
      selectedEpisodes.value.delete(num)
      continue
    }
    if (selectedEpisodes.value.has(num)) {
      selectedEpisodes.value.delete(num)
    } else {
      selectedEpisodes.value.add(num)
    }
  }
}

watch(
  () => downloadStore.tasks,
  () => {
    if (!detail.value || !selectedEpisodes.value.size) return
    for (const key of [...selectedEpisodes.value]) {
      const ep = episodeByRowKey(key)
      if (ep && isEpisodeDownloaded(ep)) selectedEpisodes.value.delete(key)
    }
  },
  { deep: true },
)

watch(
  detail,
  (next) => {
    if (!next) {
      metadataEnrichSeq++
      isEnrichingMetadata.value = false
      return
    }
    if (typeof next.metadataAntiSpoiler === 'boolean') {
      antiSpoilerEnabled.value = next.metadataAntiSpoiler
      writeDetailPref('animelab_metadata_antispoiler', next.metadataAntiSpoiler ? '1' : '0')
    }
    if (next.metadataEnrichmentStatus === 'pending') {
      void runProgressiveMetadataEnrichment(next, false)
    }
  },
  { immediate: true },
)

watch(versionFilter, () => selectedEpisodes.value.clear())

function fetchDetail() {
  pendingBatch.value = null
  selectedEpisodes.value.clear()
  expandedSummaries.value = new Set()
  revealedSpoilers.value = new Set()
  lastEnrichedSignature = ''
  versionFilter.value = ''
  epSubtitles.value = {}
  downloadingEpisodes.value.clear()
  const url = route.query.url as string
  const source = (route.query.source as string) || ''
  if (url) {
    animeStore.fetchAnimeDetail(url, source)
  }
}

function openSourceInWebView() {
  isOverflowMenuOpen.value = false
  if (detail.value?.anime.url) {
    void verification.openWebView(detail.value.anime.url)
  }
}

function openLocalMetadataModal() {
  isOverflowMenuOpen.value = false
  isLocalMetaModalOpen.value = true
}

const isCustomCoverModalOpen = ref(false)
let lastMetaToastAt = 0

function openCustomCoverModal() {
  isOverflowMenuOpen.value = false
  isCustomCoverModalOpen.value = true
}

function onCustomCoverUpdated(payload: { coverUrl: string; hasCustomCover: boolean }) {
  coverBroken.value = false
  coverUseProxy.value = false
  if (detail.value?.anime) {
    animeStore.currentDetail = {
      ...detail.value,
      anime: {
        ...detail.value.anime,
        imageUrl: payload.coverUrl,
        hasCustomCover: payload.hasCustomCover,
      },
    }
  }
  void libraryStore.fetchFavorites().catch(() => {})
  showToast(tUi('ui.custom_cover_saved'), 'success')
}

function onLocalMetadataUpdated(
  updatedDetail: AnimeDetailResponse | null,
  enriched?: UniversalMetadataEnrichResponse | null,
) {
  coverBroken.value = false
  coverUseProxy.value = false
  if (updatedDetail && updatedDetail.anime) {
    animeStore.currentDetail = {
      ...updatedDetail,
      success: true,
      anime: { ...updatedDetail.anime },
    }
    if (enriched && enriched.status === 'ready' && enriched.episodes) {
      applyMetadataPatch(enriched, { overwriteExisting: true })
    }
  } else if (enriched && enriched.status === 'ready') {
    applyMetadataPatch(enriched, { overwriteExisting: true })
    if (detail.value) {
      detail.value.metadataEnrichmentStatus = 'ready'
      // Trigger clean reactive update on hero cover & synopsis
      animeStore.currentDetail = {
        ...detail.value,
        anime: { ...detail.value.anime },
      }
    }
  } else {
    lastEnrichedSignature = ''
    fetchDetail()
  }
  void libraryStore.fetchFavorites().catch(() => {})
  const now = Date.now()
  if (now - lastMetaToastAt > 1500) {
    lastMetaToastAt = now
    showToast(tUi('ui.local_meta_updated'), 'success')
  }
}

async function refreshDetail() {
  isOverflowMenuOpen.value = false
  const url = (route.query.url as string) || detail.value?.anime.url
  const source = (route.query.source as string) || detail.value?.source || ''
  if (!url) return
  if (typeof animeStore.refreshAnimeDetail !== 'function') {
    fetchDetail()
    return
  }
  const res = await animeStore.refreshAnimeDetail(url, source, { silent: false })
  if (res?.updated) {
    if ((res.addedEpisodes ?? 0) > 0) {
      showToast(tUi('ui.details_updated_episode_s', { p0: res.addedEpisodes }), 'success')
    } else {
      showToast(tUi('ui.series_details_updated'), 'success')
    }
  } else if (res?.offline && !res?.challenge) {
    showToast(tUi('ui.unable_to_refresh_details_showing_locally_saved'), 'info')
  }
}

const consumedAutoplayKey = ref('')

function queryParamString(val: unknown): string {
  if (Array.isArray(val)) return String(val[0] ?? '').trim()
  return val == null ? '' : String(val).trim()
}

function tryConsumeAutoplay() {
  const autoEp = queryParamString(route.query.autoplayEpisode)
  const autoTaskId = queryParamString(route.query.autoplayTaskId)
  const autoVer = queryParamString(route.query.autoplayVersion)
  if (!autoEp && !autoTaskId) {
    consumedAutoplayKey.value = ''
    return
  }
  const current = detail.value
  const targetUrl = queryParamString(route.query.url)
  if (!current || !current.anime.episodes.length) return
  if (
    targetUrl &&
    equivalentUrlStem(current.anime.url) !== equivalentUrlStem(targetUrl) &&
    current.anime.url !== targetUrl
  ) {
    return
  }

  const key = `${current.anime.url}|${autoEp}|${autoVer}|${autoTaskId}`
  if (consumedAutoplayKey.value === key) return

  const episodes = current.anime.episodes
  const normAutoVer = normalizeVersionKey(autoVer)
  let matched: Episode | undefined
  if (autoTaskId) {
    matched = episodes.find(
      (ep) =>
        (ep.downloadTaskId != null && String(ep.downloadTaskId) === autoTaskId) ||
        String(resolvedDownloadTaskId(ep) ?? '') === autoTaskId,
    )
  }
  if (!matched && autoEp && normAutoVer) {
    matched = episodes.find(
      (ep) => String(ep.number) === autoEp && normalizeVersionKey(ep.version) === normAutoVer,
    )
  }
  if (!matched && autoEp) {
    matched = episodes.find((ep) => String(ep.number) === autoEp)
  }
  if (!matched) return

  consumedAutoplayKey.value = key
  const cleanQuery: Record<string, unknown> = { ...route.query }
  delete cleanQuery.autoplayEpisode
  delete cleanQuery.autoplayVersion
  delete cleanQuery.autoplayTaskId
  void router.replace({ query: cleanQuery as Record<string, string> }).catch(() => {})
  void playEpisode(matched)
}

watch(
  [
    detail,
    () => route.query.autoplayEpisode,
    () => route.query.autoplayVersion,
    () => route.query.autoplayTaskId,
  ],
  () => tryConsumeAutoplay(),
  { immediate: true },
)

watch(
  () => [route.query.url, route.query.source],
  () => fetchDetail(),
)

onMounted(() => {
  void verification.refresh()
  void playerStore.loadExternalPlayerConfig(true)
  if (!downloadStore.tasks.length && typeof downloadStore.fetchTasks === 'function') {
    void downloadStore.fetchTasks()
  }
  fetchDetail()
})
onUnmounted(() => animeStore.clearDetail())

async function launchEpisodeExternal(ep: Episode): Promise<boolean> {
  if (!detail.value) return false
  const playbackEp = enrichEpisodeForPlayback(ep)
  try {
    const res = await playerStore.launchEpisodeExternal({
      title: detail.value.anime.title,
      animeUrl: detail.value.anime.url,
      source: detail.value.source,
      episode: playbackEp,
      allEpisodes: detail.value.anime.episodes.map(enrichEpisodeForPlayback),
      taskId: playbackEp.isDownloaded ? playbackEp.downloadTaskId : null,
    })
    showToast(`${tUi('ui.opening_in')} ${res.player}`, 'info')
    return true
  } catch (err) {
    showToast(
      err instanceof Error ? err.message : 'Impossible d’ouvrir le lecteur externe.',
      'error',
    )
    return false
  }
}

async function playEpisode(ep: Episode) {
  if (!detail.value) return
  if (playerStore.prefersExternal) {
    if (await launchEpisodeExternal(ep)) return
  }
  const playbackEp = enrichEpisodeForPlayback(ep)
  playerStore.openPlayer(
    detail.value.anime.title,
    detail.value.anime.url,
    detail.value.source,
    playbackEp,
    detail.value.anime.episodes.map(enrichEpisodeForPlayback),
    detail.value.anime.imageUrl || detail.value.anime.backdropUrl || '',
  )
}

async function downloadEp(ep: Episode) {
  if (!detail.value || isEpisodeDownloaded(ep)) return
  const numStr = rowKey(ep)
  downloadingEpisodes.value.add(numStr)
  const targetUrl = ep.downloadPageUrl || ep.playerUrl || detail.value.anime.url
  const subEnabled = isSubEnabled(ep)

  try {
    const res = await downloadStore.startDownload({
      animeName: detail.value.anime.title,
      episodeNumber: ep.number,
      version: ep.version || detail.value.anime.version || '',
      animeUrl: detail.value.anime.url,
      url: targetUrl,
      fileName: episodeFileName(detail.value.anime.title, ep),
      subtitleUrl: ep.subtitleUrl || undefined,
      downloadSubtitles: outputProfile.value ? outputProfile.value.mode !== 'ORIGINAL' : subEnabled,
      outputProfile: outputProfile.value,
      source: detail.value.source,
      selectedQuality: batchQuality.value !== 'auto' ? batchQuality.value : undefined,
    })
    notifyQueued(res.message || `Épisode ${ep.number} ${ep.version || ''} ajouté à la file.`)
  } catch (e: any) {
    showToast(e.message || 'Erreur lors du lancement du téléchargement.', 'error')
  } finally {
    downloadingEpisodes.value.delete(numStr)
  }
}

function promptDeleteDownloaded(ep: Episode) {
  if (deletingEpisodeKey.value) return
  pendingDeleteEpisode.value = ep
}

async function confirmDeleteDownloaded() {
  const ep = pendingDeleteEpisode.value
  if (!ep || !detail.value || deletingEpisodeKey.value) return
  const key = rowKey(ep)
  deletingEpisodeKey.value = key
  const taskId = resolvedDownloadTaskId(ep)
  const ver = ep.version || detail.value.anime.version || ''
  try {
    const res = await api.deleteDownloadedEpisode({
      taskId: taskId != null ? String(taskId) : undefined,
      animeUrl: detail.value.anime.url,
      animeName: detail.value.anime.title,
      episodeUrl: ep.downloadPageUrl || ep.playerUrl || '',
      episodeNumber: Number(ep.number),
      version: ver,
      source: detail.value.source,
      season: episodeSeason(ep) || undefined,
    })
    ep.isDownloaded = false
    ep.downloadTaskId = null
    if (Array.isArray(detail.value.downloadedEpisodes)) {
      detail.value.downloadedEpisodes = detail.value.downloadedEpisodes.filter(
        (item) => String(item) !== String(ep.number) && String(item) !== `${ep.number}-${ver}`,
      )
    }
    detail.value.downloadedCount = detail.value.anime.episodes.filter((item) =>
      isEpisodeDownloaded(item),
    ).length
    const removedSet = new Set((res.removedTaskIds || []).map((id) => String(id)))
    if (taskId != null) removedSet.add(String(taskId))
    downloadStore.tasks = downloadStore.tasks.filter((t) => !removedSet.has(String(t.id)))
    void downloadStore.fetchTasks()
    if (
      playerStore.isOpen &&
      playerStore.isDownloaded &&
      playerStore.currentEpisode &&
      Number(playerStore.currentEpisode.number) === Number(ep.number) &&
      (playerStore.currentEpisode.version || '') === (ep.version || '')
    ) {
      playerStore.closePlayer()
    }
    pendingDeleteEpisode.value = null
    showToast('Épisode téléchargé supprimé.', 'success')
  } catch (err) {
    showToast(
      err instanceof Error ? err.message : 'Impossible de supprimer l’épisode téléchargé.',
      'error',
    )
  } finally {
    deletingEpisodeKey.value = null
  }
}

function previewBatch(targetEps: Episode[]) {
  const eligible = targetEps.filter((ep) => !isEpisodeDownloaded(ep))
  if (!detail.value || !eligible.length || isBatchDownloading.value) return
  pendingBatch.value = {
    animeName: detail.value.anime.title,
    source: detail.value.source,
    preferredQuality: batchQuality.value !== 'auto' ? batchQuality.value : undefined,
    episodes: eligible.map((ep) => ({
      number: ep.number,
      version: ep.version || detail.value!.anime.version || '',
      animeUrl: detail.value!.anime.url,
      url: ep.downloadPageUrl || ep.playerUrl || detail.value!.anime.url,
      title: ep.title,
      isStandalone: ep.isStandalone,
      preserveTitle: ep.preserveTitle,
      fileName: episodeFileName(detail.value!.anime.title, ep),
      subtitleUrl: ep.subtitleUrl || undefined,
      downloadSubtitles: outputProfile.value
        ? outputProfile.value.mode !== 'ORIGINAL'
        : isSubEnabled(ep),
      outputProfile: outputProfile.value,
    })),
  }
}
function downloadSelectedEpisodes() {
  previewBatch(
    detail.value?.anime.episodes.filter(
      (ep) => !isEpisodeDownloaded(ep) && selectedEpisodes.value.has(rowKey(ep)),
    ) || [],
  )
}
async function confirmBatchDownload() {
  if (!pendingBatch.value || isBatchDownloading.value) return
  const request = pendingBatch.value
  isBatchDownloading.value = true
  try {
    const response = await downloadStore.startBatchDownload(request)
    notifyQueued(response.message || `${request.episodes.length} épisode(s) ajoutés à la file.`)
    pendingBatch.value = null
    selectedEpisodes.value.clear()
  } catch (error) {
    showToast(
      error instanceof Error ? error.message : 'Impossible de lancer ce téléchargement.',
      'error',
    )
  } finally {
    isBatchDownloading.value = false
  }
}
function triggerBatchPreset(mode: string) {
  isBatchMenuOpen.value = false
  const all = [...filteredEpisodes.value]
    .filter((ep) => !isEpisodeDownloaded(ep))
    .sort((a, b) => Number(a.number) - Number(b.number))
  let targets: Episode[] = []
  if (mode.startsWith('next-'))
    targets = all.filter((ep) => !isWatched(ep)).slice(0, Number(mode.slice(5)))
  else if (mode === 'unwatched') targets = all.filter((ep) => !isWatched(ep))
  else if (mode === 'not-downloaded' || mode === 'all') targets = all
  if (!targets.length) {
    showToast('Aucun épisode correspondant à télécharger.')
    return
  }
  previewBatch(targets)
}

async function toggleFav() {
  if (!detail.value) return
  try {
    const res = await libraryStore.toggleFavorite({
      url: detail.value.anime.url,
      title: detail.value.anime.title,
      imageUrl: detail.value.anime.imageUrl,
      source: detail.value.source,
      autoDownload: detail.value.autoDownload,
      autoDownloadVersion:
        versionFilter.value || (episodeVersions.value.length === 1 ? episodeVersions.value[0] : ''),
    })
    detail.value.isFavorite = res.isFavorite
  } catch (error) {
    showToast(
      error instanceof Error ? error.message : 'Impossible de modifier la bibliothèque.',
      'error',
    )
  }
}

async function toggleAutoDl() {
  if (!detail.value || detail.value.source === 'local') return
  const newAuto = !detail.value.autoDownload
  try {
    await libraryStore.toggleAutoDownload(
      detail.value.anime.url,
      detail.value.autoDownload,
      newAuto
        ? {
            ...(versionFilter.value ? { autoDownloadVersion: versionFilter.value } : {}),
            ...(batchQuality.value !== 'auto' ? { autoDownloadQuality: batchQuality.value } : {}),
            ...(batchSubtitles.value ? { autoDownloadSubtitles: true } : {}),
          }
        : {},
    )
    detail.value.autoDownload = newAuto
  } catch {
    /* The store reports the error and restores its state. */
  }
}

async function markAll(watched: boolean) {
  if (!detail.value) return
  isOverflowMenuOpen.value = false
  for (const ep of filteredEpisodes.value) {
    await libraryStore.markWatched(
      detail.value.anime.url,
      ep.number,
      watched,
      ep.version || detail.value.anime.version || '',
      detail.value.anime.title,
    )
    ep.isWatched = watched
  }
  detail.value.watchedEpisodes = watched
    ? detail.value.anime.episodes.map(
        (e) => `${e.number}-${e.version || detail.value!.anime.version || ''}`,
      )
    : []
}
</script>

<style scoped>
.batch-options {
  min-width: 0;
  max-width: 100%;
}
.batch-options > select {
  min-width: 0;
  max-width: 100%;
}
.tachiyomi-container {
  display: flex;
  flex-direction: column;
  position: relative;
  padding-bottom: 60px;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  overflow-x: clip;
}

.tachiyomi-container > * {
  min-width: 0;
  max-width: 100%;
}

.tachiyomi-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 16px;
  min-width: 0;
  max-width: 100%;
}

.tachiyomi-topbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  flex: 1 1 auto;
}

.tachiyomi-back-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-pill);
  background: var(--panel-subtle);
  border: 1px solid var(--line);
  color: var(--text);
}

.tachiyomi-topbar-title {
  font-size: 20px;
  font-weight: 800;
  margin: 0;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tachiyomi-topbar-actions {
  position: relative;
  display: flex;
  gap: 8px;
}

.tachiyomi-menu-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.tachiyomi-bar-btn {
  width: 38px;
  height: 38px;
  border-radius: var(--radius-pill);
  background: var(--panel-subtle);
  border: 1px solid var(--line);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.tachiyomi-popup-menu {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  min-width: 220px;
  background: var(--panel-strong);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  z-index: 100;
  padding: 6px;
}

.tachiyomi-menu-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  border: none;
  background: none;
  color: var(--text);
  font-size: 14px;
  border-radius: var(--radius-sm);
  text-align: left;
  cursor: pointer;
}

.tachiyomi-menu-item:hover {
  background: var(--panel-subtle);
  color: var(--accent);
}

.tachiyomi-menu-divider {
  height: 1px;
  background: var(--line);
  margin: 4px 0;
}

.anikku-detail-root {
  display: flex;
  flex-direction: column;
  width: 100%;
  min-width: 0;
}

/* Deeply blended Anikku full-bleed hero */
.anikku-hero-bleed {
  position: relative;
  margin: -12px -12px 0;
  padding: 18px 16px 10px;
  overflow: hidden;
  background: transparent;
}

.anikku-hero-bleed::before {
  content: '';
  position: absolute;
  inset: -24px -16px -40px;
  background-image: var(--hero-bg-img, none);
  background-size: cover;
  background-position: center 22%;
  background-repeat: no-repeat;
  filter: blur(18px) saturate(1.12);
  transform: scale(1.06);
  opacity: var(--hero-backdrop-opacity, 0.34);
  pointer-events: none;
  z-index: 0;
}

.anikku-hero-bleed::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(
    180deg,
    color-mix(in srgb, var(--bg) 35%, transparent) 0%,
    color-mix(in srgb, var(--bg) 68%, transparent) 52%,
    var(--bg) 100%
  );
  pointer-events: none;
  z-index: 1;
}

.anikku-hero-row {
  position: relative;
  z-index: 2;
  display: flex;
  gap: 16px;
  align-items: flex-end;
}

.anikku-cover-wrap {
  position: relative;
  flex-shrink: 0;
  width: 112px;
}

.anikku-cover-edit-btn {
  position: absolute;
  right: 6px;
  bottom: 6px;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.28);
  background: rgba(10, 14, 24, 0.78);
  color: #f8fafc;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  backdrop-filter: blur(4px);
  transition:
    background 0.14s ease,
    transform 0.14s ease;
}

.anikku-cover-edit-btn:hover {
  background: var(--accent);
  color: var(--accent-ink, #0b1020);
  transform: scale(1.06);
}

.anikku-cover {
  width: 100%;
  aspect-ratio: 2 / 3;
  border-radius: 10px;
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.38);
  object-fit: cover;
  background: var(--surface);
  display: block;
}

.anikku-cover-placeholder {
  width: 100%;
  aspect-ratio: 2 / 3;
  border-radius: 10px;
  background: var(--surface);
  border: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  font-weight: 800;
  color: var(--accent);
}

.anikku-meta {
  flex: 1 1 0;
  min-width: 0;
  padding-bottom: 2px;
}

.anikku-main-title {
  font-size: 21px;
  font-weight: 800;
  line-height: 1.2;
  margin: 0 0 8px;
  color: var(--text);
  overflow-wrap: anywhere;
}

.anikku-meta-line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
  color: color-mix(in srgb, var(--text) 78%, var(--muted));
  margin-top: 3px;
  line-height: 1.3;
}

.anikku-meta-icon {
  color: var(--muted);
  flex-shrink: 0;
}

.anikku-actions-strip {
  position: relative;
  z-index: 2;
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 4px;
  margin-top: 14px;
}

.anikku-action-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  gap: 5px;
  padding: 6px 4px;
  background: transparent;
  border: none;
  border-radius: 10px;
  color: color-mix(in srgb, var(--text) 72%, var(--muted));
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.2;
  text-align: center;
  text-decoration: none;
  cursor: pointer;
  transition:
    color 0.15s ease,
    background 0.15s ease;
}

.anikku-action-btn:hover:not(.anikku-action-static) {
  background: color-mix(in srgb, var(--text) 6%, transparent);
  color: var(--text);
}

.anikku-action-btn.active {
  color: var(--accent);
}

.anikku-action-btn svg {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
}

.anikku-action-static {
  cursor: default;
}

/* Anikku Synopsis with gradient fade + centered chevron */
.anikku-synopsis-section {
  padding: 4px 2px 6px;
}

.anikku-synopsis-wrap {
  position: relative;
  cursor: pointer;
}

.anikku-synopsis-text {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.5;
  color: color-mix(in srgb, var(--text) 82%, var(--muted));
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  padding-bottom: 18px;
}

.anikku-synopsis-wrap:not(.expanded)::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 16px;
  height: 26px;
  background: linear-gradient(180deg, transparent 0%, var(--bg) 100%);
  pointer-events: none;
}

.anikku-synopsis-wrap.expanded .anikku-synopsis-text {
  display: block;
  -webkit-line-clamp: unset;
  padding-bottom: 22px;
}

.anikku-synopsis-toggle {
  position: absolute;
  left: 50%;
  bottom: 0;
  transform: translateX(-50%);
  border: none;
  background: transparent;
  color: var(--accent);
  padding: 2px 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.anikku-synopsis-toggle svg {
  transition: transform 0.2s ease;
}

.anikku-synopsis-toggle svg.rotated {
  transform: rotate(180deg);
}

.anikku-genres-section {
  padding: 4px 0 12px;
  border-bottom: 1px solid var(--line);
}

.tachiyomi-tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.tachiyomi-tag {
  font-size: 12px;
  background: var(--panel-subtle);
  border: 1px solid var(--line);
  padding: 4px 10px;
  border-radius: 8px;
  color: var(--text);
}

/* Episodes section */
.anikku-episodes-section {
  margin-top: 12px;
}

.anikku-ep-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.anikku-ep-count {
  margin: 0;
  font-size: 15.5px;
  font-weight: 700;
  color: var(--text);
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
}

.anikku-ep-watched-meta {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--muted);
}

.anikku-ep-head-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.anikku-mini-icon-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.anikku-mini-icon-btn:hover,
.anikku-mini-icon-btn.active {
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 12%, transparent);
}

.anikku-ep-search-row {
  margin-bottom: 10px;
}

.anikku-ep-search-input {
  width: 100%;
  height: 36px;
  font-size: 13px;
}

/* Ultra-compact batch/format/subtitles bar */
.compact-batch-toolbar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
  padding: 8px 10px;
  background: color-mix(in srgb, var(--panel) 72%, transparent);
  border: 1px solid var(--line);
  border-radius: 12px;
}

.compact-batch-controls {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  min-width: 0;
}

.compact-select {
  height: 30px;
  padding: 2px 8px;
  font-size: 12px;
  border-radius: 8px;
  min-width: 0;
}

.compact-quality-select {
  width: auto;
}

.compact-profile-slot {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
}

.compact-profile-slot :deep(.output-profile),
.compact-profile-slot :deep(.output-profile-choice) {
  display: inline-flex;
  flex-direction: row;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  width: auto;
  min-width: 0;
  max-width: 100%;
}

.compact-profile-slot :deep(.output-profile-choice > span) {
  display: none;
}

.compact-profile-slot :deep(.output-profile select),
.compact-profile-slot :deep(select),
.compact-profile-slot :deep(button) {
  width: auto;
  max-width: 168px;
  height: 30px;
  min-height: 30px;
  padding: 2px 8px;
  font-size: 12px;
  border-radius: 8px;
}

.compact-sub-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 30px;
  padding: 0 9px;
  border-radius: 8px;
  border: 1px solid var(--line);
  background: var(--panel-subtle);
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  user-select: none;
}

.compact-sub-toggle input {
  position: absolute;
  opacity: 0;
  width: 0;
  height: 0;
  pointer-events: none;
}

.compact-sub-toggle.active {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 16%, transparent);
  color: var(--accent);
}

.compact-cc-tag {
  font-size: 10.5px;
  font-weight: 800;
  padding: 1px 4px;
  border-radius: 4px;
  border: 1px solid currentColor;
  line-height: 1.1;
}

.compact-batch-select-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.compact-select-pills {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}

.compact-pill-btn {
  height: 26px;
  padding: 0 9px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--panel-subtle);
  color: var(--text);
  font-size: 11.5px;
  font-weight: 500;
  cursor: pointer;
}

.compact-pill-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.compact-batch-download {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.compact-selected-count {
  font-size: 11.5px;
  color: var(--muted);
  white-space: nowrap;
}

.compact-dl-btn {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
  gap: 5px;
}

/* Anikku Episode List */
.episode-list.anikku-episode-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  background: transparent;
  border: none;
}

.anikku-ep-item {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 10px 6px;
  border-radius: 12px;
  cursor: pointer;
  transition: background 0.15s ease;
  min-width: 0;
}

.anikku-ep-item:hover {
  background: color-mix(in srgb, var(--text) 5%, transparent);
}

.anikku-ep-item.is-selected {
  background: color-mix(in srgb, var(--accent) 12%, transparent);
}

.anikku-ep-top {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.anikku-ep-thumb-col {
  flex-shrink: 0;
  width: 132px;
}

.anikku-ep-thumb-wrap {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  border-radius: 8px;
  overflow: hidden;
  background: var(--panel-strong);
}

.anikku-ep-thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.anikku-ep-thumb-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 800;
  color: var(--muted);
  background: var(--panel-subtle);
}

.anikku-ep-check-overlay {
  position: absolute;
  top: 4px;
  left: 4px;
  width: 24px;
  height: 24px;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.56);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.anikku-ep-check-overlay.is-disabled,
.anikku-ep-check-inline.is-disabled {
  opacity: 0.35;
  pointer-events: none;
}

.anikku-ep-check-inline {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding-top: 2px;
  cursor: pointer;
}

.anikku-ep-item .episode-check {
  width: 15px;
  height: 15px;
  accent-color: var(--accent);
  margin: 0;
  cursor: pointer;
}

.anikku-ep-info {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.anikku-ep-title {
  margin: 0;
  font-size: 14.5px;
  font-weight: 600;
  line-height: 1.28;
  color: var(--text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.anikku-ep-item.ep-watched .anikku-ep-title,
.anikku-ep-item.ep-watched .anikku-ep-synopsis {
  opacity: 0.58;
}

.anikku-ep-synopsis {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
  color: var(--muted);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.anikku-ep-synopsis.expanded {
  display: block;
  -webkit-line-clamp: unset;
  overflow: visible;
}

.anikku-ep-synopsis-wrap {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
}

.anikku-ep-synopsis-more {
  border: none;
  background: transparent;
  padding: 0;
  font-size: 11px;
  font-weight: 600;
  color: var(--accent);
  cursor: pointer;
}

.anikku-ep-synopsis-more:hover {
  text-decoration: underline;
}

.anikku-ep-duration {
  position: absolute;
  right: 5px;
  bottom: 5px;
  padding: 1px 5px;
  border-radius: 5px;
  background: rgba(6, 10, 20, 0.78);
  color: #f8fafc;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.3;
  pointer-events: none;
}

.anikku-ep-thumb.is-spoiler-blur {
  filter: blur(10px) brightness(0.75);
  transform: scale(1.08);
}

.anikku-ep-spoiler-box {
  position: relative;
  display: flex;
  align-items: center;
  min-height: 26px;
}

.anikku-ep-spoiler-blurred {
  font-size: 12px;
  line-height: 1.35;
  color: var(--muted);
  filter: blur(5px);
  user-select: none;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  opacity: 0.45;
}

.anikku-ep-spoiler-btn {
  position: absolute;
  left: 0;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--line));
  background: color-mix(in srgb, var(--panel) 92%, transparent);
  color: var(--text);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.anikku-ep-spoiler-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.anikku-ep-synopsis-skeleton {
  height: 11px;
  width: 78%;
  max-width: 340px;
  border-radius: 6px;
  background: linear-gradient(
    90deg,
    color-mix(in srgb, var(--text) 7%, transparent) 25%,
    color-mix(in srgb, var(--text) 14%, transparent) 50%,
    color-mix(in srgb, var(--text) 7%, transparent) 75%
  );
  background-size: 200% 100%;
  animation: epMetaShimmer 1.3s ease-in-out infinite;
}

@keyframes epMetaShimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}

.anikku-ep-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
}

.anikku-ep-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
  min-width: 0;
  font-size: 12px;
  color: var(--muted);
}

.anikku-unread-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
  flex-shrink: 0;
}

.anikku-ep-ver {
  font-weight: 600;
  color: var(--muted);
}

.anikku-ep-downloaded-tag {
  color: var(--accent);
  font-weight: 600;
}

.anikku-ep-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.anikku-cc-btn {
  height: 24px;
  padding: 0 7px;
  border-radius: 6px;
  border: 1px solid var(--line-strong, var(--line));
  background: transparent;
  color: var(--muted);
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 0.03em;
  cursor: pointer;
  transition: all 0.15s ease;
}

.anikku-cc-btn.active {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 18%, transparent);
  color: var(--accent);
}

.anikku-circle-action {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  cursor: pointer;
}

.anikku-circle-action svg {
  width: 24px;
  height: 24px;
}

.anikku-circle-action.is-downloaded {
  color: #34d399;
  cursor: default;
}

.anikku-delete-action {
  color: var(--danger, #f87171);
  width: 26px;
  height: 26px;
}

.anikku-delete-action:hover {
  background: color-mix(in srgb, var(--danger, #f87171) 14%, transparent);
}

/* Anikku 3-Tab Filter / Sort / Display Bottom Sheet */
.anikku-sheet-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1250;
  background: rgba(0, 0, 0, 0.52);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.anikku-sheet {
  width: 100%;
  max-width: 520px;
  background: var(--panel-strong, var(--panel));
  border-top-left-radius: 22px;
  border-top-right-radius: 22px;
  border: 1px solid var(--line);
  border-bottom: none;
  padding: 8px 0 calc(16px + env(safe-area-inset-bottom, 0px));
  box-shadow: 0 -10px 34px rgba(0, 0, 0, 0.45);
  transition: transform 0.16s ease;
}

.anikku-sheet-handle {
  width: 38px;
  height: 4px;
  border-radius: 999px;
  background: var(--line-strong, var(--line));
  margin: 0 auto 8px;
}

.anikku-sheet-tabs {
  display: flex;
  align-items: center;
  border-bottom: 1px solid var(--line);
  padding: 0 8px;
}

.anikku-sheet-tab {
  flex: 1;
  position: relative;
  border: none;
  background: transparent;
  color: var(--muted);
  font-size: 14px;
  font-weight: 600;
  padding: 12px 8px;
  cursor: pointer;
}

.anikku-sheet-tab.active {
  color: var(--accent);
}

.anikku-sheet-tab.active::after {
  content: '';
  position: absolute;
  left: 22%;
  right: 22%;
  bottom: 0;
  height: 3px;
  border-radius: 3px 3px 0 0;
  background: var(--accent);
}

.anikku-sheet-reset-btn {
  width: 36px;
  height: 36px;
  border: none;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.anikku-sheet-body {
  padding: 10px 18px 6px;
  max-height: 62dvh;
  overflow-y: auto;
}

.anikku-sheet-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.anikku-sheet-check-row,
.anikku-sheet-radio-row,
.anikku-sheet-sort-row {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 46px;
  padding: 6px 4px;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: 15px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  width: 100%;
}

.anikku-sheet-check-row input,
.anikku-sheet-radio-row input {
  width: 18px;
  height: 18px;
  accent-color: var(--accent);
  margin: 0;
  cursor: pointer;
}

.anikku-sort-arrow {
  width: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--accent);
  flex-shrink: 0;
}

.anikku-sheet-sort-row.active {
  color: var(--text);
  font-weight: 600;
}

.anikku-sheet-divider {
  height: 1px;
  background: var(--line);
  margin: 6px 0;
}

@media (max-width: 640px) {
  .tachiyomi-topbar {
    margin-bottom: 4px;
  }

  .tachiyomi-topbar-title {
    font-size: 17px;
  }

  .anikku-hero-bleed {
    margin: -10px -12px 0;
    padding: 12px 14px 8px;
  }

  .anikku-hero-row {
    gap: 12px;
  }

  .anikku-cover-wrap {
    width: 96px;
  }

  .anikku-main-title {
    font-size: 18.5px;
    margin-bottom: 5px;
  }

  .anikku-meta-line {
    font-size: 12px;
  }

  .anikku-actions-strip {
    margin-top: 10px;
  }

  .compact-batch-toolbar {
    padding: 7px 8px;
    gap: 6px;
  }

  .compact-sub-text {
    display: none;
  }

  .anikku-ep-thumb-col {
    width: 118px;
  }

  .anikku-ep-title {
    font-size: 13.5px;
  }

  .anikku-ep-synopsis {
    font-size: 11.5px;
    -webkit-line-clamp: 3;
  }
}

.loading-state,
.error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  color: var(--muted);
  text-align: center;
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

.tachiyomi-bar-btn.is-spinning svg {
  animation: spin 0.8s linear infinite;
}

.tachiyomi-cache-line {
  font-size: 12px;
  opacity: 0.9;
}

.detail-related-section {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.detail-related-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.detail-related-carousel,
.detail-seasons-carousel {
  display: flex;
  gap: 12px;
  overflow-x: auto;
  padding-bottom: 6px;
  scrollbar-width: thin;
}
.detail-related-card {
  width: 112px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  text-decoration: none;
  color: var(--text);
}
.detail-related-card-grid {
  width: 100%;
}
.detail-related-cover {
  position: relative;
  width: 100%;
  aspect-ratio: 2 / 3;
  border-radius: 12px;
  overflow: hidden;
  background: var(--panel-strong);
  border: 1px solid var(--line);
}
.detail-related-cover.is-in-library img {
  opacity: 0.52;
}
.detail-related-lib-badge {
  position: absolute;
  top: 5px;
  left: 5px;
  max-width: calc(100% - 10px);
  padding: 2px 6px;
  border-radius: 6px;
  background: var(--accent);
  color: var(--accent-ink, #0b1020);
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.4);
}
.detail-related-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.detail-related-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  color: var(--muted);
}
.detail-related-title {
  font-size: 0.82rem;
  font-weight: 500;
  line-height: 1.25;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.detail-recs-btn {
  width: 100%;
  margin-top: 10px;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  padding-right: 16px;
  gap: 8px;
  border-radius: 12px;
}
.detail-season-card {
  position: relative;
  width: 152px;
  aspect-ratio: 3 / 4;
  flex-shrink: 0;
  border-radius: 14px;
  overflow: hidden;
  border: 2px solid var(--line);
  background: var(--panel-strong);
  text-decoration: none;
  color: #fff;
}
.detail-season-card.active {
  border-color: var(--accent);
}
.detail-season-card img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.detail-season-scrim {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(0, 0, 0, 0.12) 0%, rgba(0, 0, 0, 0.84) 100%);
  padding: 10px;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  gap: 4px;
}
.detail-season-pill {
  align-self: flex-start;
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.65);
  font-size: 0.72rem;
  font-weight: 600;
}
.detail-season-title {
  font-size: 0.84rem;
  line-height: 1.25;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.detail-recs-overlay {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.detail-recs-sheet {
  width: 100%;
  max-width: 680px;
  max-height: 85vh;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 20px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.detail-recs-sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
}
.detail-recs-sheet-header h3 {
  margin: 0;
  font-size: 1rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detail-recs-grid {
  padding: 16px;
  overflow-y: auto;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(112px, 1fr));
  gap: 12px;
}
</style>
