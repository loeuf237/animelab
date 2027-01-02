<template>
  <div
    v-if="playerStore.isOpen"
    class="player-overlay"
    :class="{ 'is-desktop-pip': isDesktopPip }"
    @click.self="!isDesktopPip && closePlayerCleanly()"
  >
    <div
      ref="modalRef"
      class="player-modal glass-panel"
      :class="{
        'is-fullscreen': isFullscreen,
        'is-desktop-pip': isDesktopPip,
        'controls-hidden': (isFullscreen || isDesktopPip) && !controlsVisible && isPlaying,
      }"
      :style="subtitleCssVars"
      @pointermove="onModalPointerMove"
    >
      <!-- Compact floating top controls when in Desktop Native PiP mode -->
      <div
        v-if="isDesktopPip"
        class="desktop-pip-topbar"
        :class="{ 'is-visible': controlsVisible || !isPlaying }"
        @pointerdown.stop
        @pointermove.stop
        @pointerup.stop
        @click.stop
        @dblclick.stop
      >
        <span class="desktop-pip-title">{{ tx(playerStore.animeTitle) }}</span>
        <div class="desktop-pip-actions">
          <button
            type="button"
            class="desktop-pip-btn"
            data-testid="player-pip-restore-btn"
            :title="$t('ui.player_exit_pip')"
            :aria-label="$t('ui.player_exit_pip')"
            @click="togglePictureInPicture"
          >
            <Maximize :size="15" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="desktop-pip-btn"
            :title="$t('ui.close_escape')"
            :aria-label="$t('ui.close_escape')"
            @click="closePlayerCleanly"
          >
            <X :size="15" aria-hidden="true" />
          </button>
        </div>
      </div>

      <!-- Player Header -->
      <div
        v-if="!isDesktopPip"
        class="player-header"
        :class="{ 'is-fullscreen-hidden': isFullscreen && !controlsVisible && isPlaying }"
      >
        <div class="header-info">
          <div class="header-title-row">
            <h2 class="anime-title">{{ tx(playerStore.animeTitle) }}</h2>
            <span
              v-if="playerStore.isDownloaded"
              class="local-badge"
              :title="$t('ui.file_available_on_disk')"
            >
              <HardDrive :size="13" aria-hidden="true" />
              <span>Local</span>
            </span>
            <span v-if="localMediaSummary" class="mkv-tracks-pill" data-testid="player-media-pill">
              {{ localMediaSummary }}
            </span>
          </div>
          <span class="episode-title">
            <template
              v-if="
                (playerStore.currentEpisode?.isStandalone ||
                  playerStore.currentEpisode?.preserveTitle) &&
                playerStore.currentEpisode?.title
              "
            >
              {{ tx(playerStore.currentEpisode.title) }}
            </template>
            <template v-else>
              {{ $t('ui.episode') }} {{ tx(playerStore.currentEpisode?.number) }} -
              {{
                playerStore.currentEpisode?.title
                  ? tx(playerStore.currentEpisode.title)
                  : 'Streaming'
              }}
            </template>
          </span>
        </div>

        <!-- Controls: Discreet Info, Tracks/Settings Popover, System/External Player & Close -->
        <div class="header-actions">
          <button
            type="button"
            class="btn-icon player-info-btn"
            :class="{ active: isInfoPanelOpen }"
            data-testid="player-info-btn"
            :aria-expanded="isInfoPanelOpen"
            :title="$t('ui.player_media_info')"
            :aria-label="$t('ui.player_media_info')"
            @click.stop="toggleMediaInfoPanel"
          >
            <Info :size="16" aria-hidden="true" />
          </button>

          <div class="tracks-trigger-wrap" @click.stop>
            <button
              type="button"
              class="btn btn-secondary btn-sm player-tracks-btn"
              :class="{ active: isTracksSheetOpen }"
              data-testid="player-tracks-btn"
              :aria-expanded="isTracksSheetOpen"
              :title="$t('ui.audio_and_subtitles')"
              @click="isTracksSheetOpen = !isTracksSheetOpen"
            >
              <Subtitles :size="15" aria-hidden="true" />
              <span class="player-tracks-label">{{ tracksButtonSummary }}</span>
              <ChevronDown :size="14" class="player-tracks-caret" aria-hidden="true" />
            </button>
          </div>

          <button
            v-if="playerStore.canLaunchExternal && playerStore.currentEpisode"
            type="button"
            class="btn btn-secondary btn-sm player-external-btn"
            :disabled="
              playerStore.externalLaunching || (!playerStore.videoUrl && !playerStore.isDownloaded)
            "
            :title="$t('ui.open_in_external_player')"
            :aria-label="$t('ui.open_in_external_player')"
            @click="openInExternalPlayer"
          >
            <ExternalLink :size="15" aria-hidden="true" />
            <span class="player-external-label">{{ externalPlayerButtonLabel }}</span>
          </button>

          <button
            type="button"
            class="btn-icon player-close-btn"
            :title="$t('ui.close_escape')"
            :aria-label="$t('ui.close_escape')"
            @click="closePlayerCleanly"
          >
            <X :size="18" aria-hidden="true" />
          </button>
        </div>
      </div>

      <!-- Discreet File & Media Info Popover -->
      <div
        v-if="isInfoPanelOpen"
        class="media-info-backdrop"
        data-testid="player-info-backdrop"
        @click.self="isInfoPanelOpen = false"
      >
        <aside
          class="media-info-panel"
          role="dialog"
          aria-modal="false"
          :aria-label="$t('ui.player_media_info')"
          data-testid="player-info-panel"
          @click.stop
        >
          <header class="media-info-head">
            <div class="media-info-title">
              <Info :size="14" aria-hidden="true" />
              <h3>{{ $t('ui.player_media_info') }}</h3>
            </div>
            <button
              type="button"
              class="media-info-close"
              :aria-label="$t('ui.close')"
              @click="isInfoPanelOpen = false"
            >
              <X :size="14" aria-hidden="true" />
            </button>
          </header>

          <div v-if="mediaInfoLoading" class="media-info-loading">
            {{ $t('ui.loading') }}
          </div>
          <dl v-else class="media-info-grid">
            <div v-if="displayInfoName" class="media-info-row">
              <dt>{{ $t('ui.player_info_name') }}</dt>
              <dd data-testid="player-info-name">{{ displayInfoName }}</dd>
            </div>
            <div v-if="displayInfoLocation" class="media-info-row">
              <dt>{{ $t('ui.player_info_location') }}</dt>
              <dd class="media-info-path-cell">
                <code data-testid="player-info-location">{{ displayInfoLocation }}</code>
                <button
                  type="button"
                  class="media-info-copy-btn"
                  :title="locationCopied ? $t('ui.player_info_copied') : $t('ui.copy')"
                  :aria-label="locationCopied ? $t('ui.player_info_copied') : $t('ui.copy')"
                  @click="copyMediaLocation"
                >
                  <Check v-if="locationCopied" :size="12" aria-hidden="true" />
                  <Copy v-else :size="12" aria-hidden="true" />
                </button>
              </dd>
            </div>
            <div v-if="displayInfoCreated" class="media-info-row">
              <dt>{{ $t('ui.player_info_created') }}</dt>
              <dd data-testid="player-info-created">{{ displayInfoCreated }}</dd>
            </div>
            <div v-if="displayInfoSize" class="media-info-row">
              <dt>{{ $t('ui.player_info_size') }}</dt>
              <dd data-testid="player-info-size">{{ displayInfoSize }}</dd>
            </div>
            <div v-if="displayInfoResolution" class="media-info-row">
              <dt>{{ $t('ui.player_info_resolution') }}</dt>
              <dd data-testid="player-info-resolution">{{ displayInfoResolution }}</dd>
            </div>
            <div v-if="displayInfoDuration" class="media-info-row">
              <dt>{{ $t('ui.player_info_duration') }}</dt>
              <dd data-testid="player-info-duration">{{ displayInfoDuration }}</dd>
            </div>
            <div v-if="displayInfoCodecs" class="media-info-row">
              <dt>{{ $t('ui.player_info_codecs') }}</dt>
              <dd data-testid="player-info-codecs">{{ displayInfoCodecs }}</dd>
            </div>
          </dl>
        </aside>
      </div>

      <!-- Tracks, Subtitles, Speed & Quality Panel (Desktop Popover / Mobile Material 3 Bottom Sheet) -->
      <div
        v-if="isTracksSheetOpen"
        class="tracks-sheet-backdrop"
        data-testid="player-tracks-backdrop"
        @click.self="isTracksSheetOpen = false"
      >
        <div
          class="tracks-sheet-panel"
          role="dialog"
          aria-modal="false"
          :aria-label="$t('ui.audio_and_subtitles')"
          data-testid="player-tracks-sheet"
          :style="tracksSheetStyle"
          @click.stop
          @touchstart.passive="onTracksTouchStart"
          @touchmove.passive="onTracksTouchMove"
          @touchend="onTracksTouchEnd"
          @touchcancel="onTracksTouchEnd"
        >
          <div class="tracks-sheet-handle" aria-hidden="true"></div>
          <div class="tracks-sheet-header">
            <div class="tracks-sheet-title-wrap">
              <SlidersHorizontal :size="15" aria-hidden="true" />
              <h3>{{ $t('ui.audio_and_subtitles') }}</h3>
            </div>
            <button
              type="button"
              class="tracks-sheet-close"
              :aria-label="$t('ui.close')"
              @click="isTracksSheetOpen = false"
            >
              <X :size="16" aria-hidden="true" />
            </button>
          </div>

          <div class="tracks-sheet-body">
            <!-- Audio Tracks -->
            <section v-if="playerStore.audioTracks.length > 0" class="tracks-section">
              <div class="tracks-section-title">
                <Volume2 :size="14" aria-hidden="true" />
                <span>{{ $t('ui.audio_tracks') }}</span>
              </div>
              <div class="tracks-list">
                <button
                  v-for="track in playerStore.audioTracks"
                  :key="playbackTrackKey(track)"
                  type="button"
                  class="track-option-row"
                  :class="{ active: playerStore.selectedAudio === playbackTrackKey(track) }"
                  :data-testid="`audio-track-option-${track.audioIndex ?? playbackTrackKey(track)}`"
                  @click="selectAudioTrack(track)"
                >
                  <span class="track-option-main">
                    <span class="track-option-label">{{ track.label || track.srclang }}</span>
                    <span v-if="track.codec" class="track-meta-chip">
                      {{ track.codec.toUpperCase()
                      }}{{
                        track.channels
                          ? ` ${track.channels === 6 ? '5.1' : `${track.channels}.0`}`
                          : ''
                      }}
                    </span>
                  </span>
                  <Check
                    v-if="playerStore.selectedAudio === playbackTrackKey(track)"
                    :size="16"
                    class="track-check-icon"
                    aria-hidden="true"
                  />
                </button>
              </div>
            </section>

            <!-- Subtitles -->
            <section v-if="playerStore.subtitles.length > 0" class="tracks-section">
              <div class="tracks-section-title">
                <Subtitles :size="14" aria-hidden="true" />
                <span>{{ $t('ui.subtitles') }}</span>
              </div>
              <div class="tracks-list">
                <button
                  type="button"
                  class="track-option-row"
                  :class="{ active: !playerStore.selectedSubtitle }"
                  data-testid="subtitle-track-off"
                  @click="selectSubtitleTrack(null)"
                >
                  <span class="track-option-label">{{ $t('ui.disabled_2') }}</span>
                  <Check
                    v-if="!playerStore.selectedSubtitle"
                    :size="16"
                    class="track-check-icon"
                    aria-hidden="true"
                  />
                </button>
                <button
                  v-for="(sub, idx) in playerStore.subtitles"
                  :key="sub.src || idx"
                  type="button"
                  class="track-option-row"
                  :class="{ active: playerStore.selectedSubtitle === sub.src }"
                  :data-testid="`subtitle-track-option-${idx}`"
                  @click="selectSubtitleTrack(sub.src)"
                >
                  <span class="track-option-main">
                    <span class="track-option-label">{{
                      sub.label ? tx(sub.label) : $t('ui.french_lang')
                    }}</span>
                    <span v-if="sub.embedded" class="track-meta-chip">
                      {{ (playerStore.container || 'MKV').toUpperCase()
                      }}{{ sub.codec ? ` • ${sub.codec.toUpperCase()}` : '' }}
                    </span>
                  </span>
                  <Check
                    v-if="playerStore.selectedSubtitle === sub.src"
                    :size="16"
                    class="track-check-icon"
                    aria-hidden="true"
                  />
                </button>
              </div>
            </section>

            <!-- Playback Speed -->
            <section class="tracks-section">
              <div class="tracks-section-title">
                <Gauge :size="14" aria-hidden="true" />
                <span>{{ $t('ui.playback_speed') }}</span>
              </div>
              <div class="speed-pills-row">
                <button
                  v-for="rate in PLAYBACK_RATES"
                  :key="rate"
                  type="button"
                  class="speed-pill-btn"
                  :class="{ active: Math.abs(playerStore.playbackRate - rate) < 0.01 }"
                  @click="selectPlaybackRate(rate)"
                >
                  {{ rate }}×
                </button>
              </div>
            </section>

            <!-- Skip Intro & Auto-Play Next (#50) -->
            <section class="tracks-section">
              <div class="tracks-section-title">
                <FastForward :size="14" aria-hidden="true" />
                <span>{{ $t('ui.player_skip_step') }}</span>
              </div>
              <div class="speed-pills-row">
                <button
                  v-for="sec in SKIP_INTRO_PRESETS"
                  :key="sec"
                  type="button"
                  class="speed-pill-btn"
                  :class="{ active: uxPrefs.skipIntroSeconds === sec }"
                  @click="setSkipIntroSeconds(sec)"
                >
                  +{{ sec }}s
                </button>
              </div>
              <label class="sheet-toggle-row">
                <span>{{ $t('ui.player_autoplay_next') }}</span>
                <input
                  type="checkbox"
                  :checked="uxPrefs.autoPlayNext"
                  data-testid="player-autoplay-toggle"
                  @change="toggleAutoPlayNext"
                />
              </label>
            </section>

            <!-- Subtitle Appearance (Auto-scaled to window + -/+ & VLC font) -->
            <section v-if="playerStore.subtitles.length > 0" class="tracks-section">
              <div class="tracks-section-title">
                <Subtitles :size="14" aria-hidden="true" />
                <span>{{ $t('ui.player_subtitle_style') }}</span>
              </div>

              <div class="sub-size-stepper-row">
                <span class="sub-row-label">{{ $t('ui.player_subtitle_size') }}</span>
                <div class="sub-size-stepper">
                  <button
                    type="button"
                    class="speed-pill-btn sub-step-btn"
                    data-testid="player-sub-size-dec"
                    :disabled="uxPrefs.subtitleScalePercent <= SUBTITLE_SCALE_MIN"
                    :title="$t('ui.player_subtitle_size_decrease')"
                    :aria-label="$t('ui.player_subtitle_size_decrease')"
                    @click="stepSubtitleScale(-SUBTITLE_SCALE_STEP)"
                  >
                    −
                  </button>
                  <button
                    type="button"
                    class="speed-pill-btn sub-step-val"
                    :class="{ active: uxPrefs.subtitleScalePercent === 100 }"
                    data-testid="player-sub-size-val"
                    :title="$t('ui.player_subtitle_size_reset')"
                    @click="resetSubtitleScale"
                  >
                    {{ uxPrefs.subtitleScalePercent }}%
                  </button>
                  <button
                    type="button"
                    class="speed-pill-btn sub-step-btn"
                    data-testid="player-sub-size-inc"
                    :disabled="uxPrefs.subtitleScalePercent >= SUBTITLE_SCALE_MAX"
                    :title="$t('ui.player_subtitle_size_increase')"
                    :aria-label="$t('ui.player_subtitle_size_increase')"
                    @click="stepSubtitleScale(SUBTITLE_SCALE_STEP)"
                  >
                    +
                  </button>
                </div>
              </div>

              <div class="speed-pills-row">
                <button
                  v-for="fontOpt in SUBTITLE_FONTS"
                  :key="fontOpt"
                  type="button"
                  class="speed-pill-btn"
                  :class="{ active: uxPrefs.subtitleFont === fontOpt }"
                  :data-testid="`player-sub-font-${fontOpt}`"
                  @click="setSubtitleFont(fontOpt)"
                >
                  {{ subtitleFontLabel(fontOpt) }}
                </button>
              </div>

              <div class="speed-pills-row">
                <button
                  v-for="opacity in SUBTITLE_BG_OPACITIES"
                  :key="opacity"
                  type="button"
                  class="speed-pill-btn"
                  :class="{ active: Math.abs(uxPrefs.subtitleBgOpacity - opacity) < 0.01 }"
                  @click="setSubtitleBgOpacity(opacity)"
                >
                  {{ $t('ui.player_subtitle_bg') }} {{ Math.round(opacity * 100) }}%
                </button>
              </div>
            </section>

            <!-- Streaming Server & Quality -->
            <section
              v-if="playerStore.availableServers.length > 1 || hasQualities"
              class="tracks-section"
            >
              <div v-if="playerStore.availableServers.length > 1" class="stream-select-row">
                <label>{{ $t('ui.server') }}</label>
                <select
                  :value="playerStore.selectedServer"
                  class="header-select"
                  @change="onServerChange($event)"
                >
                  <option v-for="srv in playerStore.availableServers" :key="srv" :value="srv">
                    {{ tx(srv) }}
                  </option>
                </select>
              </div>
              <div v-if="hasQualities" class="stream-select-row">
                <label>{{ $t('ui.quality') }}</label>
                <select
                  :value="playerStore.selectedQuality"
                  class="header-select"
                  @change="onQualityChange($event)"
                >
                  <option
                    v-for="q in Object.keys(playerStore.availableQualities)"
                    :key="q"
                    :value="q"
                  >
                    {{ tx(q) }}
                  </option>
                </select>
              </div>
            </section>
          </div>
        </div>
      </div>

      <!-- Player Body -->
      <div
        ref="stageRef"
        class="player-body"
        @pointerdown="onStagePointerDown"
        @pointermove="onStagePointerMove"
        @pointerup="onStagePointerUp"
        @pointercancel="onStagePointerCancel"
        @dblclick="onStageDoubleClick"
        @contextmenu.prevent
      >
        <!-- Video element (custom cinema controls & responsive subtitles overlay) -->
        <video
          ref="videoRef"
          class="video-element"
          :class="{ 'aspect-cover': uxPrefs.aspectMode === 'cover' }"
          autoplay
          playsinline
          webkit-playsinline
          :crossorigin="videoCrossOrigin"
          @play="onPlay"
          @timeupdate="onTimeUpdate"
          @progress="onProgress"
          @loadedmetadata="onMetadataLoaded"
          @pause="onPause"
          @seeking="onSeeking"
          @ratechange="onRateChange"
          @volumechange="onVolumeChange"
          @ended="onEnded"
          @error="onMediaError"
          @enterpictureinpicture="onEnterBrowserPip"
          @leavepictureinpicture="onLeaveBrowserPip"
        >
          <track
            v-for="(sub, i) in playerStore.subtitles"
            :key="sub.src || i"
            :kind="sub.kind || 'captions'"
            :label="sub.label ? tx(sub.label) : $t('ui.french_lang')"
            :srclang="sub.srclang || 'fr'"
            :src="sub.src"
            :default="playerStore.selectedSubtitle === sub.src"
            @load="syncSubtitleTracks"
          />
        </video>
        <audio
          v-if="playerStore.audioStreamUrl"
          ref="companionAudioRef"
          :src="playerStore.audioStreamUrl"
          preload="auto"
          crossorigin="anonymous"
          style="display: none"
        />

        <!-- Custom Responsive VLC-capable Subtitles Overlay (lifted above progress bar when controls visible) -->
        <PlayerSubtitlesOverlay
          v-if="!isBrowserPip && Boolean(playerStore.selectedSubtitle)"
          :cues="activeSubtitleCues"
          :font="uxPrefs.subtitleFont"
          :font-size-px="subtitleMetrics.fontSizePx"
          :stroke-px="subtitleMetrics.strokePx"
          :shadow-px="subtitleMetrics.shadowPx"
          :bg-opacity="uxPrefs.subtitleBgOpacity"
          :bottom-offset-px="subtitleBottomOffsetPx"
          :max-width-css="subtitleMetrics.maxWidthCss"
        />

        <!-- Hold-to-2x Speed Boost Badge -->
        <div v-if="speedBoostActive" class="speed-boost-pill" role="status">
          <FastForward :size="14" aria-hidden="true" />
          <span>{{ $t('ui.player_speed_boost') }}</span>
        </div>

        <!-- Double-Tap Seek Ripple Feedback -->
        <div
          v-if="seekRipple"
          class="seek-ripple-badge"
          :class="seekRipple.side === 'left' ? 'is-left' : 'is-right'"
          role="status"
        >
          <span>{{ seekRipple.delta > 0 ? `+${seekRipple.delta}s` : `${seekRipple.delta}s` }}</span>
        </div>

        <!-- Center HUD Feedback Toast -->
        <div v-if="hudMessage" class="player-hud-toast" role="status" data-testid="player-hud">
          {{ hudMessage }}
        </div>

        <!-- Contextual MKV Chapter Skip Intro / Skip Outro Pill (#50) -->
        <button
          v-if="activeSkipChapter && !playerStore.isLoading && !playerStore.error"
          type="button"
          class="chapter-skip-pill"
          :style="{ bottom: `${chapterSkipBottomPx}px` }"
          data-testid="player-contextual-skip-btn"
          @pointerdown.stop
          @pointermove.stop
          @pointerup.stop
          @dblclick.stop
          @click.stop="skipActiveChapter"
        >
          <FastForward :size="15" aria-hidden="true" />
          <span>{{ activeSkipChapterLabel }}</span>
        </button>

        <!-- Auto-Play Next Episode Countdown (#50) -->
        <PlayerNextOverlay
          :visible="nextCountdownActive && Boolean(playerStore.nextEpisode)"
          :seconds-left="nextCountdownSeconds"
          :total-seconds="AUTO_NEXT_SECONDS"
          :next-episode-number="playerStore.nextEpisode?.number ?? ''"
          :next-episode-title="
            playerStore.nextEpisode?.title ? tx(playerStore.nextEpisode.title) : ''
          "
          @play-now="triggerAutoNextNow"
          @cancel="cancelNextCountdown"
        />

        <!-- Custom Cinema Controls Overlay -->
        <PlayerControlsBar
          v-if="!playerStore.isLoading && !playerStore.error"
          ref="controlsBarRef"
          :visible="controlsBarShown"
          :is-playing="isPlaying"
          :current-time="currentTime"
          :duration="duration"
          :buffered-end="bufferedEnd"
          :volume="volume"
          :muted="muted"
          :skip-intro-seconds="uxPrefs.skipIntroSeconds"
          :has-subtitles="playerStore.subtitles.length > 0"
          :subtitles-active="Boolean(playerStore.selectedSubtitle)"
          :pip-supported="pipSupported"
          :is-pip="isPip"
          :is-fullscreen="isFullscreen"
          :aspect-mode="uxPrefs.aspectMode"
          :show-remaining-time="uxPrefs.showRemainingTime"
          :chapters="playerStore.chapters"
          :compact-pip="isDesktopPip"
          @toggle-play="togglePlayPause"
          @seek-to="seekTo"
          @seek-delta="seekBy"
          @skip-intro="skipIntro"
          @toggle-mute="toggleMute"
          @set-volume="setVolume"
          @toggle-subtitles="toggleSubtitlesQuick"
          @toggle-aspect="toggleAspectMode"
          @toggle-shortcuts="isShortcutsOpen = !isShortcutsOpen"
          @toggle-pip="togglePictureInPicture"
          @toggle-fullscreen="toggleFullscreen"
          @toggle-remaining="toggleRemainingTime"
          @scrub-state="onScrubState"
        />

        <!-- Keyboard Shortcuts Help Modal (#51) -->
        <PlayerShortcutsHelp
          :open="isShortcutsOpen"
          :skip-intro-seconds="uxPrefs.skipIntroSeconds"
          @close="isShortcutsOpen = false"
        />

        <!-- Loading overlay -->
        <div v-if="playerStore.isLoading" class="player-state-overlay">
          <div class="spinner"></div>
          <p>{{ $t('ui.resolving_video_stream') }}</p>
        </div>

        <!-- Error overlay -->
        <div v-if="playerStore.error" class="player-state-overlay error">
          <svg
            viewBox="0 0 24 24"
            width="48"
            height="48"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <circle cx="12" cy="12" r="10"></circle>
            <line x1="12" y1="8" x2="12" y2="12"></line>
            <line x1="12" y1="16" x2="12.01" y2="16"></line>
          </svg>
          <p>{{ tx(playerStore.error) }}</p>
          <div class="player-error-actions">
            <button type="button" class="btn btn-primary" @click="retryPlayback">
              {{ $t('ui.retry') }}
            </button>
            <button
              v-if="
                playerStore.canLaunchExternal && (playerStore.videoUrl || playerStore.isDownloaded)
              "
              type="button"
              class="btn btn-secondary"
              :disabled="playerStore.externalLaunching"
              @click="openInExternalPlayer"
            >
              <ExternalLink :size="15" aria-hidden="true" />
              {{ $t('ui.open_in_external_player_2') }}
            </button>
          </div>
        </div>
      </div>

      <p v-if="externalError" role="status" class="playback-notice playback-notice-error">
        {{ tx(externalError) }}
      </p>
      <div v-if="playerStore.pendingExternalWatch" class="external-watch-bar" role="status">
        <span>
          {{ $t('ui.playing_in_external_player') }} ({{
            tx(playerStore.pendingExternalWatch.playerName)
          }})
        </span>
        <div class="external-watch-bar-actions">
          <button
            v-if="playerStore.pendingExternalWatch.animeUrl || playerStore.animeUrl"
            type="button"
            class="btn btn-primary btn-sm"
            @click="markExternalEpisodeWatched"
          >
            <Check :size="14" aria-hidden="true" />
            {{ $t('ui.mark_as_watched') }}
          </button>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            @click="playerStore.dismissExternalWatch"
          >
            {{ $t('ui.close') }}
          </button>
        </div>
      </div>
      <p v-if="playerStore.progressNotice" role="status" class="playback-notice">
        {{ tx(playerStore.progressNotice) }}
      </p>
      <!-- Player Footer (Episode Navigation) -->
      <div v-if="!isDesktopPip && playerStore.challenges.length" class="player-verification">
        <VerificationPrompt :challenges="playerStore.challenges" />
      </div>
      <div v-if="!isDesktopPip" class="player-footer">
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="!playerStore.hasPrev"
          @click="playerStore.playPrev"
        >
          <SkipBack :size="15" aria-hidden="true" />
          {{ $t('ui.previous_episode') }}
        </button>

        <span class="source-tag">
          {{ $t('ui.source') }} {{ tx(playerStore.source) }} •
          {{ playerStore.serverType ? tx(playerStore.serverType) : 'Direct' }}
        </span>

        <button
          type="button"
          class="btn btn-primary"
          :disabled="!playerStore.hasNext"
          @click="playerStore.playNext"
        >
          {{ $t('ui.next_episode') }}
          <SkipForward :size="15" aria-hidden="true" />
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { language, tx } from '@/utils/locale'
import { hasDesktopPipWindow, openDesktopPipWindow, triggerHaptic } from '@/utils/platform'
import { createDesktopPipHandoffId, saveDesktopPipHandoff } from '@/utils/desktopPip'
import { getRouterBase } from '@/router/base'
import { ref, reactive, watch, onMounted, onUnmounted, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  Check,
  ChevronDown,
  Copy,
  ExternalLink,
  FastForward,
  Gauge,
  HardDrive,
  Info,
  Maximize,
  SkipBack,
  SkipForward,
  SlidersHorizontal,
  Subtitles,
  Volume2,
  X,
} from 'lucide-vue-next'
import type Hls from 'hls.js'
import { api } from '@/api/client'
import type { MediaFileInfo } from '@/types'
import type { PlaybackTrack } from '@/types/api'
import { usePlayerStore, playbackTrackKey } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import VerificationPrompt from '@/components/VerificationPrompt.vue'
import PlayerControlsBar from '@/components/player/PlayerControlsBar.vue'
import PlayerNextOverlay from '@/components/player/PlayerNextOverlay.vue'
import PlayerShortcutsHelp from '@/components/player/PlayerShortcutsHelp.vue'
import PlayerSubtitlesOverlay from '@/components/player/PlayerSubtitlesOverlay.vue'
import {
  PLAYBACK_SPEED_STEPS,
  SKIP_INTRO_PRESETS,
  SUBTITLE_BG_OPACITIES,
  SUBTITLE_FONTS,
  SUBTITLE_SCALE_MAX,
  SUBTITLE_SCALE_MIN,
  SUBTITLE_SCALE_STEP,
  clampSeekTime,
  clampSubtitleScalePercent,
  computeEffectiveResumeSeconds,
  computeResponsiveSubtitleMetrics,
  findActiveSkipChapter,
  formatPlayerTime,
  isPlayerShortcutEditableTarget,
  readPlayerUxPreferences,
  writePlayerUxPreferences,
  type SubtitleFont,
} from '@/utils/playerPreferences'

const { t: tUi } = useI18n()
const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()

const PLAYBACK_RATES = [0.75, 1, 1.25, 1.5, 2]
const AUTO_NEXT_SECONDS = 5
const modalRef = ref<HTMLElement | null>(null)
const stageRef = ref<HTMLElement | null>(null)
const controlsBarRef = ref<{
  barRef?: HTMLElement | null
  trackRef?: HTMLElement | null
} | null>(null)
const isTracksSheetOpen = ref(false)
const isShortcutsOpen = ref(false)
const isInfoPanelOpen = ref(false)
const mediaInfoLoading = ref(false)
const mediaFileInfo = ref<MediaFileInfo | null>(null)
const mediaInfoTaskId = ref('')
const locationCopied = ref(false)
const liveVideoWidth = ref(0)
const liveVideoHeight = ref(0)
const uxPrefs = reactive(readPlayerUxPreferences())
const controlsVisible = ref(true)
const isPlaying = ref(false)
const isScrubbing = ref(false)
const currentTime = ref(0)
const duration = ref(0)
const bufferedEnd = ref(0)
const volume = ref(1)
const muted = ref(false)
const isFullscreen = ref(false)
const isPip = ref(false)
const isBrowserPip = ref(false)
const isDesktopPip = ref(false)
const desktopPipBridgeReady = ref(hasDesktopPipWindow())
const speedBoostActive = ref(false)
const hudMessage = ref('')
const seekRipple = ref<{ side: 'left' | 'right'; delta: number } | null>(null)
const nextCountdownActive = ref(false)
const nextCountdownSeconds = ref(AUTO_NEXT_SECONDS)

const stageWidth = ref(960)
const stageHeight = ref(540)
const videoAspect = ref(16 / 9)
const controlsBarHeight = ref(86)
const activeSubtitleCues = ref<string[]>([])

let controlsHideTimer: ReturnType<typeof setTimeout> | null = null
let hudTimer: ReturnType<typeof setTimeout> | null = null
let rippleTimer: ReturnType<typeof setTimeout> | null = null
let nextCountdownTimer: ReturnType<typeof setInterval> | null = null
let holdSpeedTimer: ReturnType<typeof setTimeout> | null = null
let holdStartX = 0
let holdStartY = 0
let preBoostRate = 1
let lastTouchTapTime = 0
let lastTouchTapSide: 'left' | 'right' | 'center' | null = null
let singleTapTimer: ReturnType<typeof setTimeout> | null = null
let lastSubtitleSrc: string | null = null
let suppressStageClick = false
let stagePointerActive = false
let stageResizeObserver: ResizeObserver | null = null
let trackedCueTrack: TextTrack | null = null

const nativeBrowserPipSupported = computed(() => {
  if (typeof document === 'undefined') return false
  const doc = document as Document & { pictureInPictureEnabled?: boolean }
  const vid = videoRef.value as
    | (HTMLVideoElement & {
        webkitSupportsPresentationMode?: (mode: string) => boolean
      })
    | null
  return Boolean(
    doc.pictureInPictureEnabled ||
    (typeof vid?.webkitSupportsPresentationMode === 'function' &&
      vid.webkitSupportsPresentationMode('picture-in-picture')),
  )
})

const pipSupported = computed(() => desktopPipBridgeReady.value || nativeBrowserPipSupported.value)

const controlsBarShown = computed(
  () =>
    !playerStore.isLoading &&
    !playerStore.error &&
    (controlsVisible.value || !isPlaying.value || isScrubbing.value),
)

const subtitleMetrics = computed(() =>
  computeResponsiveSubtitleMetrics(
    stageWidth.value,
    stageHeight.value,
    uxPrefs.subtitleScalePercent,
    videoAspect.value,
  ),
)

const subtitleBottomOffsetPx = computed(() => {
  if (controlsBarShown.value) {
    const gap = subtitleMetrics.value.isCompactViewport || isDesktopPip.value ? 6 : 10
    return Math.max(controlsBarHeight.value + gap, subtitleMetrics.value.bottomMarginPx)
  }
  return subtitleMetrics.value.bottomMarginPx
})

const chapterSkipBottomPx = computed(() => {
  if (controlsBarShown.value) {
    return Math.max(88, controlsBarHeight.value + 14)
  }
  return Math.max(20, subtitleMetrics.value.bottomMarginPx)
})

const subtitleCssVars = computed(() => ({
  '--cue-font-size': `${subtitleMetrics.value.fontSizePx}px`,
  '--cue-bg-color': `rgba(8, 11, 20, ${uxPrefs.subtitleBgOpacity})`,
}))

function measureStageBox() {
  const stage = stageRef.value
  if (stage && typeof stage.getBoundingClientRect === 'function') {
    const rect = stage.getBoundingClientRect()
    if (rect.width > 0 && rect.height > 0) {
      stageWidth.value = rect.width
      stageHeight.value = rect.height
    }
    const track = controlsBarRef.value?.trackRef
    const bar = controlsBarRef.value?.barRef
    if (track && typeof track.getBoundingClientRect === 'function') {
      const trackRect = track.getBoundingClientRect()
      const distFromBottom = Math.round(rect.bottom - trackRect.top)
      if (distFromBottom > 20) {
        controlsBarHeight.value = distFromBottom
      }
    } else if (bar && typeof bar.getBoundingClientRect === 'function') {
      const h = bar.getBoundingClientRect().height
      if (h > 20) controlsBarHeight.value = Math.max(48, Math.round(h - 20))
    }
  }
}

function attachStageObserver() {
  if (stageResizeObserver) {
    stageResizeObserver.disconnect()
    stageResizeObserver = null
  }
  measureStageBox()
  if (typeof ResizeObserver === 'undefined' || typeof Element === 'undefined') return
  stageResizeObserver = new ResizeObserver(() => {
    measureStageBox()
  })
  if (stageRef.value instanceof Element) stageResizeObserver.observe(stageRef.value)
  if (controlsBarRef.value?.barRef instanceof Element) {
    stageResizeObserver.observe(controlsBarRef.value.barRef)
  }
  if (controlsBarRef.value?.trackRef instanceof Element) {
    stageResizeObserver.observe(controlsBarRef.value.trackRef)
  }
}

function persistUxPrefs() {
  writePlayerUxPreferences({ ...uxPrefs })
}

function showHud(text: string) {
  hudMessage.value = text
  if (hudTimer) clearTimeout(hudTimer)
  hudTimer = setTimeout(() => {
    hudMessage.value = ''
  }, 950)
}

function bumpControlsVisibility() {
  controlsVisible.value = true
  if (controlsHideTimer) clearTimeout(controlsHideTimer)
  if (
    isPlaying.value &&
    !isScrubbing.value &&
    !isTracksSheetOpen.value &&
    !isShortcutsOpen.value &&
    !isInfoPanelOpen.value
  ) {
    controlsHideTimer = setTimeout(() => {
      if (
        isPlaying.value &&
        !isScrubbing.value &&
        !isTracksSheetOpen.value &&
        !isInfoPanelOpen.value
      ) {
        controlsVisible.value = false
      }
    }, 2600)
  }
}

function formatBytesHuman(bytes?: number | null): string {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes <= 0) return ''
  const kb = 1024
  const mb = kb * 1024
  const gb = mb * 1024
  if (bytes >= gb) return `${(bytes / gb).toFixed(2)} Go`
  if (bytes >= mb) return `${(bytes / mb).toFixed(1)} Mo`
  if (bytes >= kb) return `${(bytes / kb).toFixed(1)} Ko`
  return `${bytes} o`
}

const displayInfoName = computed(() => {
  if (mediaFileInfo.value?.fileName) return mediaFileInfo.value.fileName
  const ep = playerStore.currentEpisode
  if (ep?.title) return ep.title
  return playerStore.animeTitle || ''
})

const displayInfoLocation = computed(() => {
  if (mediaFileInfo.value?.location) return mediaFileInfo.value.location
  if (!playerStore.isDownloaded && playerStore.videoUrl) {
    try {
      const parsed = new URL(playerStore.videoUrl, window.location.origin)
      return parsed.host !== window.location.host ? parsed.host : playerStore.serverType || ''
    } catch {
      return playerStore.serverType || ''
    }
  }
  return ''
})

const displayInfoCreated = computed(() => {
  const raw = mediaFileInfo.value?.createdAt
  if (!raw) return ''
  const d = new Date(raw)
  if (Number.isNaN(d.getTime())) return raw
  try {
    return new Intl.DateTimeFormat(language.value || undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(d)
  } catch {
    return d.toLocaleString(language.value || undefined)
  }
})

const displayInfoSize = computed(() => formatBytesHuman(mediaFileInfo.value?.sizeBytes))

const displayInfoResolution = computed(() => {
  const w = mediaFileInfo.value?.width || liveVideoWidth.value || videoRef.value?.videoWidth || 0
  const h = mediaFileInfo.value?.height || liveVideoHeight.value || videoRef.value?.videoHeight || 0
  const fps = mediaFileInfo.value?.fps
  if (w > 0 && h > 0) {
    return fps ? `${w}×${h} · ${fps} fps` : `${w}×${h}`
  }
  return mediaFileInfo.value?.resolution || ''
})

const displayInfoDuration = computed(() => {
  const sec = mediaFileInfo.value?.durationSeconds || duration.value || 0
  return sec > 0 ? formatPlayerTime(sec) : ''
})

const displayInfoCodecs = computed(() => {
  const parts: string[] = []
  if (mediaFileInfo.value?.videoCodec) parts.push(mediaFileInfo.value.videoCodec)
  if (mediaFileInfo.value?.audioCodec) {
    const ch = mediaFileInfo.value.audioChannels
    parts.push(ch ? `${mediaFileInfo.value.audioCodec} (${ch}ch)` : mediaFileInfo.value.audioCodec)
  }
  const cont = (mediaFileInfo.value?.container || playerStore.container || '').toUpperCase()
  if (cont) parts.push(cont)
  else if (!parts.length && playerStore.isHls) parts.push('HLS')
  return parts.join(' · ')
})

async function toggleMediaInfoPanel() {
  if (isInfoPanelOpen.value) {
    isInfoPanelOpen.value = false
    bumpControlsVisibility()
    return
  }
  isTracksSheetOpen.value = false
  isShortcutsOpen.value = false
  isInfoPanelOpen.value = true
  locationCopied.value = false
  if (videoRef.value) {
    liveVideoWidth.value = videoRef.value.videoWidth || 0
    liveVideoHeight.value = videoRef.value.videoHeight || 0
  }
  const tid = playerStore.currentEpisode?.downloadTaskId
  const tidStr = tid != null ? String(tid).trim() : ''
  if (!tidStr) {
    mediaFileInfo.value = null
    mediaInfoTaskId.value = ''
    return
  }
  if (mediaInfoTaskId.value === tidStr && mediaFileInfo.value) return
  mediaInfoLoading.value = true
  try {
    const info = await api.getLocalMediaInfo(tidStr)
    mediaFileInfo.value = info
    mediaInfoTaskId.value = tidStr
  } catch {
    mediaFileInfo.value = null
  } finally {
    mediaInfoLoading.value = false
  }
}

async function copyMediaLocation() {
  const text = displayInfoLocation.value
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    locationCopied.value = true
    setTimeout(() => {
      locationCopied.value = false
    }, 1800)
  } catch {
    /* clipboard optional */
  }
}

function onModalPointerMove() {
  bumpControlsVisibility()
}

function setSkipIntroSeconds(seconds: number) {
  uxPrefs.skipIntroSeconds = seconds
  persistUxPrefs()
}

function toggleAutoPlayNext() {
  uxPrefs.autoPlayNext = !uxPrefs.autoPlayNext
  persistUxPrefs()
  if (!uxPrefs.autoPlayNext) cancelNextCountdown()
}

function stepSubtitleScale(deltaPercent: number) {
  uxPrefs.subtitleScalePercent = clampSubtitleScalePercent(
    uxPrefs.subtitleScalePercent + deltaPercent,
  )
  persistUxPrefs()
  showHud(`${tUi('ui.player_subtitle_size')} ${uxPrefs.subtitleScalePercent}%`)
}

function resetSubtitleScale() {
  uxPrefs.subtitleScalePercent = 100
  persistUxPrefs()
  showHud(`${tUi('ui.player_subtitle_size')} 100%`)
}

function setSubtitleFont(font: SubtitleFont) {
  uxPrefs.subtitleFont = font
  persistUxPrefs()
  showHud(subtitleFontLabel(font))
}

function subtitleFontLabel(font: SubtitleFont): string {
  if (font === 'vlc') return tUi('ui.player_subtitle_font_vlc')
  if (font === 'serif') return tUi('ui.player_subtitle_font_serif')
  return tUi('ui.player_subtitle_font_clean')
}

function setSubtitleBgOpacity(opacity: number) {
  uxPrefs.subtitleBgOpacity = opacity
  persistUxPrefs()
}

function closePlayerCleanly() {
  isDesktopPip.value = false
  isPip.value = false
  playerStore.closePlayer()
}

function toggleAspectMode() {
  uxPrefs.aspectMode = uxPrefs.aspectMode === 'cover' ? 'contain' : 'cover'
  persistUxPrefs()
  showHud(
    uxPrefs.aspectMode === 'cover' ? tUi('ui.player_aspect_fill') : tUi('ui.player_aspect_fit'),
  )
}

function toggleRemainingTime() {
  uxPrefs.showRemainingTime = !uxPrefs.showRemainingTime
  persistUxPrefs()
}

function cancelNextCountdown() {
  nextCountdownActive.value = false
  nextCountdownSeconds.value = AUTO_NEXT_SECONDS
  if (nextCountdownTimer) {
    clearInterval(nextCountdownTimer)
    nextCountdownTimer = null
  }
}

function startNextCountdown() {
  cancelNextCountdown()
  if (!uxPrefs.autoPlayNext || !playerStore.hasNext) return
  nextCountdownActive.value = true
  nextCountdownSeconds.value = AUTO_NEXT_SECONDS
  controlsVisible.value = true
  nextCountdownTimer = setInterval(() => {
    nextCountdownSeconds.value -= 1
    if (nextCountdownSeconds.value <= 0) {
      triggerAutoNextNow()
    }
  }, 1000)
}

function triggerAutoNextNow() {
  cancelNextCountdown()
  void playerStore.playNext()
}

function togglePlayPause() {
  const video = videoRef.value
  if (!video) return
  if (video.paused) {
    video.play().catch(() => {})
    showHud(tUi('ui.player_play'))
  } else {
    video.pause()
    showHud(tUi('ui.pause'))
  }
  bumpControlsVisibility()
}

function seekTo(seconds: number) {
  const video = videoRef.value
  if (!video) return
  const target = clampSeekTime(seconds, 0, video.duration || duration.value)
  video.currentTime = target
  currentTime.value = target
  syncCompanionAudio(true)
  bumpControlsVisibility()
}

function seekBy(delta: number, showRippleSide?: 'left' | 'right') {
  const video = videoRef.value
  if (!video) return
  const target = clampSeekTime(video.currentTime || 0, delta, video.duration || duration.value)
  video.currentTime = target
  currentTime.value = target
  syncCompanionAudio(true)
  if (showRippleSide) {
    const prev = seekRipple.value
    const nextDelta =
      prev && prev.side === showRippleSide && Math.sign(prev.delta) === Math.sign(delta)
        ? prev.delta + delta
        : delta
    seekRipple.value = { side: showRippleSide, delta: nextDelta }
    if (rippleTimer) clearTimeout(rippleTimer)
    rippleTimer = setTimeout(() => {
      seekRipple.value = null
    }, 650)
  } else {
    showHud(delta > 0 ? `+${delta}s` : `${delta}s`)
  }
  bumpControlsVisibility()
}

const activeSkipChapter = computed(() =>
  findActiveSkipChapter(playerStore.chapters, currentTime.value),
)

const activeSkipChapterLabel = computed(() => {
  const kind = activeSkipChapter.value?.kind
  if (kind === 'outro') return tUi('ui.player_skip_outro')
  if (kind === 'recap') return tUi('ui.player_skip_recap')
  return tUi('ui.player_skip_intro')
})

function skipActiveChapter() {
  const chapter = activeSkipChapter.value
  if (!chapter) return
  seekTo(chapter.endSeconds)
  showHud(`${activeSkipChapterLabel.value} · ${formatPlayerTime(chapter.endSeconds)}`)
}

function skipIntro() {
  if (activeSkipChapter.value) {
    skipActiveChapter()
    return
  }
  seekBy(uxPrefs.skipIntroSeconds)
}

function setVolume(val: number) {
  const video = videoRef.value
  const clamped = Math.max(0, Math.min(1, val))
  volume.value = clamped
  if (video) {
    video.volume = clamped
    if (clamped > 0 && video.muted) video.muted = false
  }
  muted.value = clamped === 0
  syncCompanionAudio(false)
  showHud(`${tUi('ui.player_volume')} ${Math.round(clamped * 100)}%`)
}

function toggleMute() {
  const video = videoRef.value
  if (!video) return
  video.muted = !video.muted
  muted.value = video.muted
  syncCompanionAudio(false)
  showHud(
    video.muted
      ? tUi('ui.player_mute')
      : `${tUi('ui.player_volume')} ${Math.round(video.volume * 100)}%`,
  )
}

function toggleSubtitlesQuick() {
  if (!playerStore.subtitles.length) return
  if (playerStore.selectedSubtitle) {
    lastSubtitleSrc = playerStore.selectedSubtitle
    selectSubtitleTrack(null)
    showHud(`${tUi('ui.subtitles')} ${tUi('ui.disabled_2')}`)
  } else {
    const candidate =
      (lastSubtitleSrc && playerStore.subtitles.find((s) => s.src === lastSubtitleSrc)?.src) ||
      playerStore.subtitles[0]?.src ||
      null
    selectSubtitleTrack(candidate)
    const active = playerStore.subtitles.find((s) => s.src === candidate)
    showHud(active?.label ? tx(active.label) : tUi('ui.subtitles'))
  }
}

function stepPlaybackSpeed(direction: 1 | -1) {
  const current = playerStore.playbackRate
  let nearestIdx = 0
  let bestDiff = Infinity
  PLAYBACK_SPEED_STEPS.forEach((step, idx) => {
    const diff = Math.abs(step - current)
    if (diff < bestDiff) {
      bestDiff = diff
      nearestIdx = idx
    }
  })
  const nextIdx = Math.max(0, Math.min(PLAYBACK_SPEED_STEPS.length - 1, nearestIdx + direction))
  const nextRate = PLAYBACK_SPEED_STEPS[nextIdx]
  selectPlaybackRate(nextRate)
  showHud(`${nextRate}×`)
}

async function togglePictureInPicture() {
  // 1. Desktop detached floating PiP window (Linux GTK3 WebKit2GTK & Windows/macOS pywebview)
  // Opens a separate always-on-top player-only window so the main AnimeLab app stays full-size & usable.
  if (hasDesktopPipWindow() && playerStore.videoUrl && playerStore.currentEpisode) {
    const v = videoRef.value
    const curPos = v && Number.isFinite(v.currentTime) ? v.currentTime : currentTime.value
    const curDur = v && Number.isFinite(v.duration) && v.duration > 0 ? v.duration : duration.value
    const wasPaused = Boolean(v?.paused)
    if (isFullscreen.value) {
      await toggleFullscreen()
    }
    const handoffId = createDesktopPipHandoffId()
    saveDesktopPipHandoff({
      id: handoffId,
      createdAt: Date.now(),
      animeTitle: playerStore.animeTitle,
      animeUrl: playerStore.animeUrl,
      source: playerStore.source,
      serverType: playerStore.serverType,
      episode: { ...playerStore.currentEpisode },
      episodes: playerStore.episodes.map((ep) => ({ ...ep })),
      videoUrl: playerStore.videoUrl,
      audioStreamUrl: playerStore.audioStreamUrl,
      isHls: playerStore.isHls,
      isDownloaded: playerStore.isDownloaded,
      container: playerStore.container,
      subtitles: playerStore.subtitles.map((s) => ({ ...s })),
      selectedSubtitle: playerStore.selectedSubtitle,
      audioTracks: playerStore.audioTracks.map((a) => ({ ...a })),
      selectedAudio: playerStore.selectedAudio,
      availableQualities: { ...playerStore.availableQualities },
      availableServers: [...playerStore.availableServers],
      selectedQuality: playerStore.selectedQuality,
      selectedServer: playerStore.selectedServer,
      chapters: playerStore.chapters.map((c) => ({ ...c })),
      sessionId: playerStore.playback?.sessionId || '',
      positionSeconds: curPos,
      durationSeconds: curDur,
      playbackRate: playerStore.playbackRate,
      volume: volume.value,
      muted: muted.value,
      paused: wasPaused,
    })
    const base = getRouterBase(window.location.pathname)
    const pipUrl = new URL(
      `${base}pip-player?handoff=${encodeURIComponent(handoffId)}`,
      window.location.origin,
    ).toString()
    const pipTitle =
      (playerStore.currentEpisode.isStandalone || playerStore.currentEpisode.preserveTitle) &&
      playerStore.currentEpisode.title
        ? `${playerStore.animeTitle} — ${playerStore.currentEpisode.title}`
        : `${playerStore.animeTitle} — Ép. ${playerStore.currentEpisode.number}`
    const opened = await openDesktopPipWindow(pipUrl, pipTitle)
    if (opened) {
      if (v && !v.paused) v.pause()
      isTracksSheetOpen.value = false
      isShortcutsOpen.value = false
      playerStore.detachToDesktopPip()
      return
    }
  }

  // 2. Standard W3C / Safari WebKit Picture-in-Picture
  const video = videoRef.value as
    | (HTMLVideoElement & {
        requestPictureInPicture?: () => Promise<unknown>
        webkitPresentationMode?: string
        webkitSetPresentationMode?: (mode: string) => void
      })
    | null
  const doc = document as Document & {
    pictureInPictureElement?: Element | null
    exitPictureInPicture?: () => Promise<void>
  }
  if (!video || !pipSupported.value) return
  try {
    if (doc.pictureInPictureElement) {
      await doc.exitPictureInPicture?.()
      isBrowserPip.value = false
      isPip.value = false
      syncSubtitleTracks()
    } else if (typeof video.requestPictureInPicture === 'function') {
      await video.requestPictureInPicture()
      isBrowserPip.value = true
      isPip.value = true
      syncSubtitleTracks()
      showHud(tUi('ui.player_pip'))
    } else if (typeof video.webkitSetPresentationMode === 'function') {
      const entering = video.webkitPresentationMode !== 'picture-in-picture'
      video.webkitSetPresentationMode(entering ? 'picture-in-picture' : 'inline')
      isBrowserPip.value = entering
      isPip.value = entering
      syncSubtitleTracks()
      showHud(entering ? tUi('ui.player_pip') : tUi('ui.player_exit_pip'))
    }
  } catch {
    /* ignore user-gesture or WebView PiP refusal */
  }
}

function onEnterBrowserPip() {
  isBrowserPip.value = true
  isPip.value = true
  syncSubtitleTracks()
}

function onLeaveBrowserPip() {
  isBrowserPip.value = false
  isPip.value = isDesktopPip.value
  syncSubtitleTracks()
}

async function toggleFullscreen() {
  const host = modalRef.value as
    (HTMLElement & { webkitRequestFullscreen?: () => Promise<void> | void }) | null
  const video = videoRef.value as (HTMLVideoElement & { webkitEnterFullscreen?: () => void }) | null
  const doc = document as Document & {
    webkitFullscreenElement?: Element | null
    webkitExitFullscreen?: () => Promise<void> | void
  }
  if (!host) return
  try {
    if (doc.fullscreenElement || doc.webkitFullscreenElement) {
      await (doc.exitFullscreen?.() ?? doc.webkitExitFullscreen?.())
    } else if (typeof host.requestFullscreen === 'function') {
      await host.requestFullscreen()
    } else if (typeof host.webkitRequestFullscreen === 'function') {
      await host.webkitRequestFullscreen()
    } else if (typeof video?.webkitEnterFullscreen === 'function') {
      video.webkitEnterFullscreen()
    }
  } catch {
    /* ignore fullscreen refusal */
  }
}

function onFullscreenChange() {
  if (typeof document === 'undefined') return
  const doc = document as Document & { webkitFullscreenElement?: Element | null }
  isFullscreen.value = Boolean(doc.fullscreenElement || doc.webkitFullscreenElement)
  bumpControlsVisibility()
}

function onScrubState(dragging: boolean) {
  isScrubbing.value = dragging
  bumpControlsVisibility()
}

function cancelHoldSpeedBoost() {
  if (holdSpeedTimer) {
    clearTimeout(holdSpeedTimer)
    holdSpeedTimer = null
  }
  if (speedBoostActive.value) {
    speedBoostActive.value = false
    if (videoRef.value) videoRef.value.playbackRate = preBoostRate
    playerStore.setPlaybackRate(preBoostRate)
    syncCompanionAudio(false)
  }
}

function isInteractiveStageTarget(target: EventTarget | null): boolean {
  if (typeof Element === 'undefined' || !(target instanceof Element)) return false
  return Boolean(
    target.closest(
      '.cinema-controls, .tracks-sheet-backdrop, .tracks-sheet-panel, .next-ep-overlay, .shortcuts-backdrop, .chapter-skip-pill, .desktop-pip-topbar, .player-state-overlay, button, a, input, select, label, [role="slider"]',
    ),
  )
}

function onStagePointerCancel() {
  stagePointerActive = false
  cancelHoldSpeedBoost()
}

function onStagePointerDown(e: PointerEvent) {
  if (playerStore.isLoading || playerStore.error) return
  if (e.button !== 0 && e.pointerType === 'mouse') return
  if (isInteractiveStageTarget(e.target)) {
    stagePointerActive = false
    return
  }
  stagePointerActive = true
  suppressStageClick = false
  holdStartX = e.clientX
  holdStartY = e.clientY
  if (holdSpeedTimer) clearTimeout(holdSpeedTimer)
  holdSpeedTimer = setTimeout(() => {
    holdSpeedTimer = null
    const video = videoRef.value
    if (!video || video.paused || !stagePointerActive) return
    preBoostRate = playerStore.playbackRate
    speedBoostActive.value = true
    suppressStageClick = true
    video.playbackRate = 2
    syncCompanionAudio(false)
    triggerHaptic('selection')
  }, 450)
}

function onStagePointerMove(e: PointerEvent) {
  if (!stagePointerActive) return
  if (holdSpeedTimer && Math.hypot(e.clientX - holdStartX, e.clientY - holdStartY) > 12) {
    clearTimeout(holdSpeedTimer)
    holdSpeedTimer = null
  }
}

function onStagePointerUp(e: PointerEvent) {
  const startedOnStage = stagePointerActive
  stagePointerActive = false
  const wasBoosting = speedBoostActive.value
  cancelHoldSpeedBoost()
  if (!startedOnStage || isInteractiveStageTarget(e.target)) {
    suppressStageClick = false
    return
  }
  if (wasBoosting || suppressStageClick) {
    suppressStageClick = false
    return
  }
  if (playerStore.isLoading || playerStore.error) return
  if (e.pointerType === 'touch') {
    const rect = (e.currentTarget as HTMLElement | null)?.getBoundingClientRect()
    const relX = rect && rect.width > 0 ? (e.clientX - rect.left) / rect.width : 0.5
    const side: 'left' | 'right' | 'center' =
      relX < 0.34 ? 'left' : relX > 0.66 ? 'right' : 'center'
    const now = Date.now()
    if (side !== 'center' && lastTouchTapSide === side && now - lastTouchTapTime < 300) {
      if (singleTapTimer) {
        clearTimeout(singleTapTimer)
        singleTapTimer = null
      }
      lastTouchTapTime = now
      triggerHaptic('impact')
      seekBy(side === 'left' ? -10 : 10, side)
      return
    }
    lastTouchTapTime = now
    lastTouchTapSide = side
    if (singleTapTimer) clearTimeout(singleTapTimer)
    singleTapTimer = setTimeout(() => {
      singleTapTimer = null
      controlsVisible.value = !controlsVisible.value
      if (controlsVisible.value) bumpControlsVisibility()
    }, 240)
    return
  }
  // Fine pointer (mouse) single-click toggles play/pause
  togglePlayPause()
}

function onStageDoubleClick(e: MouseEvent) {
  if (playerStore.isLoading || playerStore.error) return
  if (isInteractiveStageTarget(e.target)) return
  if ((e as PointerEvent).pointerType === 'touch') return
  void toggleFullscreen()
}
const tracksDragOffset = ref(0)
let tracksTouchStartY = 0
let tracksDragging = false

const tracksSheetStyle = computed(() =>
  tracksDragOffset.value > 0
    ? { transform: `translateY(${tracksDragOffset.value}px)`, transition: 'none' }
    : undefined,
)

function onTracksTouchStart(e: TouchEvent) {
  if (e.touches.length !== 1) return
  const target = e.target as HTMLElement | null
  const body = target?.closest('.tracks-sheet-body')
  if (body && body.scrollTop > 2) return
  tracksDragging = true
  tracksTouchStartY = e.touches[0]?.clientY ?? 0
  tracksDragOffset.value = 0
}
function onTracksTouchMove(e: TouchEvent) {
  if (!tracksDragging || e.touches.length !== 1) return
  const dy = (e.touches[0]?.clientY ?? 0) - tracksTouchStartY
  if (dy > 0) tracksDragOffset.value = dy
}
function onTracksTouchEnd() {
  if (tracksDragOffset.value > 72) isTracksSheetOpen.value = false
  tracksDragging = false
  tracksDragOffset.value = 0
}

const localMediaSummary = computed(() => {
  if (!playerStore.isDownloaded) return ''
  const parts: string[] = []
  if (playerStore.container) parts.push(playerStore.container.toUpperCase())
  if (playerStore.audioTracks.length > 1) parts.push(`${playerStore.audioTracks.length} audio`)
  if (playerStore.subtitles.length > 0) parts.push(`${playerStore.subtitles.length} CC`)
  return parts.join(' • ')
})

const tracksButtonSummary = computed(() => {
  const activeAudio = playerStore.audioTracks.find(
    (t) => playbackTrackKey(t) === playerStore.selectedAudio,
  )
  const activeSub = playerStore.subtitles.find((s) => s.src === playerStore.selectedSubtitle)
  const bits: string[] = []
  if (activeAudio?.srclang) bits.push(activeAudio.srclang.toUpperCase())
  if (activeSub?.srclang) bits.push(`CC:${activeSub.srclang.toUpperCase()}`)
  else if (playerStore.subtitles.length > 0 && activeSub) bits.push('CC')
  if (bits.length) return bits.join(' · ')
  return tUi('ui.tracks')
})

const externalPlayerButtonLabel = computed(() => {
  const cfg = playerStore.externalPlayer
  if (cfg?.platform === 'desktop' && (cfg.preset === 'none' || cfg.preset === 'system')) {
    return tUi('ui.system_player')
  }
  return tUi('ui.external_player')
})

const videoRef = ref<HTMLVideoElement | null>(null)
const companionAudioRef = ref<HTMLAudioElement | null>(null)
let hlsInstance: Hls | null = null
let attachedVideo: HTMLVideoElement | null = null
let markedWatched = false
let attachedEpoch = -1
let attachedUrl: string | null = null
const externalError = ref('')
function ownsMedia() {
  return (
    !!attachedVideo &&
    attachedVideo === videoRef.value &&
    attachedEpoch === playerStore.mediaEpoch &&
    attachedUrl === playerStore.videoUrl
  )
}

const hasQualities = computed(() => {
  return Object.keys(playerStore.availableQualities || {}).length > 1
})

const videoCrossOrigin = computed(() =>
  playerStore.videoUrl?.startsWith('/') || playerStore.subtitles.length > 0
    ? 'anonymous'
    : undefined,
)

function setKeepScreenOn(enabled: boolean) {
  if (typeof window === 'undefined') return
  try {
    ;(
      window as Window & { AnimeLabAndroid?: { setKeepScreenOn?: (value: boolean) => void } }
    ).AnimeLabAndroid?.setKeepScreenOn?.(enabled)
  } catch {
    /* ignore unavailable Android hook */
  }
}

function syncCompanionAudio(forceSeek = false) {
  const video = videoRef.value
  const audio = companionAudioRef.value
  if (!video || !audio || !playerStore.audioStreamUrl) return
  audio.volume = video.volume
  audio.muted = video.muted
  if (Number.isFinite(video.playbackRate) && video.playbackRate > 0) {
    audio.playbackRate = video.playbackRate
  }
  if (forceSeek || Math.abs((audio.currentTime || 0) - (video.currentTime || 0)) > 0.35) {
    try {
      audio.currentTime = video.currentTime
    } catch {
      /* ignore seek before metadata */
    }
  }
}

function onPlay() {
  isPlaying.value = true
  cancelNextCountdown()
  setKeepScreenOn(true)
  bumpControlsVisibility()
  const audio = companionAudioRef.value
  if (audio && playerStore.audioStreamUrl) {
    syncCompanionAudio(true)
    audio.play().catch(() => {})
  }
}

function onPause() {
  isPlaying.value = false
  controlsVisible.value = true
  if (controlsHideTimer) clearTimeout(controlsHideTimer)
  const audio = companionAudioRef.value
  if (audio && !audio.paused) audio.pause()
  checkpoint()
}

function onProgress() {
  const video = videoRef.value
  if (!video || !video.buffered || video.buffered.length === 0) return
  try {
    bufferedEnd.value = video.buffered.end(video.buffered.length - 1)
  } catch {
    /* ignore range index error */
  }
}

function onSeeking() {
  syncCompanionAudio(true)
  updateActiveSubtitleCues(trackedCueTrack)
}

function onRateChange() {
  if (videoRef.value && Number.isFinite(videoRef.value.playbackRate)) {
    playerStore.setPlaybackRate(videoRef.value.playbackRate)
  }
  syncCompanionAudio(false)
}

function selectPlaybackRate(rate: number) {
  playerStore.setPlaybackRate(rate)
  if (videoRef.value) videoRef.value.playbackRate = rate
  syncCompanionAudio(false)
}

function selectSubtitleTrack(src: string | null) {
  playerStore.changeSubtitle(src)
  syncSubtitleTracks()
}

function selectAudioTrack(track: PlaybackTrack) {
  const key = playbackTrackKey(track)
  if (videoRef.value && ownsMedia()) {
    playerStore.recordTime(videoRef.value.currentTime, videoRef.value.duration)
  }
  playerStore.switchAudioTrack(key)
  if (!track.src) {
    syncAudio()
  }
}

function onVolumeChange() {
  if (videoRef.value) {
    volume.value = Number.isFinite(videoRef.value.volume) ? videoRef.value.volume : 1
    muted.value = Boolean(videoRef.value.muted)
  }
  syncCompanionAudio(false)
}

function detachCueTrackListener() {
  if (trackedCueTrack) {
    trackedCueTrack.removeEventListener('cuechange', onActiveTrackCueChange)
    trackedCueTrack = null
  }
}

function extractTrackActiveCueTexts(track: TextTrack | null): string[] {
  if (!track || !track.activeCues) return []
  const texts: string[] = []
  for (let i = 0; i < track.activeCues.length; i++) {
    const cue = track.activeCues[i] as TextTrackCue & { text?: unknown }
    if (typeof cue?.text === 'string' && cue.text.trim()) {
      texts.push(cue.text)
    }
  }
  return texts
}

function updateActiveSubtitleCues(track: TextTrack | null) {
  const next = extractTrackActiveCueTexts(track)
  const prev = activeSubtitleCues.value
  if (prev.length === next.length && prev.every((item, idx) => item === next[idx])) {
    return
  }
  activeSubtitleCues.value = next
}

function onActiveTrackCueChange() {
  updateActiveSubtitleCues(trackedCueTrack)
}

function syncSubtitleTracks() {
  detachCueTrackListener()
  const video = videoRef.value
  const targetSrc = playerStore.selectedSubtitle
  if (!video || !targetSrc) {
    activeSubtitleCues.value = []
    if (video) {
      for (let i = 0; i < video.textTracks.length; i++) {
        video.textTracks[i].mode = 'disabled'
      }
    }
    return
  }

  const tracks = video.textTracks
  let activeTrack: TextTrack | null = null

  // Match the exact <track> element via its .track reference when DOM querying is available
  // (avoids index drift if the browser or HLS.js injects native in-band TextTracks).
  const trackEls =
    typeof video.querySelectorAll === 'function' ? Array.from(video.querySelectorAll('track')) : []
  const targetIndex = playerStore.subtitles.findIndex((s) => s.src === targetSrc)
  if (targetIndex >= 0 && trackEls[targetIndex]?.track) {
    activeTrack = trackEls[targetIndex].track
  } else if (targetIndex >= 0 && tracks[targetIndex]) {
    activeTrack = tracks[targetIndex]
  }

  for (let i = 0; i < tracks.length; i++) {
    const track = tracks[i]
    if (activeTrack && track === activeTrack) {
      // Render cues via PlayerSubtitlesOverlay ('hidden' loads & fires cuechange without
      // shadow-DOM overlap); switch back to 'showing' only during native OS browser PiP.
      track.mode = isBrowserPip.value ? 'showing' : 'hidden'
    } else {
      track.mode = 'disabled'
    }
  }

  if (activeTrack) {
    trackedCueTrack = activeTrack
    activeTrack.addEventListener('cuechange', onActiveTrackCueChange)
    updateActiveSubtitleCues(activeTrack)
  } else {
    activeSubtitleCues.value = []
  }
}

type NativeAudioTrack = { language: string; label: string; enabled: boolean }
function nativeAudio(): NativeAudioTrack[] {
  const tracks = (
    videoRef.value as (HTMLVideoElement & { audioTracks?: ArrayLike<NativeAudioTrack> }) | null
  )?.audioTracks
  return tracks ? Array.from(tracks) : []
}
function syncAudio() {
  if (hlsInstance?.audioTracks.length) {
    const index = hlsInstance.audioTracks.findIndex(
      (track) =>
        playbackTrackKey({ kind: 'audio', srclang: track.lang || '', label: track.name }) ===
        playerStore.selectedAudio,
    )
    if (index >= 0) hlsInstance.audioTrack = index
    return
  }
  const tracks = nativeAudio()
  if (
    !tracks.some(
      (track) =>
        playbackTrackKey({ kind: 'audio', srclang: track.language, label: track.label }) ===
        playerStore.selectedAudio,
    )
  )
    return
  for (const track of tracks)
    track.enabled =
      playbackTrackKey({ kind: 'audio', srclang: track.language, label: track.label }) ===
      playerStore.selectedAudio
}
function applyResume() {
  const video = videoRef.value,
    position = playerStore.resumePosition
  if (
    !ownsMedia() ||
    !video ||
    position === null ||
    !Number.isFinite(video.duration) ||
    video.duration <= 0
  )
    return
  const exactRestore = playerStore.exactResumeOnRestore
  playerStore.exactResumeOnRestore = false
  const target = exactRestore
    ? Math.max(0, Math.min(video.duration - 0.5, position))
    : computeEffectiveResumeSeconds(position, video.duration)
  if (target > 0) {
    video.currentTime = target
  } else {
    if (video.currentTime > 0.5) video.currentTime = 0
    if (video.paused) video.play().catch(() => {})
  }
  playerStore.resumePosition = null
}
function onMetadataLoaded() {
  if (!ownsMedia()) return
  if (videoRef.value && Number.isFinite(videoRef.value.duration)) {
    duration.value = videoRef.value.duration
  }
  if (videoRef.value && videoRef.value.videoWidth > 0 && videoRef.value.videoHeight > 0) {
    videoAspect.value = videoRef.value.videoWidth / videoRef.value.videoHeight
  }
  measureStageBox()
  applyResume()
  if (videoRef.value && Math.abs(videoRef.value.playbackRate - playerStore.playbackRate) > 0.01) {
    videoRef.value.playbackRate = playerStore.playbackRate
  }
  refreshAudioTracks()
  syncSubtitleTracks()
}
function refreshAudioTracks() {
  // Preserve backend-probed MKV multi-audio tracks (served via ?audioTrack=N).
  if (playerStore.isDownloaded && playerStore.audioTracks.some((track) => Boolean(track.src))) {
    return
  }
  const tracks = nativeAudio()
  playerStore.audioTracks = hlsInstance?.audioTracks.length
    ? hlsInstance.audioTracks.map((track) => ({
        kind: 'audio',
        srclang: track.lang || '',
        label: track.name,
      }))
    : tracks.map((track) => ({ kind: 'audio', srclang: track.language, label: track.label }))
  if (
    playerStore.audioTracks.some((track) => playbackTrackKey(track) === playerStore.selectedAudio)
  )
    syncAudio()
  else {
    const active = tracks.find((track) => track.enabled)
    const selected =
      hlsInstance && hlsInstance.audioTrack >= 0
        ? playerStore.audioTracks[hlsInstance.audioTrack]
        : active
          ? { kind: 'audio', srclang: active.language, label: active.label }
          : undefined
    playerStore.selectedAudio = selected ? playbackTrackKey(selected) : null
  }
}
function checkpoint() {
  setKeepScreenOn(false)
  if (!videoRef.value || !ownsMedia()) return
  playerStore.recordTime(videoRef.value.currentTime, videoRef.value.duration)
  void playerStore.savePlayback(true)
}
function onEnded() {
  isPlaying.value = false
  controlsVisible.value = true
  setKeepScreenOn(false)
  if (!ownsMedia()) return
  if (videoRef.value) playerStore.recordTime(videoRef.value.currentTime, videoRef.value.duration)
  void playerStore.savePlayback(true, true)
  startNextCountdown()
}
watch(
  () => playerStore.resumePosition,
  () => {
    if ((videoRef.value?.readyState || 0) >= 1) applyResume()
  },
)

function releaseVideo() {
  cancelNextCountdown()
  cancelHoldSpeedBoost()
  detachCueTrackListener()
  activeSubtitleCues.value = []
  videoAspect.value = 16 / 9
  isPlaying.value = false
  currentTime.value = 0
  duration.value = 0
  bufferedEnd.value = 0
  setKeepScreenOn(false)
  attachedUrl = null
  attachedEpoch = -1
  if (hlsInstance) {
    hlsInstance.destroy()
    hlsInstance = null
  }
  if (attachedVideo) {
    attachedVideo.pause()
    attachedVideo.removeAttribute('src')
    attachedVideo.load()
    attachedVideo = null
  }
}

let hlsModulePromise: Promise<typeof import('hls.js')> | null = null
function loadHlsConstructor(): Promise<(typeof import('hls.js'))['default']> {
  if (!hlsModulePromise) {
    hlsModulePromise = import('hls.js')
  }
  return hlsModulePromise.then((mod) => mod.default)
}

function setupVideo(url: string | null) {
  releaseVideo()
  externalError.value = ''
  if (!url || !videoRef.value) return
  markedWatched = false
  playerStore.error = null
  attachedVideo = videoRef.value
  attachedUrl = url
  attachedEpoch = playerStore.mediaEpoch
  const owner = attachedVideo,
    epoch = attachedEpoch

  const isHls = playerStore.isHls || url.includes('.m3u8')
  let networkRetries = 0
  let mediaRetries = 0

  if (isHls) {
    void loadHlsConstructor()
      .then((HlsCtor) => {
        if (owner !== attachedVideo || epoch !== attachedEpoch || url !== attachedUrl) return
        if (!videoRef.value) return
        if (HlsCtor.isSupported()) {
          hlsInstance = new HlsCtor({
            enableWorker: true,
            lowLatencyMode: true,
          })
          hlsInstance.loadSource(url)
          hlsInstance.attachMedia(videoRef.value)
          hlsInstance.on(HlsCtor.Events.MANIFEST_PARSED, () => {
            if (owner !== attachedVideo || epoch !== attachedEpoch || url !== attachedUrl) return
            videoRef.value?.play().catch(() => {})
            syncSubtitleTracks()
            refreshAudioTracks()
          })
          hlsInstance.on(HlsCtor.Events.ERROR, (_event, data) => {
            if (owner !== attachedVideo || epoch !== attachedEpoch || url !== attachedUrl) return
            if (!data.fatal) return
            if (
              hlsInstance &&
              HlsCtor.ErrorTypes?.NETWORK_ERROR &&
              data.type === HlsCtor.ErrorTypes.NETWORK_ERROR &&
              networkRetries < 1
            ) {
              networkRetries++
              hlsInstance.startLoad()
              return
            }
            if (
              hlsInstance &&
              HlsCtor.ErrorTypes?.MEDIA_ERROR &&
              data.type === HlsCtor.ErrorTypes.MEDIA_ERROR &&
              mediaRetries < 1
            ) {
              mediaRetries++
              hlsInstance.recoverMediaError()
              return
            }
            setKeepScreenOn(false)
            playerStore.error =
              'Impossible de lire ce flux vidéo. Réessayez ou choisissez un autre serveur.'
          })
        } else {
          videoRef.value.src = url
          videoRef.value.load()
          videoRef.value.play().catch(() => {})
          syncSubtitleTracks()
        }
      })
      .catch(() => {
        if (owner !== attachedVideo || epoch !== attachedEpoch || url !== attachedUrl) return
        setKeepScreenOn(false)
        playerStore.error =
          'Impossible de charger le moteur HLS. Réessayez ou utilisez un lecteur externe.'
      })
  } else {
    videoRef.value.src = url
    videoRef.value.load()
    videoRef.value.play().catch(() => {})
    syncSubtitleTracks()
  }
}

watch(
  [videoRef, () => playerStore.videoUrl],
  ([, newUrl]) => {
    setupVideo(newUrl)
  },
  // Opening the modal and setting its URL happen in the same render cycle.
  // Wait for the <video> ref; also reload when reopening the very same file.
  { flush: 'post', immediate: true },
)

watch(
  () => playerStore.subtitles,
  () => {
    syncSubtitleTracks()
  },
  { deep: true, flush: 'post' },
)

function onMediaError() {
  const error = videoRef.value?.error
  if (!ownsMedia() || !playerStore.videoUrl || !error || error.code === 1) return
  playerStore.error =
    error.code === 2
      ? 'Impossible de charger la vidéo. Vérifiez que le fichier existe et que le serveur est accessible.'
      : error.code === 3
        ? 'Le navigateur ne peut pas décoder cette vidéo. Le fichier peut être endommagé ou utiliser un codec non pris en charge.'
        : 'Ce format vidéo ne peut pas être lu dans ce navigateur, ou le fichier est inaccessible. Essayez de l’ouvrir avec un lecteur comme VLC.'
}

function retryPlayback() {
  if (playerStore.isDownloaded && playerStore.videoUrl) {
    setupVideo(playerStore.videoUrl)
  } else {
    void playerStore.resolveStream()
  }
}

async function openInExternalPlayer() {
  externalError.value = ''
  if (videoRef.value && !videoRef.value.paused) {
    checkpoint()
    videoRef.value.pause()
  }
  try {
    await playerStore.launchCurrentInExternalPlayer()
  } catch (err) {
    externalError.value =
      err instanceof Error ? err.message : 'Impossible d’ouvrir le lecteur externe.'
  }
}

function markExternalEpisodeWatched() {
  const prompt = playerStore.pendingExternalWatch
  const animeUrl = prompt?.animeUrl || playerStore.animeUrl
  const epNum = prompt?.episodeNumber ?? playerStore.currentEpisode?.number
  if (!animeUrl || epNum == null) {
    playerStore.dismissExternalWatch()
    return
  }
  markedWatched = true
  void libraryStore.markWatched(
    animeUrl,
    epNum,
    true,
    prompt?.version || playerStore.currentEpisode?.version || '',
    prompt?.animeTitle || playerStore.animeTitle,
  )
  playerStore.dismissExternalWatch()
}

function onServerChange(e: Event) {
  const target = e.target as HTMLSelectElement
  playerStore.changeServer(target.value)
}

function onQualityChange(e: Event) {
  const target = e.target as HTMLSelectElement
  playerStore.changeQuality(target.value)
}

function onTimeUpdate() {
  if (!videoRef.value || !ownsMedia()) return
  const current = videoRef.value.currentTime
  const total = videoRef.value.duration
  if (Number.isFinite(current)) currentTime.value = current
  if (Number.isFinite(total) && total > 0) duration.value = total
  updateActiveSubtitleCues(trackedCueTrack)
  playerStore.recordTime(current, total)
  void playerStore.savePlayback()
  if (markedWatched) return
  if (total > 0 && current / total >= 0.85) {
    markedWatched = true
    if (playerStore.currentEpisode && playerStore.animeUrl) {
      libraryStore.markWatched(
        playerStore.animeUrl,
        playerStore.currentEpisode.number,
        true,
        playerStore.currentEpisode.version || '',
        playerStore.animeTitle,
      )
    }
  }
}

function onKeyDown(e: KeyboardEvent) {
  if (!playerStore.isOpen) return
  if (e.key === 'Escape') {
    if (isInfoPanelOpen.value) {
      isInfoPanelOpen.value = false
      return
    }
    if (isShortcutsOpen.value) {
      isShortcutsOpen.value = false
      return
    }
    if (isTracksSheetOpen.value) {
      isTracksSheetOpen.value = false
      return
    }
    if (isFullscreen.value) {
      void toggleFullscreen()
      return
    }
    if (isDesktopPip.value) {
      void togglePictureInPicture()
      return
    }
    closePlayerCleanly()
    return
  }
  if (isPlayerShortcutEditableTarget(e.target) || e.ctrlKey || e.metaKey || e.altKey) return

  const key = e.key
  const lower = key.toLowerCase()
  if (key === '?' || (e.shiftKey && key === '/')) {
    e.preventDefault()
    isShortcutsOpen.value = !isShortcutsOpen.value
    return
  }
  if (isShortcutsOpen.value) return

  if (key === ' ' || lower === 'k') {
    e.preventDefault()
    togglePlayPause()
  } else if (lower === 'j') {
    e.preventDefault()
    seekBy(-10)
  } else if (lower === 'l') {
    e.preventDefault()
    seekBy(10)
  } else if (key === 'ArrowLeft') {
    e.preventDefault()
    seekBy(-5)
  } else if (key === 'ArrowRight') {
    e.preventDefault()
    seekBy(5)
  } else if (key === 'ArrowUp') {
    e.preventDefault()
    setVolume((videoRef.value?.volume ?? volume.value) + 0.05)
  } else if (key === 'ArrowDown') {
    e.preventDefault()
    setVolume((videoRef.value?.volume ?? volume.value) - 0.05)
  } else if (lower === 'm') {
    e.preventDefault()
    toggleMute()
  } else if (lower === 'f') {
    e.preventDefault()
    void toggleFullscreen()
  } else if (lower === 'p' && !e.shiftKey) {
    e.preventDefault()
    void togglePictureInPicture()
  } else if (lower === 'c') {
    e.preventDefault()
    toggleSubtitlesQuick()
  } else if (lower === 's') {
    e.preventDefault()
    skipIntro()
  } else if (key === '[') {
    e.preventDefault()
    stepPlaybackSpeed(-1)
  } else if (key === ']') {
    e.preventDefault()
    stepPlaybackSpeed(1)
  } else if ((key === '-' || key === '_') && playerStore.subtitles.length > 0) {
    e.preventDefault()
    stepSubtitleScale(-SUBTITLE_SCALE_STEP)
  } else if ((key === '+' || key === '=') && playerStore.subtitles.length > 0) {
    e.preventDefault()
    stepSubtitleScale(SUBTITLE_SCALE_STEP)
  } else if (e.shiftKey && lower === 'n') {
    e.preventDefault()
    if (playerStore.hasNext) void playerStore.playNext()
  } else if (e.shiftKey && lower === 'p') {
    e.preventDefault()
    if (playerStore.hasPrev) void playerStore.playPrev()
  } else if (key >= '0' && key <= '9' && !e.shiftKey) {
    const total = videoRef.value?.duration || duration.value
    if (total > 0) {
      e.preventDefault()
      seekTo((Number(key) / 10) * total)
    }
  }
}

function onPyWebViewReady() {
  desktopPipBridgeReady.value = hasDesktopPipWindow()
}

watch(
  () => playerStore.currentEpisode?.downloadTaskId,
  () => {
    mediaFileInfo.value = null
    mediaInfoTaskId.value = ''
    isInfoPanelOpen.value = false
  },
)

watch(
  [stageRef, () => controlsBarRef.value?.barRef, () => controlsBarRef.value?.trackRef],
  () => {
    if (playerStore.isOpen) attachStageObserver()
  },
  { flush: 'post', immediate: true },
)

watch(
  () => playerStore.isOpen,
  (open) => {
    if (!open) {
      isTracksSheetOpen.value = false
      isShortcutsOpen.value = false
      isInfoPanelOpen.value = false
      mediaFileInfo.value = null
      mediaInfoTaskId.value = ''
      cancelNextCountdown()
      isDesktopPip.value = false
      isPip.value = false
      if (stageResizeObserver) {
        stageResizeObserver.disconnect()
        stageResizeObserver = null
      }
    } else {
      desktopPipBridgeReady.value = hasDesktopPipWindow()
      if (!playerStore.externalPlayer) {
        void playerStore.loadExternalPlayerConfig()
      }
    }
  },
  { immediate: true },
)

onMounted(() => {
  desktopPipBridgeReady.value = hasDesktopPipWindow()
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('pagehide', checkpoint)
  window.addEventListener('resize', measureStageBox)
  window.addEventListener('pywebviewready', onPyWebViewReady)
  if (typeof document !== 'undefined') {
    document.addEventListener('fullscreenchange', onFullscreenChange)
    document.addEventListener('webkitfullscreenchange', onFullscreenChange)
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('pagehide', checkpoint)
  window.removeEventListener('resize', measureStageBox)
  window.removeEventListener('pywebviewready', onPyWebViewReady)
  if (typeof document !== 'undefined') {
    document.removeEventListener('fullscreenchange', onFullscreenChange)
    document.removeEventListener('webkitfullscreenchange', onFullscreenChange)
  }
  if (stageResizeObserver) {
    stageResizeObserver.disconnect()
    stageResizeObserver = null
  }
  if (controlsHideTimer) clearTimeout(controlsHideTimer)
  if (hudTimer) clearTimeout(hudTimer)
  if (rippleTimer) clearTimeout(rippleTimer)
  if (singleTapTimer) clearTimeout(singleTapTimer)
  isDesktopPip.value = false
  isPip.value = false
  cancelNextCountdown()
  cancelHoldSpeedBoost()
  detachCueTrackListener()
  if (!playerStore.desktopPipActive) {
    checkpoint()
  }
  releaseVideo()
  setKeepScreenOn(false)
})
</script>

<style scoped>
.playback-notice {
  margin: 0;
  padding: 6px 20px;
  color: #cbd5e1;
  font-size: 0.85rem;
  flex-shrink: 0;
}
.playback-notice-error {
  color: #fda4af;
}
.player-error-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}
.player-external-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: #f8fafc;
}
.player-external-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.15);
}
.external-watch-bar {
  flex-shrink: 0;
  padding: 8px 18px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 0.84rem;
  color: #e2e8f0;
  background: rgba(255, 255, 255, 0.05);
  border-top: 1px solid rgba(255, 255, 255, 0.1);
}
.external-watch-bar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.player-overlay {
  position: fixed;
  inset: 0;
  height: 100dvh;
  background: rgba(0, 0, 0, 0.88);
  backdrop-filter: blur(10px);
  z-index: 1450;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: max(16px, env(safe-area-inset-top, 0px)) max(16px, env(safe-area-inset-right, 0px))
    max(16px, env(safe-area-inset-bottom, 0px)) max(16px, env(safe-area-inset-left, 0px));
  animation: fadeIn 0.25s ease;
}

