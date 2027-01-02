<template>
  <div class="downloads-container fade-in">
    <!-- Header avec Statistiques -->
    <section class="dashboard-header">
      <div>
        <h1 class="page-title">{{ $t('ui.downloads') }}</h1>
        <p class="page-sub">
          {{ $t('ui.track_episodes_and_resume_interrupted_downloads') }}
        </p>
      </div>

      <div class="stats-grid compact-stats">
        <div class="stat-card">
          <strong>{{ tx(downloadStore.stats.activeCount) }}</strong>
          <span>{{ $t('ui.active_2') }}</span>
        </div>
        <div class="stat-card stat-blue">
          <strong>{{ tx(downloadStore.stats.queuedCount) }}</strong>
          <span>{{ $t('ui.pending') }}</span>
        </div>
        <div class="stat-card stat-green">
          <strong>{{ tx(formatSpeed(downloadStore.stats.totalSpeed)) }}</strong>
          <span>{{ $t('ui.total_speed') }}</span>
        </div>
        <button
          type="button"
          v-if="errorTasksCount > 0"
          class="stat-card stat-red clickable"
          :title="$t('ui.show_failed_downloads')"
          @click="tab = 'errors'"
        >
          <strong>{{ tx(errorTasksCount) }}</strong>
          <span>{{ $t('ui.failed_2') }}</span>
        </button>
      </div>
    </section>

    <!-- Toolbar Principale -->
    <section class="download-toolbar">
      <div class="download-tabs">
        <button
          class="tab-btn"
          :class="{ active: tab === 'queue' }"
          :aria-pressed="tab === 'queue'"
          type="button"
          @click="tab = 'queue'"
        >
          <span class="queue-tab-label">{{ $t('ui.active_queued') }}</span
          ><span class="queue-tab-label-mobile">{{ $t('ui.in_progress') }}</span>
          <span class="tab-badge badge-queue">{{ tx(activeAndQueuedCount) }}</span>
        </button>
        <button
          class="tab-btn"
          :class="{ active: tab === 'done' }"
          :aria-pressed="tab === 'done'"
          type="button"
          @click="tab = 'done'"
        >
          {{ $t('ui.completed') }}
          <span class="tab-badge badge-done">{{ tx(completedCount) }}</span>
        </button>
        <button
          class="tab-btn"
          :class="{ active: tab === 'errors' }"
          :aria-pressed="tab === 'errors'"
          type="button"
          @click="tab = 'errors'"
        >
          {{ $t('ui.errors') }} <span class="tab-badge badge-error">{{ tx(errorTasksCount) }}</span>
        </button>
        <button
          class="tab-btn"
          :class="{ active: tab === 'all' }"
          :aria-pressed="tab === 'all'"
          type="button"
          @click="tab = 'all'"
        >
          {{ $t('ui.all_2') }} <span class="tab-badge">{{ tx(downloadStore.tasks.length) }}</span>
        </button>
      </div>

      <button
        type="button"
        class="btn download-tools-toggle"
        :aria-expanded="isActionsOpen"
        aria-controls="download-global-actions"
        @click="isActionsOpen = !isActionsOpen"
      >
        {{ $t('ui.actions_and_settings') }}
        <span aria-hidden="true">{{ isActionsOpen ? '−' : '+' }}</span>
      </button>
      <div
        id="download-global-actions"
        class="download-actions"
        :class="{ 'actions-open': isActionsOpen }"
      >
        <span class="connection-status" role="status">{{
          downloadStore.isConnected ? $t('ui.live_updates') : $t('ui.periodic_refresh')
        }}</span>
        <!-- Actions globales selon l'onglet -->
        <button
          v-if="(tab === 'queue' || tab === 'all') && downloadStore.stats.activeCount > 0"
          class="btn btn-sm"
          type="button"
          :title="$t('ui.pause_all_active_downloads')"
          @click="performAction(() => downloadStore.pauseAll())"
        >
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M8 5v14M16 5v14" />
          </svg>
          {{ $t('ui.pause_all') }}
        </button>

        <button
          v-if="
            (tab === 'queue' || tab === 'all') &&
            downloadStore.tasks.some((task) => task.status === 'paused')
          "
          class="btn btn-success btn-sm"
          type="button"
          :title="$t('ui.resume_all_paused_downloads')"
          @click="performAction(() => downloadStore.resumeAll())"
        >
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M7 4v16l13-8Z" />
          </svg>
          {{ $t('ui.resume_all') }}
        </button>

        <button
          v-if="tab === 'done'"
          class="btn btn-sm"
          type="button"
          :disabled="isVerifyingAll"
          :aria-label="$t('ui.verify_all_downloaded_video_files')"
          :title="$t('ui.verify_all_downloaded_video_files')"
          @click="verifyAll"
        >
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <path d="m9 12 2 2 4-4" />
          </svg>
          {{ isVerifyingAll ? $t('ui.checking_2') : $t('ui.verify_integrity') }}
        </button>

        <button
          v-if="tab === 'errors'"
          class="btn btn-warning btn-sm"
          type="button"
          :aria-label="$t('ui.retry_all_failed_downloads')"
          :title="$t('ui.retry_all_failed_downloads')"
          @click="retryAllErrors"
        >
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M21 12a9 9 0 1 1-3-6.7" />
            <path d="M21 3v6h-6" />
          </svg>
          {{ $t('ui.retry_all') }}
        </button>

        <button
          v-if="(tab === 'queue' || tab === 'all') && activeAndQueuedCount > 0"
          class="btn btn-danger-outline btn-sm"
          type="button"
          :title="$t('ui.cancel_all_downloads')"
          @click="confirmCancelAll"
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
            <path d="m15 9-6 6M9 9l6 6" />
          </svg>
          {{ $t('ui.cancel_all') }}
        </button>

        <button
          v-if="tab === 'done' || tab === 'errors'"
          class="btn btn-danger-outline btn-sm"
          type="button"
          :aria-label="$t('ui.clear_tasks_in_this_view')"
          :title="$t('ui.clear_tasks_in_this_view')"
          @click="performAction(() => downloadStore.cleanCompleted())"
        >
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M3 6h18" />
            <path d="M8 6V4h8v2" />
            <path d="m19 6-1 14H6L5 6" />
          </svg>
          {{ $t('ui.clear') }}
        </button>

        <!-- Bouton Accordéon Réglages Rapides -->
        <button
          class="btn btn-icon-round"
          :class="{ active: isSettingsOpen }"
          type="button"
          :aria-label="$t('ui.quick_bandwidth_and_download_settings')"
          :title="$t('ui.quick_bandwidth_and_download_settings')"
          @click="isSettingsOpen = !isSettingsOpen"
        >
          <svg
            width="17"
            height="17"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <circle cx="12" cy="12" r="3" />
            <path
              d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"
            />
          </svg>
        </button>
      </div>
    </section>

    <!-- Panneau Déroulant des Réglages Rapides (In-Page Accordion) -->
    <Transition name="expand">
      <section v-if="isSettingsOpen" class="quick-settings-panel">
        <div class="quick-settings-header">
          <div class="quick-settings-title">
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <circle cx="12" cy="12" r="3" />
              <path
                d="M19 12a7 7 0 0 0-.1-1l2-1.5-2-3.4-2.4 1a7 7 0 0 0-1.8-1L14.4 3H9.6L9.2 6.1a7 7 0 0 0-1.8 1L5 6.1l-2 3.4L5 11a7 7 0 0 0 0 2l-2 1.5 2 3.4 2.4-1a7 7 0 0 0 1.8 1l.4 3.1h4.8l.4-3.1a7 7 0 0 0 1.8-1l2.4 1 2-3.4-2-1.5a7 7 0 0 0 .1-1Z"
              />
            </svg>
            <span>{{ $t('ui.quick_download_settings') }}</span>
          </div>
          <button class="btn btn-sm btn-primary" :disabled="isSavingSettings" @click="saveSettings">
            {{ isSavingSettings ? $t('ui.saving') : $t('ui.apply') }}
          </button>
        </div>

        <div class="quick-settings-grid">
          <!-- Téléchargements simultanés -->
          <div class="qs-item">
            <label class="qs-label">{{ $t('ui.simultaneous_downloads') }}</label>
            <div class="qs-control">
              <input
                v-model.number="quickSettings.maxConcurrentDownloads"
                type="number"
                class="input-premium qs-number-input"
                min="1"
                max="10"
              />
              <span class="qs-hint">{{ $t('ui.maximum_parallel_streams_1_10') }}</span>
            </div>
          </div>

          <!-- Limite de débit globale -->
          <div class="qs-item qs-item-wide">
            <label class="qs-label">{{ $t('ui.global_speed_limit_kb_s') }}</label>
            <div class="qs-control-col">
              <div class="qs-input-row">
                <input
                  v-model.number="quickSettings.globalSpeedLimitKb"
                  type="number"
                  class="input-premium qs-number-input"
                  :placeholder="$t('ui.unlimited')"
                  min="0"
                />
                <span class="qs-unit"
                  >{{ $t('ui.kb_s') }}
                  {{
                    quickSettings.globalSpeedLimitKb
                      ? $t('ui.mb_s', { p0: (quickSettings.globalSpeedLimitKb / 1024).toFixed(1) })
                      : $t('ui.unlimited_2')
                  }}</span
                >
              </div>
              <!-- Presets rapides en 1 clic -->
              <div class="speed-presets">
                <button
                  type="button"
                  class="preset-chip"
                  :class="{
                    active:
                      !quickSettings.globalSpeedLimitKb || quickSettings.globalSpeedLimitKb === 0,
                  }"
                  @click="quickSettings.globalSpeedLimitKb = 0"
                >
                  {{ $t('ui.unlimited') }}
                </button>
                <button
                  type="button"
                  class="preset-chip"
                  :class="{ active: quickSettings.globalSpeedLimitKb === 1024 }"
                  @click="quickSettings.globalSpeedLimitKb = 1024"
                >
                  {{ $t('ui.k_1_mb_s') }}
                </button>
                <button
                  type="button"
                  class="preset-chip"
                  :class="{ active: quickSettings.globalSpeedLimitKb === 3072 }"
                  @click="quickSettings.globalSpeedLimitKb = 3072"
                >
                  {{ $t('ui.k_3_mb_s') }}
                </button>
                <button
                  type="button"
                  class="preset-chip"
                  :class="{ active: quickSettings.globalSpeedLimitKb === 5120 }"
                  @click="quickSettings.globalSpeedLimitKb = 5120"
                >
                  {{ $t('ui.k_5_mb_s') }}
                </button>
                <button
                  type="button"
                  class="preset-chip"
                  :class="{ active: quickSettings.globalSpeedLimitKb === 10240 }"
                  @click="quickSettings.globalSpeedLimitKb = 10240"
                >
                  {{ $t('ui.k_10_mb_s') }}
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>
    </Transition>

    <!-- Indication de réorganisation si file d'attente active -->
    <div v-if="tab === 'queue' && queuedTasks.length > 1" class="queue-reorder-hint">
      <svg
        width="15"
        height="15"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
      >
        <path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
      </svg>
      <span
        >{{ $t('ui.drag_queued_tasks_using_the_handle') }} <strong>::</strong>
        {{ $t('ui.or_use_the_buttons_to_reorder_priority') }}</span
      >
    </div>

    <!-- Réordonnancement rapide des groupes de sources en attente -->
    <div
      v-if="tab === 'queue' && queuedSourceGroups.length > 1"
      class="queue-source-groups"
      data-testid="queue-source-groups"
    >
      <div v-for="(grp, idx) in queuedSourceGroups" :key="grp.source" class="queue-source-pill">
        <span>{{ grp.source }} ({{ grp.count }})</span>
        <button
          v-if="idx > 0"
          type="button"
          class="queue-source-move-btn"
          :title="$t('ui.move_source_up')"
          :aria-label="$t('ui.move_source_up')"
          @click="moveSourceGroup(grp.source, 'up')"
        >
          ↑
        </button>
        <button
          v-if="idx < queuedSourceGroups.length - 1"
          type="button"
          class="queue-source-move-btn"
          :title="$t('ui.move_source_down')"
          :aria-label="$t('ui.move_source_down')"
          @click="moveSourceGroup(grp.source, 'down')"
        >
          ↓
        </button>
      </div>
    </div>

    <!-- Empty State -->
    <div v-if="filteredTasks.length === 0" class="empty-state">
      <div class="empty-icon-circle">
        <svg
          width="32"
          height="32"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
        >
          <path d="M12 3v11" />
          <path d="m7 10 5 5 5-5" />
          <path d="M5 20h14" />
        </svg>
      </div>
      <h3>{{ tx(emptyStateTitle) }}</h3>
      <p>{{ tx(emptyStateDescription) }}</p>
      <router-link to="/" class="btn btn-primary" style="margin-top: 14px">
        {{ $t('ui.search_anime_2') }}
      </router-link>
    </div>

    <details v-if="downloadChallenges.length" class="download-verification">
      <summary>{{ $t('ui.verification_required') }} · {{ downloadChallenges.length }}</summary>
      <VerificationPrompt :challenges="downloadChallenges" />
    </details>
    <!-- Liste des Tâches -->
    <div v-if="filteredTasks.length" class="tasks-table">
      <div
        v-for="task in filteredTasks"
        :key="task.id"
        class="task-row-card"
        :class="[
          `status-${task.status}`,
          {
            'is-dragging': draggedTaskId === task.id,
            'has-export-error': task.exportStatus === 'EXPORT_FAILED',
          },
        ]"
        :draggable="tab === 'queue' && task.status === 'queued'"
        @dragstart="onDragStart(task, $event)"
        @dragover.prevent="onDragOver(task, $event)"
        @drop="onDrop(task, $event)"
        @dragend="onDragEnd"
      >
        <!-- Poignée Drag & Drop + Index de priorité pour la file d'attente -->
        <div
          v-if="tab === 'queue' && task.status === 'queued'"
          class="task-drag-handle"
          :title="$t('ui.drag_to_reorder_priority')"
        >
          <span class="queue-order-badge">{{ tx(getQueueIndex(task.id)) }}</span>
          <span class="drag-dots">⋮⋮</span>
        </div>

        <!-- Cover Avatar / Poster de l'animé -->
        <div class="task-cover">
          <img
            v-if="getAnimePoster(task.animeName)"
            :src="getAnimePoster(task.animeName)!"
            :alt="tx(task.animeName)"
            class="task-cover-img"
            loading="lazy"
          />
          <div v-else class="task-cover-fallback">
            {{ tx(getInitials(task.animeName)) }}
          </div>
        </div>

        <!-- Informations Principales & Progression -->
        <div class="task-col-main">
          <div class="task-title-line">
            <strong class="task-anime-title" :title="tx(task.animeName)">{{
              tx(task.animeName)
            }}</strong>
            <span class="badge" :class="getStatusBadgeClass(task)">{{
              tx(getStatusLabel(task))
            }}</span>
            <span v-if="task.version" class="quality-tag">{{ tx(task.version) }}</span>
            <span v-if="task.selectedQuality" class="quality-tag">{{
              tx(task.selectedQuality)
            }}</span>
            <span v-if="task.source" class="source-tag">{{ tx(task.source) }}</span>
          </div>

          <div class="task-meta-line">
            <span class="task-ep-number">{{ $t('ui.episode') }} {{ tx(task.episodeNumber) }}</span>
            <span v-if="task.fileName" class="task-filename" :title="tx(task.fileName)"
              >• {{ tx(task.fileName) }}</span
            >
            <span v-if="task.scheduledStartTime" class="task-scheduled-time">
              {{ $t('ui.scheduled') }} {{ tx(formatDateTime(task.scheduledStartTime)) }}
            </span>
          </div>

          <div
            v-if="task.status === 'completed'"
            class="task-compact-meta"
            data-testid="task-compact-meta"
          >
            <span class="compact-ep">Ép. {{ tx(task.episodeNumber) }}</span>
            <span v-if="task.totalBytes || task.bytesDownloaded" class="compact-sep">•</span>
            <span v-if="task.totalBytes || task.bytesDownloaded">{{
              formatBytes(task.totalBytes || task.bytesDownloaded)
            }}</span>
            <span v-if="task.version" class="compact-sep">•</span>
            <span v-if="task.version" class="compact-pill">{{ tx(task.version) }}</span>
            <span v-if="getTaskFormatBadge(task)" class="compact-pill compact-pill-fmt">{{
              getTaskFormatBadge(task)
            }}</span>
            <span
              v-if="task.verificationStatus === 'VALID'"
              class="compact-valid-dot"
              :title="$t('ui.stream_integrity_check')"
              aria-hidden="true"
              >✓</span
            >
          </div>

          <!-- Barre de progression intelligente -->
          <p
            v-for="warning in task.outputWarnings || []"
            :key="warning"
            class="task-phase-description"
            role="status"
          >
            {{ tx(warning) }}
          </p>
          <p v-if="phaseDescription(task)" class="task-phase-description">
            {{ tx(phaseDescription(task)) }}
          </p>
          <div
            class="progress-bar-container"
            :class="{
              indeterminate:
                !task.totalBytes && getVisualProgress(task) <= 0 && task.status === 'downloading',
            }"
            role="progressbar"
            :aria-label="$t('ui.episode_progress', { p0: task.episodeNumber })"
            :aria-valuenow="
              task.totalBytes || getVisualProgress(task) > 0 || task.status === 'completed'
                ? getVisualProgress(task)
                : undefined
            "
            :aria-valuetext="progressText(task)"
            aria-valuemin="0"
            aria-valuemax="100"
          >
            <div
              class="progress-bar-fill"
              :class="{
                active: task.status === 'downloading',
                paused: task.status === 'paused',
                error: task.status === 'error' || task.status === 'failed',
                completed: task.status === 'completed',
              }"
              :style="{ width: `${getVisualProgress(task)}%` }"
            ></div>
          </div>

          <!-- Métriques de téléchargement & Vérification -->
          <div class="task-stats-line">
            <div class="task-stats-left">
              <span>{{ tx(progressText(task)) }}</span>

              <!-- Badge de vérification d'intégrité -->
              <span
                v-if="task.verificationStatus && task.verificationStatus !== 'UNVERIFIED'"
                class="verif-badge"
                :class="getVerifBadgeClass(task.verificationStatus)"
                :title="
                  task.verificationError
                    ? tx(task.verificationError)
                    : $t('ui.stream_integrity_check')
                "
              >
                <svg
                  v-if="task.verificationStatus === 'VALID'"
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2.5"
                >
                  <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                  <path d="m9 12 2 2 4-4" />
                </svg>
                <svg
                  v-else
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2.5"
                >
                  <circle cx="12" cy="12" r="10" />
                  <line x1="12" y1="8" x2="12" y2="12" />
                  <line x1="12" y1="16" x2="12.01" y2="16" />
                </svg>
                {{ tx(formatVerifLabel(task)) }}
              </span>
            </div>

            <div class="task-stats-right">
              <span v-if="task.status === 'downloading'" class="live-speed">
                {{ tx(formatSpeed(task.downloadSpeed)) }}
                <span v-if="task.eta && task.eta > 0" class="live-eta"
                  >• ETA {{ tx(formatEta(task.eta)) }}</span
                >
              </span>

              <!-- Badge / Bouton Limite de débit par tâche -->
              <button
                v-if="
                  task.status === 'downloading' ||
                  task.status === 'queued' ||
                  task.status === 'paused'
                "
                type="button"
                class="speed-limit-chip"
                :aria-label="
                  task.maxSpeedLimit && task.maxSpeedLimit > 0
                    ? $t('ui.current_cap_kb_s_click_to_modify', {
                        p0: Math.round(task.maxSpeedLimit / 1024),
                      })
                    : $t('ui.set_a_speed_limit_for_this_download')
                "
                :title="
                  task.maxSpeedLimit && task.maxSpeedLimit > 0
                    ? $t('ui.current_cap_kb_s_click_to_modify', {
                        p0: Math.round(task.maxSpeedLimit / 1024),
                      })
                    : $t('ui.set_a_speed_limit_for_this_download')
                "
                @click="openSpeedLimitModal(task)"
              >
                <span style="display: inline-flex; align-items: center; gap: 4px"
                  ><Zap :size="13" aria-hidden="true" />
                  {{
                    task.maxSpeedLimit && task.maxSpeedLimit > 0
                      ? $t('ui.kb_s_2', { p0: Math.round(task.maxSpeedLimit / 1024) })
                      : $t('ui.limit')
                  }}</span
                >
              </button>
            </div>
          </div>

          <ExportStatusNotice :task="task" :native="androidStorage" />
          <!-- Alerte explicite si erreur / flux endommagé -->
          <div
            v-if="
              task.error ||
              (task.verificationStatus &&
                task.verificationStatus !== 'VALID' &&
                task.verificationStatus !== 'UNVERIFIED')
            "
            class="task-error-box"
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
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            <span>{{
              task.error || task.verificationError
                ? tx(task.error || task.verificationError)
                : $t('ui.container_anomaly')
            }}</span>
          </div>
        </div>

        <!-- Boutons d'Action Contextuels -->
        <div class="task-col-actions">
          <button
            v-if="
              task.savePath &&
              (task.status === 'completed' ||
                (['error', 'failed', 'paused'].includes(task.status) &&
                  (task.progress >= 100 ||
                    ((task.downloadedBytes ?? 0) > 0 &&
                      (task.totalBytes ?? 0) > 0 &&
                      (task.downloadedBytes ?? 0) >= (task.totalBytes ?? 0)))))
            "
            type="button"
            class="btn btn-sm"
            :class="{ 'mobile-compact-hide': task.status === 'completed' }"
            @click="outputTask = task"
          >
            {{ $t('ui.tracks_and_format') }}
          </button>
          <!-- Actif : Pause & Annuler -->
          <template
            v-if="
              task.status === 'downloading' &&
              !['assembling', 'muxing', 'verifying'].includes(task.phase || '')
            "
          >
            <button
              class="btn btn-sm btn-icon"
              :aria-label="$t('ui.pause')"
              :title="$t('ui.pause')"
              @click="performAction(() => downloadStore.pauseDownload(task.id))"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M8 5v14M16 5v14" />
              </svg>
            </button>
            <button
              class="btn btn-danger-outline btn-sm btn-icon"
              :aria-label="$t('ui.cancel_download')"
              :title="$t('ui.cancel_download')"
              @click="performAction(() => downloadStore.cancelDownload(task.id))"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </template>

          <!-- En pause : Reprendre & Annuler -->
          <template v-else-if="task.status === 'paused'">
            <button
              class="btn btn-success btn-sm btn-icon"
              :aria-label="$t('ui.resume')"
              :title="$t('ui.resume')"
              @click="performAction(() => downloadStore.resumeDownload(task.id))"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M7 4v16l13-8Z" />
              </svg>
            </button>
            <button
              class="btn btn-danger-outline btn-sm btn-icon"
              :aria-label="$t('ui.cancel')"
              :title="$t('ui.cancel')"
              @click="performAction(() => downloadStore.cancelDownload(task.id))"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </template>

          <!-- En file d'attente : Monter en tête, Prioriser la série, Annuler -->
          <template v-else-if="task.status === 'queued'">
            <button
              class="btn btn-sm btn-icon"
              :aria-label="$t('ui.move_to_the_front_of_the_queue')"
              :title="$t('ui.move_to_the_front_of_the_queue')"
              @click="moveTaskToTop(task)"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <polyline points="18 15 12 9 6 15" />
              </svg>
            </button>
            <button
              class="btn btn-sm btn-icon"
              :aria-label="$t('ui.prioritize_all_episodes_of_this_series')"
              :title="$t('ui.prioritize_all_episodes_of_this_series')"
              @click="moveSeriesToTop(task)"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <polygon points="12 2 2 7 12 12 22 7 12 2" />
                <polyline points="2 17 12 22 22 17" />
                <polyline points="2 12 12 17 22 12" />
              </svg>
            </button>
            <button
              class="btn btn-danger-outline btn-sm btn-icon"
              :aria-label="$t('ui.cancel')"
              :title="$t('ui.cancel')"
              @click="performAction(() => downloadStore.cancelDownload(task.id))"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </template>

          <template v-else-if="task.status === 'verification_required'">
            <template
              v-if="task.verificationDomain && verification.job?.domain === task.verificationDomain"
            >
              <button
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="verification.busy"
                @click="completeTaskVerification()"
              >
                {{ $t('ui.i_have_completed_verification') }}
              </button>
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                :disabled="verification.busy"
                @click="verification.cancel()"
              >
                {{ $t('ui.close_window') }}
              </button>
            </template>
            <button
              v-else-if="
                task.verificationDomain && verification.preferredMode(task.verificationDomain)
              "
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="verification.busy || Boolean(verification.job)"
              @click="startTaskVerification(task)"
            >
              {{ tx(verificationPrimaryLabel(task.verificationDomain)) }}
            </button>
            <a
              v-else-if="task.verificationUrl"
              class="btn btn-secondary btn-sm"
              :href="task.verificationUrl"
              target="_blank"
              rel="noopener noreferrer"
              >{{ $t('ui.open_in_a_new_tab') }}</a
            >
            <ProxyRotationButton v-if="task.verificationDomain" :domain="task.verificationDomain" />
            <button
              class="btn btn-danger-outline btn-sm"
              @click="performAction(() => downloadStore.cancelDownload(task.id))"
            >
              {{ $t('ui.cancel') }}
            </button>
          </template>

          <!-- Terminé : Lire (Mode Cinéma local), Vérifier l'intégrité, Supprimer -->
          <template v-else-if="task.status === 'completed'">
            <button
              v-if="androidStorage"
              class="btn btn-secondary btn-sm"
              :class="{
                'mobile-compact-hide':
                  task.exportStatus !== 'EXPORT_FAILED' && task.exportStatus !== 'PENDING',
              }"
              :aria-label="
                task.exportStatus === 'EXPORT_FAILED' || task.exportStatus === 'PENDING'
                  ? $t('ui.retry_export')
                  : $t('ui.export_to_storage')
              "
              :title="$t('ui.export_to_storage')"
              :disabled="exportingTask === String(task.id) || task.exportStatus === 'EXPORTING'"
              @click="exportToStorage(task)"
            >
              {{
                task.exportStatus === 'EXPORT_FAILED' || task.exportStatus === 'PENDING'
                  ? $t('ui.retry_export')
                  : $t('ui.export')
              }}
            </button>
            <RouterLink
              v-if="androidStorage && (task.exportError || task.error)"
              class="btn btn-secondary btn-sm"
              to="/settings?tab=storage"
              >{{ $t('ui.android_permissions') }}</RouterLink
            >
            <button
              class="btn btn-primary btn-sm btn-icon task-play-btn"
              :aria-label="$t('ui.play_local_video_cinema_mode')"
              :title="$t('ui.play_local_video_cinema_mode')"
              @click="playTask(task)"
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor">
                <path d="M7 4v16l13-8Z" />
              </svg>
            </button>
            <button
              v-if="playerStore.canLaunchExternal"
              class="btn btn-secondary btn-sm btn-icon mobile-compact-hide"
              :disabled="playerStore.externalLaunching"
              :aria-label="$t('ui.open_in_external_player')"
              :title="$t('ui.open_in_external_player')"
              @click="playTaskExternal(task)"
            >
              <ExternalLink :size="15" aria-hidden="true" />
            </button>
            <button
              class="btn btn-sm btn-icon mobile-compact-hide"
              :aria-label="$t('ui.check_mp4_file_integrity')"
              :title="$t('ui.check_mp4_file_integrity')"
              @click="verifySingleTask(task)"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                <path d="m9 12 2 2 4-4" />
              </svg>
            </button>
            <button
              v-if="
                task.verificationStatus &&
                task.verificationStatus !== 'VALID' &&
                task.verificationStatus !== 'UNVERIFIED'
              "
              class="btn btn-warning btn-sm btn-icon mobile-compact-hide"
              :aria-label="$t('ui.corrupted_file_download_again')"
              :title="$t('ui.corrupted_file_download_again')"
              @click="redownloadTask(task)"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M21 12a9 9 0 1 1-3-6.7" />
                <path d="M21 3v6h-6" />
              </svg>
            </button>
            <button
              class="btn btn-danger-outline btn-sm btn-icon mobile-compact-hide"
              :aria-label="$t('ui.remove_from_list')"
              :title="$t('ui.remove_from_list')"
              @click="removeTask(task)"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <polyline points="3 6 5 6 21 6" />
                <path
                  d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
                />
              </svg>
            </button>
          </template>

          <!-- Erreur / Annulé : Re-télécharger proprement (Smart Redownload) & Supprimer -->
          <template
            v-else-if="
              task.status === 'error' || task.status === 'failed' || task.status === 'cancelled'
            "
          >
            <ProxyRotationButton
              v-if="task.status !== 'cancelled' && task.verificationDomain"
              :domain="task.verificationDomain"
              :retry="
                async () => {
                  await redownloadTask(task)
                }
              "
            />
            <button
              class="btn btn-warning btn-sm"
              :aria-label="$t('ui.remove_the_corrupted_file_and_restart_with_a_fre')"
              :title="$t('ui.remove_the_corrupted_file_and_restart_with_a_fre')"
              @click="redownloadTask(task)"
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M21 12a9 9 0 1 1-3-6.7" />
                <path d="M21 3v6h-6" />
              </svg>
              <span>{{ $t('ui.retry') }}</span>
            </button>
            <button
              class="btn btn-danger-outline btn-sm btn-icon"
              :aria-label="$t('ui.remove_from_list')"
              :title="$t('ui.remove_from_list')"
              @click="removeTask(task)"
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <polyline points="3 6 5 6 21 6" />
                <path
                  d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
                />
              </svg>
            </button>
          </template>

          <!-- Menu 3 points verticaux (priorisation & gestion de série dans la file) -->
          <div class="task-overflow-wrap" @click.stop>
            <button
              type="button"
              class="btn btn-sm btn-icon task-overflow-btn"
              :aria-label="$t('ui.more_options')"
              :title="$t('ui.more_options')"
              :aria-expanded="openTaskMenuId === String(task.id)"
              :data-testid="`task-overflow-${task.id}`"
              @click="toggleTaskMenu(task.id, $event)"
            >
              <MoreVertical :size="16" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <Teleport to="body">
      <div v-if="activeTaskMenu" class="task-overflow-backdrop" @click.self="closeTaskMenu">
        <div
          class="task-overflow-menu"
          role="menu"
          :data-testid="`task-overflow-menu-${activeTaskMenu.id}`"
          :style="taskMenuStyle"
          @click.stop
          @touchstart.passive="taskMenuSwipe.onTouchStart"
          @touchmove.passive="taskMenuSwipe.onTouchMove"
          @touchend="taskMenuSwipe.onTouchEnd"
          @touchcancel="taskMenuSwipe.onTouchCancel"
        >
          <div class="task-overflow-handle" aria-hidden="true"></div>
          <div class="task-overflow-sheet-head">
            <span class="task-overflow-sheet-title">{{ activeTaskMenu.animeName }}</span>
            <span class="task-overflow-sheet-sub">
              {{ $t('ui.episode') }} {{ activeTaskMenu.episodeNumber }}
            </span>
          </div>
          <template v-if="activeTaskMenu.status === 'queued' || activeTaskMenu.status === 'paused'">
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="runTaskMenuAction(activeTaskMenu, (t) => downloadStore.moveTaskToTop(t.id))"
            >
              {{ $t('ui.move_to_top') }}
            </button>
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item task-overflow-accent"
              @click="
                runTaskMenuAction(activeTaskMenu, (t) =>
                  downloadStore.moveSeriesToTop(t.animeName, t.source),
                )
              "
            >
              {{ $t('ui.move_series_up') }}
            </button>
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="
                runTaskMenuAction(activeTaskMenu, (t) => downloadStore.moveTaskToBottom(t.id))
              "
            >
              {{ $t('ui.move_to_bottom') }}
            </button>
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="
                runTaskMenuAction(activeTaskMenu, (t) =>
                  downloadStore.moveSeriesToBottom(t.animeName, t.source),
                )
              "
            >
              {{ $t('ui.move_series_down') }}
            </button>
            <div class="task-overflow-divider"></div>
          </template>
          <template v-else-if="activeTaskMenu.status === 'downloading'">
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item task-overflow-accent"
              @click="
                runTaskMenuAction(activeTaskMenu, (t) =>
                  downloadStore.moveSeriesToTop(t.animeName, t.source),
                )
              "
            >
              {{ $t('ui.move_series_up') }}
            </button>
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="
                runTaskMenuAction(activeTaskMenu, (t) =>
                  downloadStore.moveSeriesToBottom(t.animeName, t.source),
                )
              "
            >
              {{ $t('ui.move_series_down') }}
            </button>
            <div class="task-overflow-divider"></div>
          </template>
          <button
            v-if="
              ['queued', 'paused', 'downloading', 'verification_required'].includes(
                activeTaskMenu.status,
              )
            "
            type="button"
            role="menuitem"
            class="task-overflow-item task-overflow-danger"
            @click="runTaskMenuAction(activeTaskMenu, (t) => downloadStore.cancelDownload(t.id))"
          >
            {{ $t('ui.cancel') }}
          </button>
          <button
            v-if="
              ['queued', 'paused', 'downloading', 'verification_required'].includes(
                activeTaskMenu.status,
              )
            "
            type="button"
            role="menuitem"
            class="task-overflow-item task-overflow-danger"
            @click="
              runTaskMenuAction(activeTaskMenu, (t) =>
                downloadStore.cancelSeries(t.animeName, t.source),
              )
            "
          >
            {{ $t('ui.cancel_series') }}
          </button>
          <template v-else-if="activeTaskMenu.status === 'completed'">
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item task-overflow-accent"
              @click="runCompletedMenuPlay(activeTaskMenu)"
            >
              {{ $t('ui.play_local_video_cinema_mode') }}
            </button>
            <button
              v-if="playerStore.canLaunchExternal"
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="runCompletedMenuExternal(activeTaskMenu)"
            >
              {{ $t('ui.open_in_external_player') }}
            </button>
            <button
              v-if="activeTaskMenu.savePath"
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="openCompletedMenuTracks(activeTaskMenu)"
            >
              {{ $t('ui.tracks_and_format') }}
            </button>
            <button
              v-if="androidStorage"
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="runCompletedMenuExport(activeTaskMenu)"
            >
              {{
                activeTaskMenu.exportStatus === 'EXPORT_FAILED' ||
                activeTaskMenu.exportStatus === 'PENDING'
                  ? $t('ui.retry_export')
                  : $t('ui.export_to_storage')
              }}
            </button>
            <button
              type="button"
              role="menuitem"
              class="task-overflow-item"
              @click="runCompletedMenuVerify(activeTaskMenu)"
            >
              {{ $t('ui.check_mp4_file_integrity') }}
            </button>
            <div class="task-overflow-divider"></div>
          </template>
          <button
            v-if="activeTaskMenu.animeUrl"
            type="button"
            role="menuitem"
            class="task-overflow-item"
            @click="openTaskAnime(activeTaskMenu)"
          >
            {{ $t('ui.show_anime') }}
          </button>
          <button
            v-if="activeTaskMenu.status === 'completed'"
            type="button"
            role="menuitem"
            class="task-overflow-item task-overflow-danger"
            @click="runCompletedMenuRemove(activeTaskMenu)"
          >
            {{ $t('ui.remove_from_list') }}
          </button>
        </div>
      </div>
    </Teleport>

    <OutputTracksDialog
      v-if="outputTask"
      :task="outputTask"
      @close="outputTask = null"
      @saved="outputSaved"
    />
    <!-- Modale Réglage Plafond Débit Tâche Individuelle -->
    <ConfirmDialog
      :open="Boolean(speedModalTask)"
      :title="`${$t('ui.speed_limit')} ${speedModalTask?.animeName || ''} (Ep. ${speedModalTask?.episodeNumber || ''})`"
      :confirm-label="$t('ui.apply')"
      :busy="speedLimitSaving"
      @cancel="speedModalTask = null"
      @confirm="applyTaskSpeedLimit"
    >
      <p class="modal-sub">
        {{ $t('ui.set_a_speed_limit_for_this_stream_without_limiti') }}
      </p>
      <div class="modal-input-group">
        <input
          v-model.number="taskSpeedLimitInput"
          type="number"
          class="input-premium"
          :aria-label="$t('ui.speed_limit')"
          :placeholder="$t('ui.example_500_for_500_kb_s_0_unlimited')"
          min="0"
        />
        <span class="modal-unit">{{ $t('ui.kb_s') }}</span>
      </div>
      <div class="speed-presets" style="margin-top: 12px">
        <button type="button" class="preset-chip" @click="taskSpeedLimitInput = 0">
          {{ $t('ui.unlimited') }}
        </button>
        <button type="button" class="preset-chip" @click="taskSpeedLimitInput = 500">
          {{ $t('ui.k_500_kb_s') }}
        </button>
        <button type="button" class="preset-chip" @click="taskSpeedLimitInput = 1024">
          {{ $t('ui.k_1_mb_s') }}
        </button>
        <button type="button" class="preset-chip" @click="taskSpeedLimitInput = 2048">
          {{ $t('ui.k_2_mb_s') }}
        </button>
      </div>
    </ConfirmDialog>

    <ConfirmDialog
      :open="cancelAllDialogOpen"
      :title="$t('ui.cancel_all_downloads_2')"
      :confirm-label="$t('ui.cancel_all')"
      :busy="cancellingAll"
      danger
      @cancel="cancelAllDialogOpen = false"
      @confirm="executeCancelAll"
    >
      <p>{{ $t('ui.cancel_all_active_and_queued_downloads') }}</p>
    </ConfirmDialog>
  </div>
