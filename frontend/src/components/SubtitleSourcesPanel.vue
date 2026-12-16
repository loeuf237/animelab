<template>
  <details class="subtitle-sources" @toggle="initialize">
    <summary>{{ $t('ui.add_subtitles') }}</summary>
    <p v-if="error" role="alert" class="subtitle-error">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <fieldset :disabled="busy">
      <legend>{{ $t('ui.import_a_local_file') }}</legend>
      <p>
        {{ $t('ui.srt_vtt_ass_zip_or_gzip_10_mb_maximum_then_choos') }}
      </p>
      <label
        >{{ $t('ui.file_encoding') }}
        <select v-model="encoding" class="input-premium">
          <option value="auto">{{ $t('ui.detect_utf_8_utf_16') }}</option>
          <option value="windows-1252">Windows-1252</option>
          <option value="iso-8859-1">ISO-8859-1</option>
        </select>
      </label>
      <label
        >{{ $t('ui.subtitle_file_or_archive') }}
        <input type="file" accept=".srt,.vtt,.ass,.ssa,.zip,.gz" @change="upload" />
      </label>
    </fieldset>
    <details v-if="provider" class="provider-settings">
      <summary>
        <span>{{ $t('ui.opensubtitles_account') }}</span> / SubDL
      </summary>
      <label
        >{{ $t('ui.provider_to_configure') }}
        <select v-model="providerName" class="input-premium" @change="switchProvider">
          <option value="opensubtitles">OpenSubtitles</option>
          <option value="subdl">SubDL v2</option>
        </select>
      </label>
      <p v-if="providerName === 'subdl'">
        {{ $t('ui.subdl_uses_only_an_api_key_sent_in_a_secure_head') }}
      </p>
      <p v-if="providerName === 'opensubtitles'">
        {{ $t('ui.your_credentials_are_sent_only_to_opensubtitles') }}
      </p>
      <p>
        {{
          provider.remember
            ? $t('ui.credentials_saved_with_an_external_encryption_ke')
            : $t('ui.credentials_are_held_in_memory_only_reconnect_af')
        }}
      </p>
      <a
        :href="
          providerName === 'subdl'
            ? 'https://subdl.com/developers'
            : 'https://www.opensubtitles.com/en/consumers'
        "
        target="_blank"
        rel="noopener noreferrer"
        >{{
          providerName === 'subdl'
            ? $t('ui.create_a_subdl_api_key')
            : $t('ui.create_an_opensubtitles_api_key')
        }}</a
      >
      <fieldset :disabled="busy">
        <label
          >{{ providerName === 'subdl' ? $t('ui.subdl_api_key') : $t('ui.opensubtitles_api_key')
          }}<input
            v-model="apiKey"
            class="input-premium"
            type="password"
            autocomplete="off"
            :placeholder="provider.configured ? $t('ui.empty_keep_the_current_key') : ''"
        /></label>
        <label v-if="providerName === 'opensubtitles'"
          >{{ $t('ui.opensubtitles_username_optional')
          }}<input v-model="username" class="input-premium" autocomplete="off"
        /></label>
        <label v-if="providerName === 'opensubtitles'"
          >{{ $t('ui.opensubtitles_password')
          }}<input v-model="password" class="input-premium" type="password" autocomplete="off"
        /></label>
        <label class="check-label"
          ><input
            v-model="remember"
            type="checkbox"
            :disabled="!provider.secureStorageAvailable"
          />{{ $t('ui.remember_encrypted_credentials') }}</label
        >
        <small v-if="!provider.secureStorageAvailable">{{
          $t('ui.remembering_credentials_requires_an_external_key')
        }}</small>
        <div class="subtitle-actions">
          <button class="btn btn-sm" type="button" @click="configure">
            {{ providerName === 'subdl' ? $t('ui.connect_subdl') : $t('ui.connect_opensubtitles') }}
          </button>
          <button class="btn btn-sm" type="button" @click="forget">
            {{ $t('ui.forget_credentials') }}
          </button>
        </div>
      </fieldset>
    </details>
    <fieldset :disabled="busy">
      <legend>{{ $t('ui.search_subtitles') }}</legend>
      <label class="check-label"
        ><input
          v-model="query.providers"
          type="checkbox"
          value="opensubtitles"
        />OpenSubtitles</label
      >
      <label class="check-label"
        ><input v-model="query.providers" type="checkbox" value="subdl" />SubDL v2</label
      >
      <p v-for="failure in searchErrors" :key="failure.provider" class="subtitle-warning">
        {{ failure.provider }} : {{ failure.message }}
      </p>
      <p v-if="video">
        {{ $t('ui.local_video') }} : {{ video.fps ?? $t('ui.unknown') }} FPS ·
        {{ video.duration ?? $t('ui.unknown') }} s
      </p>
      <p v-if="provider?.quota.downloads">
        SubDL · {{ $t('ui.remaining_downloads') }} :
        {{ provider.quota.downloads.remaining ?? $t('ui.unknown') }}
      </p>
      <p v-if="provider?.quota.remaining != null">
        {{ $t('ui.remaining_downloads') }} : {{ provider.quota.remaining }}
        <span v-if="provider.quota.reset_time_utc">· {{ provider.quota.reset_time_utc }}</span>
      </p>
      <p v-else-if="provider?.quota.allowed_downloads != null">
        {{ $t('ui.account_quota') }} : {{ provider.quota.allowed_downloads }}
      </p>
      <p v-if="provider?.retryAfter">
        {{ $t('ui.wait_before_retrying_seconds') }} : {{ provider.retryAfter }}
      </p>
      <label
        >{{ $t('ui.series_or_movie_title')
        }}<input v-model="query.query" class="input-premium" maxlength="200"
      /></label>
      <div class="subtitle-grid">
        <label
          >{{ $t('ui.languages_fr_en')
          }}<input v-model="query.languages" class="input-premium" maxlength="30"
        /></label>
        <label
          >{{ $t('ui.identifier_type')
          }}<select v-model="query.idType" class="input-premium">
            <option value="series">{{ $t('ui.series') }}</option>
            <option value="episode">{{ $t('ui.specific_episode') }}</option>
            <option value="movie">{{ $t('ui.movie') }}</option>
          </select></label
        >
        <label>IMDb<input v-model="query.imdbId" class="input-premium" placeholder="tt…" /></label>
        <label
          >TMDB<input v-model="query.tmdbId" type="number" min="1" class="input-premium"
        /></label>
      </div>
      <template v-if="query.idType === 'series'">
        <label class="check-label"
          ><input v-model="absolute" type="checkbox" />{{
            $t('ui.absolute_episode_numbering')
          }}</label
        >
        <div v-if="!absolute" class="subtitle-grid">
          <label
            >{{ $t('ui.season_if_known')
            }}<input v-model="query.season" type="number" min="0" class="input-premium"
          /></label>
          <label
            >{{ $t('ui.episode_to_search_for')
            }}<input v-model="query.episode" type="number" min="0" class="input-premium"
          /></label>
        </div>
        <label v-else
          >{{ $t('ui.absolute_episode_number')
          }}<input v-model="query.absoluteEpisode" type="number" min="1" class="input-premium"
        /></label>
      </template>
      <label
        >{{ $t('ui.expected_release_optional')
        }}<input v-model="query.expectedRelease" class="input-premium" maxlength="255"
      /></label>
      <div class="subtitle-grid">
        <label
          >{{ $t('ui.expected_fps_optional')
          }}<input
            v-model="query.expectedFps"
            type="number"
            min="1"
            max="240"
            step="0.001"
            class="input-premium"
        /></label>
        <label
          >{{ $t('ui.expected_video_duration_in_seconds_optional')
          }}<input
            v-model="query.expectedDuration"
            type="number"
            min="0.001"
            step="0.001"
            class="input-premium"
        /></label>
      </div>
      <p>
        {{ $t('ui.check_identifiers_season_episode_and_release_no') }}
      </p>
      <button
        type="button"
        class="btn btn-sm"
        :disabled="!query.providers?.length"
        @click="search(1)"
      >
        {{ $t('ui.search_subtitles_2') }}
      </button>
      <p>
        {{ $t('ui.preview_downloads_the_subtitle_and_may_consume_a') }}
      </p>
      <div class="subtitle-results">
        <article v-for="result in results" :key="result.id" class="subtitle-result">
          <strong>{{ result.fileName }}</strong> · {{ result.provider || 'OpenSubtitles' }}
          <p>
            {{ result.language }} · {{ result.release }}
            <span v-if="result.fps">· {{ result.fps }} FPS</span>
          </p>
          <p>
            {{ result.feature.parent_title }} {{ result.feature.title }}
            <span v-if="result.feature.season_number != null"
              >· S{{ result.feature.season_number }} E{{ result.feature.episode_number }}</span
            >
          </p>
          <small v-if="result.hearingImpaired">{{ $t('ui.hearing_impaired') }}</small>
          <small v-if="result.forced">{{ $t('ui.forced') }}</small>
          <p v-for="check in result.checks" :key="check.field">
            {{ check.field }} : {{ check.actual ?? $t('ui.unknown') }} · {{ $t('ui.expected') }}
            {{ check.expected }} ·
            {{
              check.state === 'match'
                ? $t('ui.match')
                : check.state === 'mismatch'
                  ? $t('ui.different_from_the_search')
                  : $t('ui.not_verified')
            }}
          </p>
          <p v-for="warning in result.warnings" :key="warning" class="subtitle-warning">
            {{ tx(warning) }}
          </p>
          <label v-if="result.alternatives && result.alternatives.length > 1"
            >{{ $t('ui.download_from_provider') }}
            <select v-model="alternatives[result.id]" class="input-premium">
              <option v-for="source in result.alternatives" :key="source.id" :value="source.id">
                {{ source.provider }}
              </option>
            </select>
          </label>
          <button type="button" class="btn btn-sm" @click="preview(result)">
            {{ $t('ui.download_and_preview') }}
          </button>
        </article>
      </div>
      <div v-if="totalPages > 1" class="subtitle-actions">
        <button type="button" class="btn btn-sm" :disabled="page <= 1" @click="search(page - 1)">
          {{ $t('ui.back') }}
        </button>
        <span>{{ page }} / {{ totalPages }}</span>
        <button
          type="button"
          class="btn btn-sm"
          :disabled="page >= totalPages"
          @click="search(page + 1)"
        >
          {{ $t('ui.next') }}
        </button>
      </div>
    </fieldset>
    <fieldset v-if="imported" :disabled="busy">
      <legend>{{ $t('ui.file_preview_and_selection') }}</legend>
      <label
        >{{ $t('ui.file_in_import')
        }}<select v-model="entryId" class="input-premium" @change="confirmed = false">
          <option disabled value="">{{ $t('ui.choose_a_file_in_the_archive') }}</option>
          <option v-for="entry in imported.entries" :key="entry.id" :value="entry.id">
            {{ entry.name }}
          </option>
        </select></label
      >
      <template v-if="entry">
        <p>
          {{ entry.cues }} {{ $t('ui.cues') }} · {{ entry.firstCue.toFixed(1) }}–{{
            entry.lastCue.toFixed(1)
          }}
          s
        </p>
        <p v-if="entry.numbering">
          {{ $t('ui.file_numbering') }} : S{{ entry.numbering.season }} E{{
            entry.numbering.episode
          }}
        </p>
        <p v-if="wrongEpisode" role="status" class="subtitle-warning">
          {{ $t('ui.warning_file_numbering_differs_from_the_task') }}
        </p>
        <pre class="subtitle-preview" tabindex="0">{{ entry.preview }}</pre>
        <details class="timing-settings">
          <summary>{{ $t('ui.correct_subtitle_timing') }}</summary>
          <p>
            {{ $t('ui.a_new_copy_is_created_the_original_remains_avail') }}
          </p>
          <label
            >{{ $t('ui.correction_method')
            }}<select v-model="timingMethod" class="input-premium">
              <option value="manual">{{ $t('ui.manual_offset_and_frame_rate') }}</option>
              <option value="alass" :disabled="!syncCaps?.alass">Alass 2.0.0</option>
            </select></label
          >
          <p v-if="!syncCaps?.alass">
            {{ syncCaps?.reason || $t('ui.automatic_synchronization_unavailable') }}
          </p>
          <template v-if="timingMethod === 'manual'">
            <label
              >{{ $t('ui.offset_to_apply_seconds')
              }}<input
                v-model="timingOffset"
                type="number"
                step="0.1"
                min="-86400"
                max="86400"
                class="input-premium"
            /></label>
            <div class="subtitle-grid">
              <label
                >{{ $t('ui.subtitle_frame_rate_optional')
                }}<input
                  v-model="sourceFps"
                  type="number"
                  step="0.001"
                  min="1"
                  max="240"
                  class="input-premium" /></label
              ><label
                >{{ $t('ui.video_frame_rate_optional')
                }}<input
                  v-model="targetFps"
                  type="number"
                  step="0.001"
                  min="1"
                  max="240"
                  class="input-premium"
              /></label>
            </div>
          </template>
          <template v-else>
            <label
              >{{ $t('ui.local_reference_track')
              }}<select v-model="referenceId" class="input-premium">
                <option disabled value="">{{ $t('ui.choose_a_reference') }}</option>
                <option v-for="track in referenceTracks" :key="track.id" :value="track.id">
                  {{ track.label }} · {{ track.lang }}
                </option>
              </select></label
            >
            <label class="check-label"
              ><input v-model="referenceConfirmed" type="checkbox" />{{
                $t('ui.this_reference_is_already_synchronized_with_this')
              }}</label
            >
            <label class="check-label"
              ><input v-model="allowSplits" type="checkbox" />{{
                $t('ui.allow_multiple_offsets_different_edit_manual_rev')
              }}</label
            >
            <p>
              {{ $t('ui.overlap_measures_timing_not_dialogue_accuracy_un') }}
            </p>
          </template>
          <button
            class="btn btn-sm"
            type="button"
            :disabled="timingMethod === 'alass' && (!referenceId || !referenceConfirmed)"
            @click="correctTiming"
          >
            {{ $t('ui.create_a_corrected_copy') }}
          </button>
          <p v-if="comparison" role="status">
            {{ $t('ui.correction_created') }} :
            {{
              comparison.kind === 'drift'
                ? $t('ui.frame_rate_drift')
                : comparison.kind === 'nonuniform'
                  ? $t('ui.non_uniform_correction')
                  : $t('ui.constant_offset')
            }}
            · {{ comparison.correctedCues }} {{ $t('ui.cues')
            }}<span v-if="comparison.overlapAfter != null">
              · {{ $t('ui.timing_overlap') }}
              {{ Math.round(comparison.overlapAfter * 100) }} %</span
            >
          </p>
          <button v-if="originalId" type="button" class="btn btn-sm" @click="undoTiming">
            {{ $t('ui.return_to_original_subtitle') }}
          </button>
        </details>
        <div class="subtitle-grid">
          <label
            >{{ $t('ui.subtitle_language')
            }}<input v-model="selectedLanguage" class="input-premium" maxlength="10"
          /></label>
          <label
            >{{ $t('ui.track_name')
            }}<input v-model="selectedLabel" class="input-premium" maxlength="255"
          /></label>
        </div>
        <label class="check-label"
          ><input v-model="confirmed" type="checkbox" />{{
            $t('ui.i_confirm_that_this_file_matches_the_correct_epi')
          }}</label
        >
        <button type="button" class="btn btn-sm" :disabled="!confirmed" @click="attach">
          {{ $t('ui.add_this_track') }}
        </button>
      </template>
    </fieldset>
    <button v-if="syncBusy" class="btn btn-sm" type="button" @click="cancelTiming">
      {{ $t('ui.cancel_synchronization') }}
    </button>
    <p v-if="busy" role="status">{{ $t('ui.subtitle_operation_in_progress') }}</p>
  </details>