.player-modal {
  position: relative;
  color-scheme: dark;
  width: 100%;
  max-width: 1100px;
  max-height: 94dvh;
  display: flex;
  flex-direction: column;
  background: rgba(14, 18, 30, 0.96);
  color: #f8fafc;
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.8);
  border-radius: var(--radius, 12px);
  overflow: hidden;
}

.header-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.mkv-tracks-pill {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  font-size: 0.7rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 9999px;
  background: rgba(99, 102, 241, 0.2);
  color: #c7d2fe;
  border: 1px solid rgba(129, 140, 248, 0.32);
}

.tracks-trigger-wrap {
  position: relative;
}

.player-tracks-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: #f8fafc;
}

.player-tracks-btn:hover,
.player-tracks-btn.active {
  background: rgba(99, 102, 241, 0.25);
  border-color: rgba(129, 140, 248, 0.55);
}

.tracks-sheet-backdrop {
  position: absolute;
  inset: 0;
  z-index: 40;
  background: rgba(5, 8, 16, 0.45);
  display: flex;
  align-items: flex-start;
  justify-content: flex-end;
  padding: 62px 18px 18px;
}

.tracks-sheet-panel {
  width: min(350px, calc(100% - 16px));
  max-height: min(600px, 84dvh);
  display: flex;
  flex-direction: column;
  background: rgba(18, 22, 36, 0.98);
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 16px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.7);
  color: #f8fafc;
  overflow: hidden;
}