</template>

<script setup lang="ts">
import { ExternalLink, MoreVertical, Zap } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { language, tx } from '@/utils/locale'
import { resolveImageUrl } from '@/utils/media'
import ProxyRotationButton from '@/components/ProxyRotationButton.vue'
import VerificationPrompt from '@/components/VerificationPrompt.vue'
import ExportStatusNotice from '@/components/ExportStatusNotice.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import OutputTracksDialog from '@/components/OutputTracksDialog.vue'
import { ref, computed, watch, onMounted, onActivated, onUnmounted } from 'vue'
import { useDownloadStore } from '@/stores/downloads'
import { useLibraryStore } from '@/stores/library'
import { isAndroidEngineBooting, waitForAndroidEngine } from '@/utils/platform'
import { usePlayerStore } from '@/stores/player'
import { useNotifications } from '@/stores/notifications'
import { useVerificationStore } from '@/stores/verification'
import { usePullToRefresh } from '@/utils/pullRefresh'
import { useSwipeDismiss } from '@/utils/swipeDismiss'
import type { DownloadTask, Episode } from '@/types'
import { api } from '@/api/client'
import { useI18n } from 'vue-i18n'

const { t: tUi } = useI18n()
const router = useRouter()
defineOptions({ name: 'DownloadsView' })
const notifications = useNotifications()
const downloadStore = useDownloadStore()
const verification = useVerificationStore()
const outputTask = ref<DownloadTask | null>(null)
const openTaskMenuId = ref<string | null>(null)
const taskMenuPos = ref<Record<string, string>>({})