</template>

<script setup lang="ts">
import { computed, ref, onUnmounted } from 'vue'
import { api } from '@/api/client'
import { tx } from '@/utils/locale'
import type { DownloadTask, OutputMediaTrack } from '@/types'
import type {
  SubtitleImport,
  SubtitleProvider,
  SubtitleSyncCapabilities,
  SubtitleProviderStatus,
  SubtitleSearchQuery,
  SubtitleSearchResult,
} from '@/types/subtitles'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const props = withDefaults(
  defineProps<{ task: DownloadTask; referenceTracks?: OutputMediaTrack[] }>(),
  { referenceTracks: () => [] },
)
const emit = defineEmits<{ added: [trackId: string]; busy: [value: boolean] }>()
const providerStates = ref<Partial<Record<SubtitleProvider, SubtitleProviderStatus>>>({})
const providerName = ref<SubtitleProvider>('opensubtitles')
const provider = computed<SubtitleProviderStatus>(
  () =>
    providerStates.value[providerName.value] || {
      configured: false,
      authenticated: false,
      username: '',
      remember: false,
      secureStorageAvailable: false,
      quota: {},
      error: null,
      retryAfter: 0,
    },
)
const video = ref<{ fps: number | null; duration: number | null } | null>(null)
const searchErrors = ref<{ provider: SubtitleProvider; message: string }[]>([])
const alternatives = ref<Record<string, string>>({})
const syncCaps = ref<SubtitleSyncCapabilities | null>(null)
const syncBusy = ref(false),
  timingMethod = ref<'manual' | 'alass'>('manual'),
  timingOffset = ref<number | string>(0),
  sourceFps = ref<number | string>(''),
  targetFps = ref<number | string>(''),
  referenceId = ref(''),
  referenceConfirmed = ref(false),
  allowSplits = ref(false)