.tracks-sheet-handle {
  display: none;
}

.tracks-sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.tracks-sheet-title-wrap {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.tracks-sheet-title-wrap h3 {
  margin: 0;
  font-size: 0.9rem;
  font-weight: 700;
  color: #f8fafc;
}

.tracks-sheet-close {
  border: none;
  background: rgba(255, 255, 255, 0.08);
  color: #e2e8f0;
  width: 28px;
  height: 28px;
  border-radius: 9999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.tracks-sheet-body {
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: rgba(148, 163, 184, 0.45) transparent;
  padding: 10px 14px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sub-size-stepper-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.sub-row-label {
  font-size: 0.8rem;
  color: #cbd5e1;
  font-weight: 600;
}

.sub-size-stepper {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.sub-step-btn {
  flex: 0 0 36px;
  min-width: 36px;
  padding: 5px 0;
  font-size: 1rem;
  line-height: 1;
}

.sub-step-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.sub-step-val {
  flex: 0 0 60px;
  min-width: 60px;
  font-variant-numeric: tabular-nums;
}

.tracks-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tracks-section-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.74rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #94a3b8;
}

.tracks-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.track-option-row {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: rgba(255, 255, 255, 0.04);
  color: #e2e8f0;
  font-size: 0.84rem;
  text-align: left;
  cursor: pointer;
}

.track-option-row:hover {
  background: rgba(255, 255, 255, 0.09);
}

.track-option-row.active {
  background: rgba(99, 102, 241, 0.22);
  border-color: rgba(129, 140, 248, 0.5);
  color: #ffffff;
  font-weight: 600;
}

.track-option-main {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.track-option-label {
  overflow: hidden;
  text-overflow: ellipsis;
}

.track-meta-chip {
  font-size: 0.68rem;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.1);
  color: #cbd5e1;
}

.track-check-icon {
  color: #818cf8;
  flex-shrink: 0;
}

.speed-pills-row {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.speed-pill-btn {
  flex: 1 1 0;
  min-width: 48px;
  padding: 6px 8px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.05);
  color: #e2e8f0;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
}

.speed-pill-btn.active {
  background: rgba(99, 102, 241, 0.3);
  border-color: rgba(129, 140, 248, 0.65);
  color: #fff;
}

.stream-select-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 0.82rem;
  color: #cbd5e1;
}

.stream-select-row .header-select {
  min-width: 150px;
}

.video-element::cue {
  color: #ffffff;
  background: var(--cue-bg-color, rgba(8, 11, 20, 0.75));
  font-size: var(--cue-font-size, 1.05em);
  line-height: 1.35;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.9);
}

.video-element.aspect-cover {
  object-fit: cover;
}

.player-modal.is-fullscreen {
  max-width: none;
  width: 100vw;
  height: 100dvh;
  max-height: 100dvh;
  border-radius: 0;
  border: 0;
}

.player-modal.is-fullscreen .player-body {
  max-height: none;
  flex: 1 1 0;
}

.player-modal.is-fullscreen .player-footer {
  display: none;
}

.player-modal.controls-hidden {
  cursor: none;
}

.player-header.is-fullscreen-hidden {
  opacity: 0;
  pointer-events: none;
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 22;
}

.player-modal.is-fullscreen .player-header {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 22;
  background: linear-gradient(to bottom, rgba(6, 9, 16, 0.88), rgba(6, 9, 16, 0));
  border-bottom: none;
  transition: opacity 0.2s ease;
}

.sheet-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 2px 0;
  font-size: 0.82rem;
  color: #e2e8f0;
  cursor: pointer;
}