const activeTaskMenu = computed<DownloadTask | null>(() => {
  if (!openTaskMenuId.value) return null
  return downloadStore.tasks.find((t) => String(t.id) === openTaskMenuId.value) || null
})

function closeTaskMenu() {
  openTaskMenuId.value = null
}
const taskMenuSwipe = useSwipeDismiss(closeTaskMenu)

const taskMenuStyle = computed<Record<string, string> | undefined>(() => {
  const isMobile = typeof window !== 'undefined' && window.innerWidth <= 768
  if (isMobile) {
    return taskMenuSwipe.swipeStyle.value
  }
  return taskMenuPos.value
})

function onTaskMenuKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && openTaskMenuId.value) {
    closeTaskMenu()
  }
}

function toggleTaskMenu(taskId: number | string, event?: MouseEvent) {
  const key = String(taskId)
  if (openTaskMenuId.value === key) {
    openTaskMenuId.value = null
    return
  }
  if (typeof window !== 'undefined' && window.innerWidth > 768 && event?.currentTarget) {
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
    const menuEstHeight = 270
    const rightPx = Math.max(12, Math.round(window.innerWidth - rect.right))
    if (rect.bottom + menuEstHeight > window.innerHeight - 16 && rect.top > 180) {
      const bottomPx = Math.max(12, Math.round(window.innerHeight - rect.top + 6))
      taskMenuPos.value = { right: `${rightPx}px`, bottom: `${bottomPx}px`, top: 'auto' }
    } else {
      const topPx = Math.min(
        Math.round(rect.bottom + 6),
        Math.max(12, window.innerHeight - menuEstHeight - 12),
      )
      taskMenuPos.value = { right: `${rightPx}px`, top: `${topPx}px`, bottom: 'auto' }
    }
  } else {
    taskMenuPos.value = {}
  }
  openTaskMenuId.value = key
}
async function runTaskMenuAction(
  task: DownloadTask,
  action: (target: DownloadTask) => Promise<unknown>,
) {
  openTaskMenuId.value = null
  await performAction(() => action(task))
}
function openTaskAnime(task: DownloadTask) {
  openTaskMenuId.value = null
  if (!task.animeUrl) return
  void router.push({
    path: '/anime',
    query: { url: task.animeUrl, source: task.source || '' },
  })
}
function runCompletedMenuPlay(task: DownloadTask) {
  openTaskMenuId.value = null
  void playTask(task)
}
function runCompletedMenuExternal(task: DownloadTask) {
  openTaskMenuId.value = null
  void playTaskExternal(task)
}
function openCompletedMenuTracks(task: DownloadTask) {
  openTaskMenuId.value = null
  outputTask.value = task
}
function runCompletedMenuExport(task: DownloadTask) {
  openTaskMenuId.value = null
  void exportToStorage(task)
}
function runCompletedMenuVerify(task: DownloadTask) {
  openTaskMenuId.value = null
  void verifySingleTask(task)
}
function runCompletedMenuRemove(task: DownloadTask) {
  openTaskMenuId.value = null
  void removeTask(task)
}
function getTaskFormatBadge(task: DownloadTask): string {
  const path = (task.savePath || task.fileName || '').toLowerCase()
  const ext = path.endsWith('.mkv')
    ? 'MKV'
    : path.endsWith('.mp4')
      ? 'MP4'
      : path.endsWith('.webm')
        ? 'WEBM'
        : ''
  const quality = (task.selectedQuality || '').trim()
  if (ext && quality) return `${ext} · ${quality}`
  return ext || quality
}
const queuedSourceGroups = computed(() => {
  const groups: { source: string; count: number }[] = []
  const bySource = new Map<string, { source: string; count: number }>()
  for (const t of downloadStore.tasks) {
    if (t.status !== 'queued' && t.status !== 'paused') continue
    const src = (t.source || 'unknown').trim()
    const existing = bySource.get(src)
    if (existing) existing.count += 1
    else {
      const entry = { source: src, count: 1 }
      bySource.set(src, entry)
      groups.push(entry)
    }
  }
  return groups
})
async function moveSourceGroup(source: string, direction: 'up' | 'down') {
  await performAction(() => downloadStore.moveSourceGroup(source, direction))
}
async function outputSaved() {
  outputTask.value = null
  await downloadStore.fetchTasks()
  notifications.notify(tUi('ui.local_processing_queued'), 'success')
}
const downloadChallenges = computed(() =>
  filteredTasks.value
    .filter((t) => t.status === 'verification_required' && t.verificationDomain)
    .map((t) => ({
      domain: t.verificationDomain!,
      url: t.verificationUrl || undefined,
      code: 'verification_required',
      error: t.error || '',
    })),
)
function verificationPrimaryLabel(domain: string): string {
  const mode = verification.preferredMode(domain)
  if (mode === 'webview') return 'Vérifier dans la WebView'
  const cap = verification.modes(domain).find((m) => m.id === 'browser')
  if (cap?.headless) return 'Démarrer la vérification sans fenêtre'
  return 'Ouvrir une fenêtre de vérification'
}
async function startTaskVerification(task: DownloadTask) {
  if (!task.verificationDomain) return
  const mode = verification.preferredMode(task.verificationDomain) || 'auto'
  await verification.start(task.verificationDomain, mode)
  if (verification.error) {
    showToast(verification.error, 'error')
  }
}
async function completeTaskVerification() {
  await verification.complete()
  if (verification.error) {
    showToast(verification.error, 'error')
  } else {
    await downloadStore.fetchTasks()
  }
}
let firstActivation = true
onActivated(() => {
  if (firstActivation) firstActivation = false
  else {
    void downloadStore.fetchTasks()
    void playerStore.loadExternalPlayerConfig(true)
    void verification.refresh()
  }
})
onMounted(() => {
  window.addEventListener('click', closeTaskMenu)
  window.addEventListener('keydown', onTaskMenuKeydown)
})
usePullToRefresh(() => downloadStore.fetchTasks())
onUnmounted(() => {
  window.removeEventListener('click', closeTaskMenu)
  window.removeEventListener('keydown', onTaskMenuKeydown)
  verification.clearPending('downloads')
})
const libraryStore = useLibraryStore()
const playerStore = usePlayerStore()
const androidStorage = ref(false)
const exportingTask = ref<string | null>(null)
async function exportToStorage(task: DownloadTask) {
  exportingTask.value = String(task.id)
  try {
    const result = await api.exportAndroidDownload(String(task.id))
    showToast(`${tUi('ui.files_exported_to')} ${result.destination}`, 'success')
  } catch (failure) {
    showToast(failure instanceof Error ? failure.message : String(failure), 'error')
  } finally {
    await downloadStore.fetchTasks()
    exportingTask.value = null
  }
}