const originalId = ref(''),
  originalEntry = ref(''),
  comparison = ref<SubtitleImport['comparison']>()
function switchProvider() {
  apiKey.value = password.value = ''
  username.value = provider.value?.username || ''
  remember.value = provider.value?.remember || false
}
function setProviders(data: {
  provider: SubtitleProviderStatus
  providers?: Partial<Record<SubtitleProvider, SubtitleProviderStatus>>
}) {
  providerStates.value = {
    ...providerStates.value,
    opensubtitles: data.provider,
    ...data.providers,
  }
}
const busy = ref(false),
  error = ref(''),
  notice = ref(''),
  loaded = ref(false)
const encoding = ref('auto'),
  apiKey = ref(''),
  username = ref(''),
  password = ref(''),
  remember = ref(false)
const query = ref<SubtitleSearchQuery>({
  providers: ['opensubtitles'],
  query: props.task.animeName || '',
  languages: 'fr',
  idType: 'series',
  episode: Number(props.task.episodeNumber),
  page: 1,
})
const absolute = ref(false),
  results = ref<SubtitleSearchResult[]>([]),
  page = ref(1),
  totalPages = ref(1)
const expectedSeason = ref<number | null>(null)
const imported = ref<SubtitleImport | null>(null),
  entryId = ref(''),
  selectedLanguage = ref('fr'),
  selectedLabel = ref(''),
  confirmed = ref(false)