.speed-boost-pill {
  position: absolute;
  top: 16px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 25;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  background: rgba(14, 18, 30, 0.88);
  border: 1px solid rgba(var(--accent-rgb, 56, 189, 248), 0.55);
  color: #ffffff;
  font-size: 0.8rem;
  font-weight: 700;
  pointer-events: none;
}

.seek-ripple-badge {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  z-index: 25;
  width: 84px;
  height: 84px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.28);
  display: grid;
  place-items: center;
  color: #ffffff;
  font-size: 0.96rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  pointer-events: none;
}

.seek-ripple-badge.is-left {
  left: 16%;
}

.seek-ripple-badge.is-right {
  right: 16%;
}

.player-hud-toast {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  z-index: 26;
  padding: 8px 16px;
  border-radius: 10px;
  background: rgba(10, 14, 24, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #f8fafc;
  font-size: 0.88rem;
  font-weight: 700;
  pointer-events: none;
}

.player-header {
  flex-shrink: 0;
  padding: 12px 18px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 1px solid rgba(255, 255, 255, 0.12);
  flex-wrap: wrap;
  gap: 10px;
}

.header-info {
  flex: 1 1 200px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow: hidden;
}

.anime-title {
  margin: 0;
  color: #f8fafc;
  font-size: 1.1rem;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.local-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-size: 0.72rem;
  background: rgba(16, 185, 129, 0.2);
  color: #34d399;
  border: 1px solid rgba(16, 185, 129, 0.3);
  padding: 2px 7px;
  border-radius: 9999px;
  font-weight: 600;
}

.episode-title {
  font-size: 0.85rem;
  color: #93c5fd;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.player-close-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 9999px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.08);
  color: #f8fafc;
  cursor: pointer;
}

.player-close-btn:hover {
  background: rgba(255, 255, 255, 0.16);
}

.select-group {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.82rem;
  color: #cbd5e1;
}

.header-select {
  background: #171c2c;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: var(--radius-sm, 8px);
  color: #f8fafc;
  padding: 6px 10px;
  font-size: 0.82rem;
  outline: none;
}

.header-select option {
  background: #171c2c;
  color: #f8fafc;
}

.player-overlay.is-desktop-pip {
  padding: 0;
  background: #000;
  backdrop-filter: none;
}

.player-modal.is-desktop-pip {
  max-width: none;
  width: 100vw;
  height: 100dvh;
  max-height: 100dvh;
  border-radius: 0;
  border: 0;
  box-shadow: none;
  background: #000;
}

.player-modal.is-desktop-pip .player-body {
  max-height: none;
  aspect-ratio: auto;
  flex: 1 1 0;
}

.desktop-pip-topbar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 26;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 8px 18px;
  background: linear-gradient(
    to bottom,
    rgba(6, 9, 16, 0.92) 0%,
    rgba(6, 9, 16, 0.55) 60%,
    rgba(6, 9, 16, 0) 100%
  );
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.18s ease;
}