const tab = ref<'queue' | 'done' | 'errors' | 'all'>('queue')
const isSettingsOpen = ref(false)
const isActionsOpen = ref(false)
const isSavingSettings = ref(false)
const isVerifyingAll = ref(false)

const quickSettings = ref({
  maxConcurrentDownloads: 3,
  globalSpeedLimitKb: 0,
})

// Drag & Drop state
const draggedTaskId = ref<string | number | null>(null)

// Individual Speed Limit Modal state
const speedModalTask = ref<DownloadTask | null>(null)
const taskSpeedLimitInput = ref<number>(0)
const speedLimitSaving = ref(false)

function showToast(message: string, tone: 'success' | 'error' | 'info' = 'info') {
  notifications.notify(message, tone)
}
async function performAction(action: () => Promise<unknown>) {
  try {
    await action()
  } catch (error) {
    showToast(
      error instanceof Error ? error.message : 'Impossible de terminer cette action.',
      'error',
    )
  }
}

onMounted(async () => {
  if (isAndroidEngineBooting()) {
    const engine = await waitForAndroidEngine()
    if (!engine.ready) return
  }
  void playerStore.loadExternalPlayerConfig(true)
  void verification.refresh()
  api
    .getAndroidStorage()
    .then((state) => {
      androidStorage.value = Boolean(state?.android)
    })
    .catch(() => {})
  await downloadStore.fetchTasks()
  if (libraryStore.favorites.length === 0) {
    libraryStore.fetchFavorites().catch(() => {})
  }
  loadQuickSettings()
})