const entry = computed(() => imported.value?.entries.find((row) => row.id === entryId.value))
const wrongEpisode = computed(
  () =>
    !!entry.value?.numbering &&
    (entry.value.numbering.episode !== Number(props.task.episodeNumber) ||
      (expectedSeason.value != null && entry.value.numbering.season !== expectedSeason.value)),
)
let alive = true
onUnmounted(() => {
  alive = false
  apiKey.value = password.value = ''
})
async function perform(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  error.value = ''
  notice.value = ''
  try {
    await action()
  } catch (cause) {
    if (alive)
      error.value = cause instanceof Error ? cause.message : t('ui.subtitle_operation_failed')
  } finally {
    busy.value = false
    emit('busy', false)
  }
}
async function initialize(event: Event) {
  if (!(event.target as HTMLDetailsElement).open || loaded.value) return
  await perform(async () => {
    const context = await api.getSubtitleContext(props.task.id)
    setProviders(context)
    switchProvider()
    video.value = context.video || null
    try {
      syncCaps.value = await api.getSubtitleSyncCapabilities()
    } catch {
      /* Manual edits remain available without the optional tool. */
    }
    query.value.query = context.query
    query.value.season = context.season
    expectedSeason.value = context.season
    query.value.episode = context.episode
    loaded.value = true
  })
}
async function configure() {
  await perform(async () => {
    try {
      providerStates.value[providerName.value] = await api.configureSubtitleProvider(
        {
          apiKey: apiKey.value || undefined,
          username: providerName.value === 'subdl' ? '' : username.value,
          password: providerName.value === 'subdl' ? '' : password.value,
          remember: remember.value,
        },
        providerName.value,
      )
    } finally {
      apiKey.value = password.value = ''
    }
    notice.value =
      providerName.value === 'subdl'
        ? t('ui.subdl_connection_saved')
        : t('ui.opensubtitles_connection_saved')
  })
}
async function forget() {
  await perform(async () => {
    providerStates.value[providerName.value] = await api.forgetSubtitleProvider(providerName.value)
    apiKey.value = password.value = username.value = ''
    remember.value = false
    results.value = []
  })
}
function number(value: unknown): number | null {
  return value === '' || value == null ? null : Number(value)
}
async function search(targetPage: number) {
  await perform(async () => {
    const body = {
      ...query.value,
      page: targetPage,
      tmdbId: number(query.value.tmdbId),
      expectedFps: number(query.value.expectedFps),
      expectedDuration: number(query.value.expectedDuration),
      season:
        query.value.idType === 'series' && !absolute.value ? number(query.value.season) : null,
      episode:
        query.value.idType === 'series' && !absolute.value ? number(query.value.episode) : null,
      absoluteEpisode:
        query.value.idType === 'series' && absolute.value
          ? number(query.value.absoluteEpisode)
          : null,
    }
    const data = await api.searchSubtitles(props.task.id, body)
    results.value = data.results
    page.value = data.page
    totalPages.value = data.totalPages
    setProviders(data)
    searchErrors.value = data.errors || []
    alternatives.value = Object.fromEntries(data.results.map((row) => [row.id, row.id]))
    if (!data.results.length) notice.value = t('ui.no_subtitles_found_with_these_criteria')
  })
}
function showImport(data: SubtitleImport) {
  imported.value = data
  originalId.value = data.originalImportId || ''
  originalEntry.value = data.originalEntryId || ''
  comparison.value = data.comparison
  entryId.value = data.entries.length === 1 ? data.entries[0].id : ''
  confirmed.value = false
  selectedLabel.value = data.entries.length === 1 ? data.entries[0].name : ''
}
async function upload(event: Event) {
  const input = event.target as HTMLInputElement,
    file = input.files?.[0]
  if (!file) return
  await perform(async () => {
    if (file.size > 10 * 1024 * 1024) throw new Error(t('ui.import_limited_to_10_mb_compressed'))
    showImport(await api.uploadSubtitles(props.task.id, file, encoding.value))
  })
  input.value = ''
}
async function preview(result: SubtitleSearchResult) {
  await perform(async () => {
    showImport(
      await api.previewProviderSubtitle(props.task.id, alternatives.value[result.id] || result.id),
    )
    selectedLanguage.value = result.language
    selectedLabel.value = result.release || result.fileName
    const context = await api.getSubtitleContext(props.task.id)
    setProviders(context)
  })
}
async function correctTiming() {
  if (!imported.value || !entry.value) return
  await perform(async () => {
    syncBusy.value = true
    try {
      const data = await api.correctSubtitle(props.task.id, {
        importId: imported.value!.importId,
        entryId: entry.value!.id,
        method: timingMethod.value,
        offsetSeconds: timingMethod.value === 'manual' ? Number(timingOffset.value || 0) : 0,
        sourceFps: timingMethod.value === 'manual' ? number(sourceFps.value) : null,
        targetFps: timingMethod.value === 'manual' ? number(targetFps.value) : null,
        referenceTrackId: timingMethod.value === 'alass' ? referenceId.value : null,
        referenceConfirmed: referenceConfirmed.value,
        allowSplits: allowSplits.value,
      })
      showImport(data)
      timingOffset.value = 0
      sourceFps.value = targetFps.value = ''
    } finally {
      syncBusy.value = false
    }
  })
}
async function undoTiming() {
  await perform(async () => {
    const id = originalEntry.value
    showImport(await api.getSubtitleImport(props.task.id, originalId.value))
    entryId.value = id
  })
}
async function cancelTiming() {
  try {
    await api.cancelSubtitleSync(props.task.id)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : t('ui.cannot_cancel_synchronization')
  }
}
async function attach() {
  if (!imported.value || !entry.value || !confirmed.value) return
  await perform(async () => {
    const result = await api.attachSubtitle(props.task.id, {
      importId: imported.value!.importId,
      entryId: entry.value!.id,
      language: selectedLanguage.value,
      label: selectedLabel.value || entry.value!.name,
      confirmedEpisode: true,
    })
    emit('added', result.trackId)
    imported.value = null
    notice.value = t('ui.track_added_choose_its_format_and_offset_then_cr')
  })
}
</script>