.player-modal.is-desktop-pip .player-hud-toast {
  top: 30%;
  padding: 5px 12px;
  font-size: 0.78rem;
}

.desktop-pip-topbar.is-visible {
  opacity: 1;
  pointer-events: auto;
}

.desktop-pip-title {
  font-size: 0.75rem;
  font-weight: 700;
  color: #f8fafc;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.desktop-pip-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.desktop-pip-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background: rgba(10, 14, 24, 0.72);
  color: #f8fafc;
  cursor: pointer;
}

.desktop-pip-btn:hover {
  background: rgba(255, 255, 255, 0.2);
}

.player-body {
  position: relative;
  flex: 1 1 auto;
  min-height: 0;
  width: 100%;
  max-height: 70dvh;
  aspect-ratio: 16 / 9;
  background: #000;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
  touch-action: manipulation;
}

.video-element {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.player-state-overlay {
  position: absolute;
  inset: 0;
  padding: 20px;
  text-align: center;
  background: rgba(10, 13, 20, 0.9);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  color: #f8fafc;
}

.player-state-overlay.error {
  color: #fda4af;
}

.spinner {
  width: 44px;
  height: 44px;
  border: 3px solid rgba(var(--accent-rgb, 56, 189, 248), 0.22);
  border-top-color: var(--accent, #38bdf8);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.player-footer {
  flex-shrink: 0;
  padding: 12px 18px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-top: 1px solid rgba(255, 255, 255, 0.12);
  flex-wrap: wrap;
  gap: 10px;
}

.player-footer .btn-secondary {
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: #f8fafc;
}

.player-footer .btn-secondary:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.15);
}