async function loadQuickSettings() {
  try {
    const s = await downloadStore.getQuickSettings()
    if (s) {
      quickSettings.value.maxConcurrentDownloads = s.maxConcurrentDownloads ?? 3
      quickSettings.value.globalSpeedLimitKb =
        s.globalSpeedLimit > 0 ? Math.round(s.globalSpeedLimit / 1024) : 0
    }
  } catch (e) {
    console.debug('[DownloadsView] Could not load quick settings:', e)
  }
}

async function saveSettings() {
  isSavingSettings.value = true
  try {
    const payload = {
      maxConcurrentDownloads: quickSettings.value.maxConcurrentDownloads,
      globalSpeedLimit: (quickSettings.value.globalSpeedLimitKb || 0) * 1024,
    }
    await downloadStore.saveQuickSettings(payload)
    showToast('Paramètres de débit appliqués avec succès !', 'success')
    isSettingsOpen.value = false
  } catch (e: any) {
    showToast(e.message || 'Erreur lors de la sauvegarde.', 'error')
  } finally {
    isSavingSettings.value = false
  }
}

// Catégories de tâches
function exportNeedsAttention(task: DownloadTask): boolean {
  return (
    task.status === 'completed' &&
    (task.exportStatus === 'PENDING' || task.exportStatus === 'EXPORT_FAILED')
  )
}
const activeAndQueuedCount = computed(() => {
  return downloadStore.tasks.filter((t) => {
    const s = (t.status || '').toLowerCase()
    return (
      [
        'downloading',
        'queued',
        'paused',
        'pending',
        'scheduled',
        'retrying',
        'muxing',
        'verification_required',
      ].includes(s) ||
      t.exportStatus === 'EXPORTING' ||
      exportNeedsAttention(t)
    )
  }).length
})

const completedCount = computed(() => {
  return downloadStore.tasks.filter((t) => (t.status || '').toLowerCase() === 'completed').length
})

const errorTasksCount = computed(() => {
  return downloadStore.tasks.filter((t) => {
    const s = (t.status || '').toLowerCase()
    return ['error', 'failed'].includes(s) || exportNeedsAttention(t)
  }).length
})

const queuedTasks = computed(() => {
  return downloadStore.tasks.filter((t) => (t.status || '').toLowerCase() === 'queued')
})

const filteredTasks = computed<DownloadTask[]>(() => {
  const list = downloadStore.tasks
  if (tab.value === 'queue') {
    return list.filter((t) => {
      const s = (t.status || '').toLowerCase()
      return (
        [
          'downloading',
          'queued',
          'paused',
          'pending',
          'scheduled',
          'retrying',
          'muxing',
          'verification_required',
        ].includes(s) ||
        t.exportStatus === 'EXPORTING' ||
        exportNeedsAttention(t)
      )
    })
  }
  if (tab.value === 'done') {
    return list.filter((t) => (t.status || '').toLowerCase() === 'completed')
  }
  if (tab.value === 'errors') {
    return list.filter((t) => {
      const s = (t.status || '').toLowerCase()
      return ['error', 'failed'].includes(s) || exportNeedsAttention(t)
    })
  }
  return list
})

watch(
  downloadChallenges,
  (challenges) => {
    if (challenges.length && !verification.options) void verification.refresh()
    verification.waitForVerification('downloads', challenges, async () => {
      await downloadStore.fetchTasks()
    })
  },
  { immediate: true },
)

const emptyStateTitle = computed(() => {
  if (tab.value === 'queue') return 'Aucun téléchargement en cours ou en attente'
  if (tab.value === 'done') return 'Aucun téléchargement terminé'
  if (tab.value === 'errors') return 'Aucun téléchargement en erreur'
  return 'Gestionnaire de téléchargements vide'
})

const emptyStateDescription = computed(() => {
  if (tab.value === 'queue')
    return 'Lancez des épisodes depuis une fiche animé pour démarrer des téléchargements.'
  if (tab.value === 'done')
    return 'Les épisodes terminés et vérifiés apparaîtront ici pour la lecture locale.'
  if (tab.value === 'errors')
    return 'Parfait ! Tous vos téléchargements se sont déroulés sans accroc.'
  return 'Vos téléchargements actifs et passés seront centralisés ici.'
})

function getAnimePoster(animeName?: string): string | null {
  if (!animeName) return null
  const match = libraryStore.favorites.find(
    (f) => f.title.toLowerCase().trim() === animeName.toLowerCase().trim(),
  )
  return match?.imageUrl ? resolveImageUrl(match.imageUrl) : null
}

function getInitials(name?: string): string {
  if (!name) return 'AN'
  const words = name.trim().split(/\s+/)
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase()
  }
  return name.slice(0, 2).toUpperCase()
}

function getQueueIndex(taskId: string | number): number {
  const idx = queuedTasks.value.findIndex((t) => String(t.id) === String(taskId))
  return idx !== -1 ? idx + 1 : 1
}