<style scoped>
.subtitle-sources {
  margin: 16px 0;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  min-width: 0;
}
summary {
  cursor: pointer;
  font-weight: 600;
}
fieldset {
  border: 1px solid var(--line);
  border-radius: 8px;
  min-width: 0;
  margin: 12px 0;
  padding: 10px;
}
legend {
  max-width: 100%;
}
label {
  display: grid;
  gap: 4px;
  margin: 8px 0;
  min-width: 0;
}
input,
select {
  max-width: 100%;
  min-width: 0;
  width: 100%;
}
input[type='file'] {
  font-size: 12px;
}
.check-label {
  display: flex;
  align-items: start;
  gap: 8px;
}
input[type='checkbox'] {
  width: auto;
  flex-shrink: 0;
}
.subtitle-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.subtitle-results {
  max-height: 40vh;
  overflow: auto;
}
.subtitle-result {
  border-top: 1px solid var(--line);
  padding: 10px 0;
  overflow-wrap: anywhere;
}
.subtitle-preview {
  white-space: pre-wrap;
  overflow: auto;
  max-height: 180px;
  font-size: 12px;
  border: 1px solid var(--line);
  padding: 8px;
}
.subtitle-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin: 8px 0;
}
.subtitle-error {
  color: var(--danger, #f87171);
}
.subtitle-warning {
  color: var(--muted);
  font-weight: 600;
}
.provider-settings {
  margin-top: 12px;
}
</style>