.player-footer button:disabled {
  opacity: 0.4 !important;
  cursor: not-allowed;
  pointer-events: none;
}

.source-tag {
  font-size: 0.82rem;
  color: #94a3b8;
  text-align: center;
}

.player-verification {
  flex-shrink: 0;
  max-height: 35dvh;
  overflow: auto;
  padding: 0.75rem;
}

@media (max-width: 768px) {
  .player-overlay {
    padding: max(8px, env(safe-area-inset-top, 0px)) max(8px, env(safe-area-inset-right, 0px))
      max(8px, env(safe-area-inset-bottom, 0px)) max(8px, env(safe-area-inset-left, 0px));
  }

  .player-modal {
    max-height: 96dvh;
  }

  .player-header {
    padding: 10px 12px;
    gap: 8px;
  }

  .anime-title {
    font-size: 1rem;
  }

  .header-actions {
    width: 100%;
    justify-content: flex-end;
    gap: 8px;
  }

  .select-group {
    flex: 1 1 130px;
    min-width: 0;
  }

  .header-select {
    flex: 1;
    min-width: 0;
    min-height: 40px;
  }

  .player-close-btn {
    min-width: 44px;
    min-height: 44px;
  }

  .player-external-btn,
  .player-tracks-btn {
    min-height: 40px;
  }

  .tracks-sheet-backdrop {
    position: fixed;
    padding: 0;
    align-items: flex-end;
    justify-content: center;
    background: rgba(0, 0, 0, 0.6);
    backdrop-filter: blur(2px);
    z-index: 360;
  }

  .tracks-sheet-panel {
    width: 100%;
    max-width: 100%;
    max-height: 76dvh;
    border-radius: 22px 22px 0 0;
    border: none;
    border-top: 1px solid rgba(255, 255, 255, 0.16);
    padding-bottom: env(safe-area-inset-bottom, 0px);
  }

  .tracks-sheet-handle {
    display: block;
    width: 38px;
    height: 4px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.28);
    margin: 10px auto 2px;
    flex-shrink: 0;
  }

  .track-option-row {
    min-height: 44px;
    padding: 10px 12px;
  }

  .external-watch-bar {
    padding: 8px 12px;
  }

  .player-footer {
    padding: 10px 12px;
    gap: 8px;
  }

  .source-tag {
    order: -1;
    flex: 1 0 100%;
    font-size: 0.78rem;
  }

  .player-footer button {
    flex: 1 1 0;
    min-width: 0;
    min-height: 44px;
    padding: 8px 10px;
    font-size: 13px;
  }
}