function getVisualProgress(task: DownloadTask): number {
  const s = (task.status || '').toLowerCase()
  if (s === 'completed') return 100
  if (task.phase === 'burning' && task.videoDuration && task.mediaProgressSeconds != null)
    return Math.min(99, Math.max(0, (task.mediaProgressSeconds / task.videoDuration) * 100))
  return Math.min(99, Math.max(0, task.progress || 0))
}

function getStatusBadgeClass(task: DownloadTask): string {
  const s = (task.status || '').toLowerCase()
  if (s === 'completed') return 'badge-success'
  if (s === 'downloading' || s === 'muxing') return 'badge-source'
  if (s === 'paused' || s === 'verification_required') return 'badge-warning'
  if (s === 'error' || s === 'failed') return 'badge-danger'
  if (s === 'cancelled') return 'badge-neutral'
  return 'badge-blue'
}

function getStatusLabel(task: DownloadTask): string {
  if (task.exportStatus === 'EXPORTING') return 'Copie vers le stockage en cours'
  if (task.status === 'completed' && ['PENDING', 'EXPORT_FAILED'].includes(task.exportStatus || ''))
    return 'Vidéo vérifiée'
  const s = (task.status || '').toLowerCase()
  switch (s) {
    case 'downloading':
      return (
        (
          {
            resolving: 'Préparation',
            video: 'Téléchargement vidéo',
            subtitles: 'Sous-titres',
            assembling: 'Assemblage',
            muxing: 'Fusion des sous-titres',
            burning: 'Incrustation des sous-titres',
            audio: 'Récupération des pistes audio',
            preparing_output: 'Préparation du master local',
            waiting_resources: 'Attente d’un créneau réseau',
            verifying: 'Vérification du fichier',
          } as Record<string, string>
        )[task.phase || 'video'] || 'En cours'
      )
    case 'queued':
    case 'pending':
      return 'En attente'
    case 'scheduled':
      return 'Planifié'
    case 'paused':
      return 'En pause'
    case 'verification_required':
      return 'Vérification nécessaire'
    case 'completed':
      return 'Terminé'
    case 'error':
    case 'failed':
      return 'Échec'
    case 'cancelled':
      return 'Annulé'
    case 'muxing':
      return 'Fusion des sous-titres'
    default:
      return task.status
  }
}

function progressText(task: DownloadTask): string {
  if (
    ['assembling', 'muxing', 'burning'].includes(task.phase || '') &&
    task.mediaProgressSeconds != null
  )
    return `${task.mediaProgressSeconds.toFixed(1)} s · ${tUi('ui.of_video_processed')}`
  const downloaded = formatBytes(task.bytesDownloaded)
  if (!task.totalBytes || task.totalBytes <= 0)
    return `${downloaded} téléchargés — taille totale inconnue`
  return `${getVisualProgress(task).toFixed(1)} % · ${downloaded} / ${formatBytes(task.totalBytes)}`
}
function phaseDescription(task: DownloadTask): string {
  if (task.status !== 'downloading') return ''
  return (
    (
      {
        resolving: 'Recherche d’un flux disponible…',
        subtitles: 'La vidéo est récupérée. Téléchargement des pistes de sous-titres…',
        assembling: 'Assemblage des segments vidéo…',
        muxing: 'Intégration des sous-titres dans la vidéo…',
        burning: 'Réencodage de la vidéo avec les sous-titres incrustés…',
        audio: 'Téléchargement des pistes audio sélectionnées…',
        preparing_output: 'Préparation des fichiers locaux pour le traitement…',
        waiting_resources: 'Les pistes attendent un créneau du gestionnaire de téléchargements…',
        verifying: 'Contrôle du fichier vidéo et de ses pistes audio…',
      } as Record<string, string>
    )[task.phase || ''] || ''
  )
}

function getVerifBadgeClass(status?: string): string {
  if (status === 'VALID') return 'verif-valid'
  if (status === 'MISSING' || status === 'CORRUPTED' || status === 'EMPTY') return 'verif-err'
  return 'verif-warn'
}

function formatVerifLabel(task: DownloadTask): string {
  if (task.verificationStatus === 'VALID') {
    return task.formattedDuration ? `Vérifié • ${task.formattedDuration}` : 'Vérifié (Flux valide)'
  }
  if (task.verificationStatus === 'CORRUPTED') return 'Flux endommagé'
  if (task.verificationStatus === 'MISSING') return 'Fichier manquant'
  if (task.verificationStatus === 'EMPTY') return 'Fichier vide'
  return 'Non vérifié'
}

function formatSpeed(bytesPerSec?: number | null): string {
  if (!bytesPerSec || bytesPerSec <= 0) return '0 Ko/s'
  const mb = bytesPerSec / (1024 * 1024)
  if (mb >= 1) return `${mb.toFixed(2)} Mo/s`
  const kb = bytesPerSec / 1024
  return `${kb.toFixed(1)} Ko/s`
}

function formatBytes(bytes?: number | null): string {
  if (!bytes || bytes <= 0) return '0 Mo'
  const mb = bytes / (1024 * 1024)
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} Go`
  return `${mb.toFixed(1)} Mo`
}

function formatEta(seconds?: number | null): string {
  if (!seconds || seconds <= 0 || seconds > 86400) return '--'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  if (m > 60) {
    const h = Math.floor(m / 60)
    return `${h}h ${m % 60}m`
  }
  return `${m}m ${s}s`
}

function formatDateTime(isoStr?: string | null): string {
  if (!isoStr) return ''
  try {
    const d = new Date(isoStr)
    return (
      d.toLocaleTimeString(language.value, { hour: '2-digit', minute: '2-digit' }) +
      ' ' +
      d.toLocaleDateString(language.value, { month: 'short', day: 'numeric' })
    )
  } catch {
    return isoStr
  }
}

// Drag & Drop Logic
function onDragStart(task: DownloadTask, event: DragEvent) {
  draggedTaskId.value = task.id
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', String(task.id))
  }
}

function onDragOver(_targetTask: DownloadTask, event: DragEvent) {
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = 'move'
  }
}

async function onDrop(targetTask: DownloadTask, event: DragEvent) {
  event.preventDefault()
  const sourceId = draggedTaskId.value
  if (!sourceId || String(sourceId) === String(targetTask.id)) return

  const currentQueued = [...queuedTasks.value]
  const srcIdx = currentQueued.findIndex((t) => String(t.id) === String(sourceId))
  const tgtIdx = currentQueued.findIndex((t) => String(t.id) === String(targetTask.id))

  if (srcIdx !== -1 && tgtIdx !== -1) {
    const [moved] = currentQueued.splice(srcIdx, 1)
    currentQueued.splice(tgtIdx, 0, moved)
    const orderedIds = currentQueued.map((t) => t.id)

    try {
      await downloadStore.reorderTasks(orderedIds)
      showToast("Ordre de la file d'attente mis à jour.", 'success')
    } catch {
      showToast('Erreur lors du réordonnancement.', 'error')
    }
  }
  draggedTaskId.value = null
}

function onDragEnd() {
  draggedTaskId.value = null
}

// Quick Actions
async function moveTaskToTop(task: DownloadTask) {
  try {
    await downloadStore.moveTaskToTop(task.id)
    showToast(`"${task.animeName}" placé en tête de file d'attente.`, 'success')
  } catch {
    showToast('Erreur lors du déplacement.', 'error')
  }
}

async function moveSeriesToTop(task: DownloadTask) {
  try {
    await downloadStore.moveSeriesToTop(task.animeName)
    showToast(`Tous les épisodes de "${task.animeName}" placés en priorité.`, 'success')
  } catch {
    showToast('Erreur lors de la priorisation de la série.', 'error')
  }
}

async function removeTask(task: DownloadTask) {
  try {
    await downloadStore.removeTask(task.id)
    showToast('Tâche retirée avec succès.', 'info')
  } catch {
    showToast('Erreur lors de la suppression.', 'error')
  }
}

async function redownloadTask(task: DownloadTask) {
  try {
    await downloadStore.redownloadTask(task.id)
    showToast(`Re-téléchargement relancé pour "${task.fileName}" !`, 'success')
    tab.value = 'queue'
  } catch {
    showToast('Erreur lors de la relance.', 'error')
  }
}

async function retryAllErrors() {
  const errTasks = downloadStore.tasks.filter((t) => {
    const s = (t.status || '').toLowerCase()
    return ['error', 'failed'].includes(s)
  })
  if (errTasks.length === 0) return

  let restarted = 0
  for (const task of errTasks) {
    try {
      await downloadStore.redownloadTask(task.id)
      restarted++
    } catch (error) {
      showToast(
        error instanceof Error
          ? error.message
          : `Impossible de relancer l’épisode ${task.episodeNumber}.`,
        'error',
      )
    }
  }
  if (restarted) {
    showToast(`${restarted} téléchargement(s) relancé(s).`, 'success')
    tab.value = 'queue'
  }
}

const cancelAllDialogOpen = ref(false)
const cancellingAll = ref(false)

function confirmCancelAll() {
  cancelAllDialogOpen.value = true
}

async function executeCancelAll() {
  cancellingAll.value = true
  try {
    await downloadStore.cancelAll()
    cancelAllDialogOpen.value = false
    showToast('Téléchargements annulés.', 'info')
  } catch (error) {
    showToast(
      error instanceof Error ? error.message : 'Impossible d’annuler les téléchargements.',
      'error',
    )
  } finally {
    cancellingAll.value = false
  }
}

// Media Playback (Mode Cinéma local)
function normalizeAnimeKey(name?: string | null): string {
  return (name || '').trim().toLowerCase()
}

function buildTaskPlaylist(task: DownloadTask): Episode[] {
  const targetAnime = normalizeAnimeKey(task.animeName)
  const targetVer = (task.version || '').trim().toUpperCase()
  const targetSource = (task.source || '').trim().toLowerCase()
  const seen = new Set<string>()
  const playlist: Episode[] = []
  for (const t of [...downloadStore.tasks, task]) {
    const idKey = String(t.id)
    if (seen.has(idKey)) continue
    const isSelectedTask = idKey === String(task.id)
    if (!isSelectedTask && t.status !== 'completed') continue
    if (normalizeAnimeKey(t.animeName) !== targetAnime) continue
    if ((t.version || '').trim().toUpperCase() !== targetVer) continue
    const candidateSource = (t.source || '').trim().toLowerCase()
    if (targetSource && candidateSource && candidateSource !== targetSource) continue
    seen.add(idKey)
    playlist.push({
      number: t.episodeNumber,
      title: t.fileName || `Épisode ${t.episodeNumber}`,
      version: t.version || '',
      isDownloaded: true,
      downloadTaskId: t.id,
    })
  }
  return playlist
}