@media (max-height: 520px) and (orientation: landscape) {
  .player-overlay {
    padding: 0;
  }

  .player-modal {
    max-width: none;
    height: 100dvh;
    max-height: 100dvh;
    border-radius: 0;
    border: 0;
  }

  .player-header {
    padding: 6px 12px;
    gap: 8px;
    flex-wrap: nowrap;
  }

  .anime-title {
    font-size: 0.95rem;
  }

  .player-body {
    flex: 1 1 0;
    max-height: none;
    aspect-ratio: auto;
  }

  .player-footer {
    padding: 6px 12px;
    flex-wrap: nowrap;
  }

  .source-tag {
    display: none;
  }

  .player-footer button {
    min-height: 36px;
    padding: 4px 12px;
    font-size: 13px;
  }
}

:global([data-runtime='android']) .player-overlay,
:global([data-runtime='android']) .tracks-sheet-backdrop {
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
}

.chapter-skip-pill {
  position: absolute;
  right: 18px;
  bottom: 78px;
  z-index: 24;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 9px 16px;
  border-radius: 999px;
  border: 1px solid rgba(128, 211, 220, 0.72);
  background: rgba(11, 24, 29, 0.9);
  color: #e2f6f9;
  font-size: 0.86rem;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
  transition:
    bottom 0.18s cubic-bezier(0.22, 1, 0.36, 1),
    transform 0.14s ease,
    background 0.14s ease,
    border-color 0.14s ease;
}