function resolveTaskAnimeUrl(task: DownloadTask): string {
  if (task.animeUrl) return task.animeUrl
  const match = libraryStore.favorites.find(
    (fav) => normalizeAnimeKey(fav.title) === normalizeAnimeKey(task.animeName),
  )
  return match?.url || ''
}

function resolveTaskCoverUrl(task: DownloadTask): string {
  const targetUrl = (task.animeUrl || '').trim()
  const targetName = normalizeAnimeKey(task.animeName)
  const match = libraryStore.favorites.find(
    (fav) =>
      (targetUrl && fav.url === targetUrl) ||
      (targetName && normalizeAnimeKey(fav.title) === targetName),
  )
  return match?.imageUrl || ''
}

async function launchTaskExternal(task: DownloadTask): Promise<boolean> {
  try {
    const res = await playerStore.launchEpisodeExternal({
      title: task.animeName,
      animeUrl: resolveTaskAnimeUrl(task),
      source: task.source || 'local',
      episode: {
        number: task.episodeNumber,
        title: task.fileName || `Épisode ${task.episodeNumber}`,
        version: task.version || '',
        isDownloaded: true,
        downloadTaskId: task.id,
      },
      allEpisodes: buildTaskPlaylist(task),
      taskId: task.id,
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

async function playTaskExternal(task: DownloadTask) {
  await launchTaskExternal(task)
}

async function playTask(task: DownloadTask) {
  const playlist = buildTaskPlaylist(task)
  if (playerStore.prefersExternal) {
    if (await launchTaskExternal(task)) return
  }
  void playerStore.playLocalFile(
    task.id,
    task.animeName,
    task.episodeNumber,
    task.fileName,
    playlist,
    resolveTaskAnimeUrl(task),
    resolveTaskCoverUrl(task),
  )
}

// Verification Handlers
async function verifySingleTask(task: DownloadTask) {
  showToast(`Vérification d'intégrité de "${task.fileName}"...`, 'info')
  try {
    const res = await downloadStore.verifyTask(task.id)
    if (res?.valid) {
      showToast(
        `Fichier valide ! Durée : ${res.formattedDuration || 'OK'} (${res.formattedSize || ''})`,
        'success',
      )
    } else {
      showToast(`Alerte intégrité : ${res?.error || 'Flux vidéo non conforme.'}`, 'error')
    }
  } catch {
    showToast('Erreur lors de la vérification.', 'error')
  }
}

async function verifyAll() {
  isVerifyingAll.value = true
  showToast('Vérification globale en cours...', 'info')
  try {
    const res = await downloadStore.verifyAllTasks()
    showToast(
      `Vérification terminée : ${res?.valid ?? 0} valide(s), ${res?.invalid ?? 0} corrompu(s).`,
      'success',
    )
  } catch {
    showToast('Erreur lors de la vérification globale.', 'error')
  } finally {
    isVerifyingAll.value = false
  }
}

// Speed limit modal
function openSpeedLimitModal(task: DownloadTask) {
  speedModalTask.value = task
  taskSpeedLimitInput.value =
    task.maxSpeedLimit && task.maxSpeedLimit > 0 ? Math.round(task.maxSpeedLimit / 1024) : 0
}

async function applyTaskSpeedLimit() {
  if (!speedModalTask.value || speedLimitSaving.value) return
  speedLimitSaving.value = true
  try {
    const limitBytes = (taskSpeedLimitInput.value || 0) * 1024
    await downloadStore.setTaskSpeedLimit(speedModalTask.value.id, limitBytes)
    showToast(
      taskSpeedLimitInput.value > 0
        ? `Plafond de vitesse fixé à ${taskSpeedLimitInput.value} Ko/s.`
        : 'Plafond de vitesse retiré (Illimité).',
      'success',
    )
    speedModalTask.value = null
  } catch {
    showToast("Erreur lors de l'application du plafond.", 'error')
  } finally {
    speedLimitSaving.value = false
  }
}
</script>

<style scoped>
.downloads-container {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* Toolbar & Tabs */
.download-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
  padding: 12px 18px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
}

.download-tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.tab-badge {
  font-size: 11px;
  background: var(--line-strong);
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  margin-left: 6px;
  font-weight: 600;
}

.tab-badge.badge-queue {
  background: rgba(56, 189, 248, 0.2);
  color: var(--blue);
}

.tab-badge.badge-done {
  background: rgba(52, 211, 153, 0.2);
  color: var(--green);
}

.tab-badge.badge-error {
  background: rgba(248, 113, 113, 0.2);
  color: var(--red);
}

.download-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.btn-icon-round {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-pill);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--input-bg);
  border: 1px solid var(--line);
  color: var(--text);
  cursor: pointer;
  transition: all var(--transition);
}

.btn-icon-round:hover,
.btn-icon-round.active {
  background: var(--accent-container);
  color: var(--accent);
  border-color: var(--accent);
}

/* Quick Settings Accordion */
.quick-settings-panel {
  background: var(--panel-strong);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 18px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  box-shadow: var(--card-shadow);
}

.quick-settings-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.quick-settings-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 15px;
  color: var(--text);
}

.quick-settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}

.qs-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.qs-item-wide {
  grid-column: 1 / -1;
}

.qs-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.qs-control {
  display: flex;
  align-items: center;
  gap: 10px;
}

.qs-control-col {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qs-input-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.qs-number-input {
  width: 140px;
  padding: 6px 12px;
}

.qs-hint,
.qs-unit {
  font-size: 12px;
  color: var(--muted);
}

.speed-presets {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.preset-chip {
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  font-size: 12px;
  background: var(--input-bg);
  border: 1px solid var(--line);
  color: var(--muted);
  cursor: pointer;
  transition: all var(--transition);
}

.preset-chip:hover {
  border-color: var(--accent);
  color: var(--text);
}

.preset-chip.active {
  background: var(--accent-container);
  border-color: var(--accent);
  color: var(--accent);
  font-weight: 600;
}

/* Queue hint */
.queue-reorder-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  background: rgba(56, 189, 248, 0.08);
  border: 1px dashed rgba(56, 189, 248, 0.3);
  border-radius: var(--radius-sm);
  font-size: 12px;
  color: var(--blue);
}

/* Task Row Cards */
.tasks-table {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.task-row-card {
  display: flex;
  align-items: center;
  padding: 14px 18px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  gap: 16px;
  transition: all var(--transition);
}

.task-row-card:hover {
  border-color: var(--line-strong);
  background: var(--panel-strong);
}

.task-row-card.is-dragging {
  opacity: 0.4;
  border-style: dashed;
  border-color: var(--accent);
}

/* Drag Handle */
.task-drag-handle {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: grab;
  color: var(--faint);
  user-select: none;
}

.task-drag-handle:active {
  cursor: grabbing;
}

.queue-order-badge {
  font-size: 11px;
  font-weight: 700;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
}

.drag-dots {
  font-size: 16px;
  letter-spacing: -2px;
}

/* Cover Avatar */
.task-cover {
  width: 48px;
  height: 64px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--input-bg);
  border: 1px solid var(--line);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.task-cover-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.task-cover-fallback {
  font-family: var(--font-display);
  font-weight: 800;
  font-size: 14px;
  color: var(--accent);
  background: var(--accent-container);
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* Main Column */
.task-col-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.task-title-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.task-anime-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 420px;
}

.quality-tag {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--accent-container);
  color: var(--on-accent-container);
  font-weight: 700;
  letter-spacing: 0.5px;
}

.source-tag {
  font-size: 11px;
  color: var(--faint);
}

.task-meta-line {
  display: flex;
  gap: 8px;
  font-size: 12px;
  color: var(--muted);
  align-items: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.task-ep-number {
  font-weight: 500;
  color: var(--text);
}

.task-filename {
  color: var(--faint);
  overflow: hidden;
  text-overflow: ellipsis;
}

.task-scheduled-time {
  color: #ff9f43;
  font-weight: 500;
}

/* Progress bar */
.progress-bar-container {
  width: 100%;
  height: 6px;
  background: var(--input-bg);
  border-radius: var(--radius-pill);
  overflow: hidden;
}

.progress-bar-fill {
  height: 100%;
  background: linear-gradient(135deg, var(--accent), var(--accent-2));
  transition: width 0.3s ease;
}

.progress-bar-fill.active {
  box-shadow: 0 0 10px rgba(var(--accent-rgb), 0.8);
}

.progress-bar-fill.paused {
  background: var(--yellow);
}

.progress-bar-fill.error {
  background: var(--red);
}

.progress-bar-fill.completed {
  background: var(--green);
}

/* Stats line */
.task-stats-line {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: var(--muted);
  flex-wrap: wrap;
  gap: 6px;
}

.task-stats-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.task-stats-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.live-speed {
  color: var(--text);
  font-weight: 600;
}

.live-eta {
  color: var(--muted);
  font-weight: 400;
}

/* Verif & Limit Badges */
.verif-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  font-weight: 600;
}

.verif-valid {
  background: rgba(52, 211, 153, 0.15);
  color: var(--green);
  border: 1px solid rgba(52, 211, 153, 0.3);
}

.verif-err {
  background: rgba(248, 113, 113, 0.15);
  color: var(--red);
  border: 1px solid rgba(248, 113, 113, 0.3);
}

.verif-warn {
  background: rgba(251, 191, 36, 0.15);
  color: var(--yellow);
  border: 1px solid rgba(251, 191, 36, 0.3);
}

.speed-limit-chip {
  border: none;
  background: var(--line);
  color: var(--muted);
  font-size: 11px;
  padding: 2px 7px;
  border-radius: var(--radius-pill);
  cursor: pointer;
  transition: all var(--transition);
}

.speed-limit-chip:hover {
  background: var(--line-strong);
  color: var(--text);
}

/* Error box */
.task-error-box {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  background: rgba(248, 113, 113, 0.08);
  border: 1px solid rgba(248, 113, 113, 0.25);
  border-radius: var(--radius-sm);
  padding: 6px 10px;
  font-size: 12px;
  color: var(--red);
  line-height: 1.4;
}

/* Action buttons */
.task-col-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-shrink: 0;
}

.btn-icon {
  width: 32px;
  height: 32px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
}

/* Modal Styling */
.modal-sub {
  font-size: 13px;
  color: var(--muted);
  margin: 0 0 14px;
}

.modal-input-group {
  display: flex;
  align-items: center;
  gap: 10px;
}

.modal-input-group .input-premium {
  min-width: 0;
  flex: 1;
  width: 0;
}

.modal-unit {
  font-size: 13px;
  color: var(--muted);
}

.stat-red strong {
  color: var(--red);
}