.chapter-skip-pill:hover {
  background: rgba(18, 44, 52, 0.96);
  border-color: var(--accent, #80d3dc);
  transform: translateY(-1px);
}
.player-info-btn {
  opacity: 0.72;
  transition:
    opacity 0.15s ease,
    background 0.15s ease,
    color 0.15s ease;
}

.player-info-btn:hover,
.player-info-btn.active {
  opacity: 1;
  color: var(--accent, #38bdf8);
  background: rgba(255, 255, 255, 0.12);
}

.media-info-backdrop {
  position: absolute;
  inset: 0;
  z-index: 65;
  display: flex;
  justify-content: flex-end;
  align-items: flex-start;
  padding: 62px 18px 18px;
}

@media (max-width: 768px) {
  .media-info-backdrop {
    justify-content: center;
    padding: 54px 12px 12px;
  }
}

.media-info-panel {
  width: min(360px, calc(100vw - 32px));
  max-height: calc(100% - 20px);
  overflow-y: auto;
  border-radius: 14px;
  padding: 12px 14px;
  background: rgba(11, 15, 24, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.12);
  backdrop-filter: blur(12px);
  color: #e2e8f0;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.52);
  font-size: 12px;
}

.media-info-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  margin-bottom: 8px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.media-info-title {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #cbd5e1;
}

.media-info-title h3 {
  margin: 0;
  font-size: 12.5px;
  font-weight: 600;
  letter-spacing: 0.01em;
}

.media-info-close {
  border: none;
  background: transparent;
  color: #94a3b8;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.media-info-close:hover {
  background: rgba(255, 255, 255, 0.1);
  color: #ffffff;
}

.media-info-loading {
  padding: 10px 0;
  color: #94a3b8;
  text-align: center;
}

.media-info-grid {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.media-info-row {
  display: grid;
  grid-template-columns: 102px minmax(0, 1fr);
  gap: 8px;
  align-items: baseline;
}

.media-info-row dt {
  color: #94a3b8;
  font-weight: 500;
  font-size: 11.5px;
}

.media-info-row dd {
  margin: 0;
  color: #f1f5f9;
  font-size: 12px;
  overflow-wrap: anywhere;
}

.media-info-path-cell {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}

.media-info-path-cell code {
  flex: 1 1 auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
  color: #cbd5e1;
  overflow-wrap: anywhere;
}

.media-info-copy-btn {
  flex-shrink: 0;
  border: none;
  background: rgba(255, 255, 255, 0.08);
  color: #cbd5e1;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.media-info-copy-btn:hover {
  background: rgba(255, 255, 255, 0.18);
  color: #ffffff;
}
</style>