.clickable {
  cursor: pointer;
  transition: transform var(--transition);
}

.clickable:hover {
  transform: translateY(-2px);
}

.expand-enter-active,
.expand-leave-active {
  transition: all 0.25s ease;
  overflow: hidden;
}

.expand-enter-from,
.expand-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
</style>

<style scoped>
.download-tools-toggle,
.queue-tab-label-mobile,
.task-compact-meta {
  display: none;
}
.download-verification > summary {
  min-height: 44px;
  padding: 12px;
  border: 1px solid var(--yellow);
  border-radius: 10px;
  cursor: pointer;
  font-size: 13px;
  color: var(--yellow);
}
@media (max-width: 900px) {
  /* Actions get their own row; long export labels must never shrink the content. */
  .task-row-card {
    display: grid;
    grid-template-columns: 40px minmax(0, 1fr);
    align-items: start;
    gap: 10px;
    padding: 12px;
    position: relative;
  }
  .task-cover {
    grid-column: 1;
    grid-row: 1;
    width: 40px;
    height: 54px;
  }
  .task-col-main {
    grid-column: 2;
    grid-row: 1;
    min-width: 0;
  }
  .task-col-actions {
    grid-column: 1 / -1;
    flex-wrap: wrap;
    justify-content: flex-end;
    min-width: 0;
    gap: 8px;
    border-top: 1px solid var(--line);
    padding-top: 8px;
  }
  .task-col-actions .btn {
    min-height: 44px;
    max-width: 100%;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .task-col-actions .btn-icon {
    min-width: 44px;
    width: 44px;
    flex-shrink: 0;
  }
  .task-drag-handle {
    position: absolute;
    top: 72px;
    left: 12px;
    width: 40px;
    justify-content: center;
  }
  .drag-dots {
    display: none;
  }
  .task-title-line {
    gap: 4px 6px;
  }
  .task-anime-title {
    width: 100%;
    max-width: 100%;
    white-space: normal;
    overflow-wrap: anywhere;
    line-height: 1.35;
    font-size: 14px;
  }
  .task-title-line .badge {
    font-size: 11px;
  }
  .task-meta-line {
    flex-wrap: wrap;
    white-space: normal;
    font-size: 12px;
  }
  .task-filename {
    display: none;
  }
  .task-stats-left,
  .task-stats-right {
    min-width: 0;
    flex-wrap: wrap;
    gap: 6px;
  }
  .task-stats-left > span {
    line-height: 1.5;
  }
  .verif-badge {
    white-space: nowrap;
  }
  .task-error-box {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .task-error-box svg {
    flex-shrink: 0;
  }
  .speed-limit-chip {
    min-height: 44px;
    padding: 6px 10px;
  }
}
@media (max-width: 768px) {
  .downloads-container {
    gap: 12px;
  }
  .dashboard-header {
    gap: 12px;
    margin-bottom: 0;
  }
  .dashboard-header .page-sub {
    display: none;
  }
  .stats-grid.compact-stats {
    width: 100%;
    grid-template-columns: repeat(auto-fit, minmax(60px, 1fr));
  }
  .stat-card strong {
    white-space: nowrap;
  }
  .download-toolbar {
    position: static;
    margin: 0;
    padding: 8px;
    gap: 8px;
    box-shadow: none;
    backdrop-filter: none;
  }
  .download-tabs {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    width: 100%;
    gap: 0;
  }
  .download-tabs .tab-btn {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    padding: 6px 2px;
    min-height: 52px;
    font-size: 12px;
    white-space: nowrap;
  }
  .tab-badge {
    margin: 0;
    padding: 1px 6px;
  }
  .queue-tab-label {
    display: none;
  }
  .queue-tab-label-mobile {
    display: inline;
  }
  .download-tools-toggle {
    display: flex;
    justify-content: space-between;
    width: 100%;
    background: var(--panel-subtle);
    font-size: 13px;
    min-height: 44px;
  }
  .download-actions {
    display: none;
  }
  .download-actions.actions-open {
    display: flex;
    flex-wrap: wrap;
  }
  .download-actions .btn {
    width: auto;
    flex: 1 1 120px;
    min-height: 44px;
    padding: 8px;
  }
  .download-actions .btn-icon-round {
    flex: 0 0 44px;
  }
  .connection-status {
    flex-basis: 100%;
    font-size: 12px;
  }
  .quick-settings-panel {
    padding: 12px;
  }
  .quick-settings-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .quick-settings-header,
  .qs-input-row,
  .qs-control {
    flex-wrap: wrap;
    gap: 8px;
  }
  .qs-number-input {
    max-width: 100%;
  }
  .queue-reorder-hint {
    font-size: 12px;
  }

  /* Compact Android Completed Episode Card (~76px height, Mockup 3) */
  .task-row-card.status-completed:not(.has-export-error) {
    display: grid;
    grid-template-columns: 42px minmax(0, 1fr) auto;
    align-items: center;
    gap: 10px;
    padding: 9px 10px;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-cover {
    width: 42px;
    height: 58px;
    border-radius: 8px;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-col-main {
    display: flex;
    flex-direction: column;
    gap: 3px;
    min-width: 0;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-title-line {
    flex-wrap: nowrap;
    gap: 0;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-anime-title {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    font-size: 13.5px;
    line-height: 1.25;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-title-line .badge,
  .task-row-card.status-completed:not(.has-export-error) .task-title-line .quality-tag,
  .task-row-card.status-completed:not(.has-export-error) .task-title-line .source-tag,
  .task-row-card.status-completed:not(.has-export-error) .task-meta-line,
  .task-row-card.status-completed:not(.has-export-error) .progress-bar-container,
  .task-row-card.status-completed:not(.has-export-error) .task-stats-line,
  .task-row-card.status-completed:not(.has-export-error) :deep(.export-notice) {
    display: none;
  }
  .task-row-card.status-completed .task-compact-meta {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 4px;
    font-size: 11.5px;
    color: var(--muted);
    line-height: 1.25;
  }
  .task-row-card.status-completed .compact-ep {
    color: var(--text);
    font-weight: 600;
  }
  .task-row-card.status-completed .compact-sep {
    opacity: 0.6;
  }
  .task-row-card.status-completed .compact-pill {
    font-size: 10.5px;
    font-weight: 600;
    padding: 1px 5px;
    border-radius: 5px;
    background: var(--panel-subtle);
    border: 1px solid var(--line);
    color: var(--text);
  }
  .task-row-card.status-completed .compact-pill-fmt {
    color: var(--accent);
    border-color: rgba(var(--accent-rgb, 56, 189, 248), 0.35);
    background: rgba(var(--accent-rgb, 56, 189, 248), 0.12);
  }
  .task-row-card.status-completed .compact-valid-dot {
    color: var(--green);
    font-weight: 700;
    font-size: 11.5px;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-col-actions {
    grid-column: 3;
    grid-row: 1;
    border-top: none;
    padding-top: 0;
    gap: 4px;
    flex-wrap: nowrap;
    align-self: center;
  }
  .task-row-card.status-completed .mobile-compact-hide {
    display: none;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-play-btn {
    min-width: 38px;
    width: 38px;
    min-height: 38px;
    height: 38px;
    border-radius: 999px;
  }
  .task-row-card.status-completed:not(.has-export-error) .task-overflow-btn {
    min-width: 32px;
    width: 32px;
    min-height: 38px;
    height: 38px;
    background: transparent;
    border-color: transparent;
  }
}

.queue-source-groups {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.queue-source-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  background: var(--panel);
  border: 1px solid var(--line);
  font-size: 0.8rem;
  font-weight: 600;
}
.queue-source-move-btn {
  border: 1px solid var(--line);
  background: var(--bg-soft);
  color: var(--text);
  border-radius: 6px;
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.78rem;
}
.queue-source-move-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.task-overflow-wrap {
  position: relative;
  display: inline-flex;
}
.task-overflow-btn {
  min-width: 34px;
  justify-content: center;
}
.task-overflow-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1260;
  background: transparent;
}
.task-overflow-menu {
  position: fixed;
  min-width: 240px;
  max-width: min(320px, calc(100vw - 24px));
  max-height: calc(100vh - 24px);
  overflow-y: auto;
  background: var(--panel-strong);
  border: 1px solid var(--line-strong);
  border-radius: 14px;
  padding: 6px;
  box-shadow: var(--shadow);
  z-index: 1261;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.task-overflow-handle,
.task-overflow-sheet-head {
  display: none;
}
.task-overflow-item {
  width: 100%;
  text-align: left;
  border: none;
  background: transparent;
  color: var(--text);
  padding: 9px 12px;
  border-radius: 9px;
  font-size: 0.86rem;
  font-weight: 500;
  cursor: pointer;
}
.task-overflow-item:hover {
  background: var(--panel-subtle);
}
.task-overflow-accent {
  color: var(--accent);
}
.task-overflow-danger {
  color: var(--red);
}
.task-overflow-divider {
  height: 1px;
  background: var(--line);
  margin: 4px 6px;
}

@media (max-width: 768px) {
  .task-overflow-backdrop {
    background: rgba(0, 0, 0, 0.52);
    backdrop-filter: blur(2px);
    display: flex;
    align-items: flex-end;
    justify-content: center;
  }
  .task-overflow-menu {
    position: relative;
    inset: auto !important;
    width: 100%;
    max-width: 100%;
    max-height: 78vh;
    border-radius: 22px 22px 0 0;
    border: none;
    border-top: 1px solid var(--line-strong);
    padding: 10px 14px calc(18px + env(safe-area-inset-bottom, 0px));
    gap: 4px;
    box-shadow: 0 -10px 32px rgba(0, 0, 0, 0.45);
    animation: task-sheet-up 0.18s ease-out;
  }
  .task-overflow-handle {
    display: block;
    width: 38px;
    height: 4px;
    border-radius: 999px;
    background: var(--line-strong);
    margin: 0 auto 10px;
    flex-shrink: 0;
  }
  .task-overflow-sheet-head {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 2px 10px 10px;
    border-bottom: 1px solid var(--line);
    margin-bottom: 4px;
  }
  .task-overflow-sheet-title {
    font-size: 0.92rem;
    font-weight: 700;
    color: var(--text);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .task-overflow-sheet-sub {
    font-size: 0.78rem;
    color: var(--muted);
  }
  .task-overflow-item {
    min-height: 46px;
    padding: 12px 14px;
    font-size: 0.94rem;
    border-radius: 12px;
  }
}

@keyframes task-sheet-up {
  from {
    transform: translateY(24px);
    opacity: 0.6;
  }
  to {
    transform: translateY(0);
    opacity: 1;
  }
}
</style>
