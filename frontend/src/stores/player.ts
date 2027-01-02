import type {
  PlaybackState,
  PlaybackOpen,
  PlaybackTrack,
  PlaybackCheckpoint,
  ExternalPlayerSettings,
  ExternalPlayerLaunchResponse,
} from '@/types/api'
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { api } from '@/api/client'
import { episodeKey } from '@/utils/episodes'
import {
  closeDesktopPipWindow,
  hasNativeAndroidPlayer,
  isAndroidEngineBooting,
  openNativeAndroidPlayer,
  resumeNativeAndroidPlayer,
  waitForAndroidEngine,
} from '@/utils/platform'
import {
  clearDesktopPipHandoff,
  readDesktopPipHandoff,
  type DesktopPipSyncDetail,
} from '@/utils/desktopPip'
import {
  computeEffectiveResumeSeconds,
  readPlayerUxPreferences,
  writePlayerUxPreferences,
  type MediaChapter,
  type SubtitleFont,
} from '@/utils/playerPreferences'
import type { Episode, LocalAudioTrack, SubtitleTrack, SourceChallenge } from '@/types'
import { useVerificationStore, challengeFromError } from './verification'

export interface NativePlaybackSyncDetail {
  action?:
    | 'sync'
    | 'closed'
    | 'next'
    | 'prev'
    | 'select_episode'
    | 'episode_changed'
    | 'open_external'
    | 'pip_enter'
    | 'pip_exit'
    | 'change_server'
  sessionId?: string
  taskId?: string
  source?: string
  animeUrl?: string
  episodeNumber?: string | number
  episodeIndex?: number
  version?: string
  positionSeconds?: number
  durationSeconds?: number
  ended?: boolean
  watched?: boolean
  playbackRate?: number
  server?: string
  quality?: string
  selectedSubtitle?: string | null
  selectedAudio?: string | null
  skipIntroSeconds?: number
  autoPlayNext?: boolean
  subtitleScalePercent?: number
  subtitleFont?: SubtitleFont
  subtitleBgOpacity?: number
}

const LOCAL_RESUME_CACHE_KEY = 'animelab_local_resume_v1'

interface CachedResumeEntry {
  positionSeconds: number
  durationSeconds: number
  ended: boolean
  updatedAt: number
}

function readLocalResumeCache(): Record<string, CachedResumeEntry> {
  try {
    const raw = globalThis.localStorage?.getItem(LOCAL_RESUME_CACHE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed)
      ? (parsed as Record<string, CachedResumeEntry>)
      : {}
  } catch {
    return {}
  }
}

function writeLocalResumeEntry(key: string, entry: CachedResumeEntry): void {
  if (!key) return
  try {
    const map = readLocalResumeCache()
    delete map[key]
    map[key] = entry
    const keys = Object.keys(map)
    if (keys.length > 100) {
      for (const old of keys.slice(0, keys.length - 100)) {
        delete map[old]
      }
    }
    globalThis.localStorage?.setItem(LOCAL_RESUME_CACHE_KEY, JSON.stringify(map))
  } catch {
    /* ignore storage quota errors */
  }
}

function buildResumeCacheKey(body: PlaybackOpen): string {
  if (body.taskId) return `task:${body.taskId}`
  if (body.animeUrl && body.episodeNumber != null) {
    return `ep:${body.source || ''}:${body.animeUrl}:${body.episodeNumber}:${normalizeEpisodeVersion(body.version)}`
  }
  return ''
}

export function mapLocalAudioTracks(raw?: LocalAudioTrack[] | null): PlaybackTrack[] {
  if (!Array.isArray(raw)) return []
  return raw.map((track) => ({
    kind: 'audio',
    srclang: track.srclang || track.lang || '',
    label: track.label || track.srclang || track.lang || `Audio #${track.index + 1}`,
    src: track.src,
    audioIndex: track.index,
    codec: track.codec,
    channels: track.channels,
    default: Boolean(track.default),
  }))
}

export function playbackTrackKey(track: { kind?: string; srclang?: string; label?: string }) {
  return JSON.stringify([track.kind || 'subtitles', track.srclang || '', track.label || '']).slice(
    0,
    500,
  )
}

const LOCAL_PREF_LABELS = new Set(['Disque dur (Local)', 'Local (Disque)', 'Original (Local)'])

export function normalizeEpisodeVersion(version?: string | null): string {
  return (version || '').trim().toUpperCase()
}

export function episodeSeasonNumber(ep: Episode): number {
  const season = Number(ep.nativeMetadata?.season)
  return Number.isInteger(season) && season > 0 ? season : 0
}

export function sortEpisodesAscending(list: Episode[]): Episode[] {
  return [...list].sort((a, b) => {
    const seasonDiff = episodeSeasonNumber(a) - episodeSeasonNumber(b)
    if (seasonDiff !== 0) return seasonDiff
    const numA = Number(a.number)
    const numB = Number(b.number)
    if (Number.isFinite(numA) && Number.isFinite(numB) && numA !== numB) return numA - numB
    return String(a.number).localeCompare(String(b.number), undefined, {
      numeric: true,
      sensitivity: 'base',
    })
  })
}

export function findEpisodeIndex(list: Episode[], target: Episode | null): number {
  if (!target || !list.length) return -1
  if (target.downloadTaskId != null) {
    const targetId = String(target.downloadTaskId)
    const taskIdx = list.findIndex(
      (e) => e.downloadTaskId != null && String(e.downloadTaskId) === targetId,
    )
    if (taskIdx >= 0) return taskIdx
  }
  const key = episodeKey(target)
  const exactIdx = list.findIndex((e) => episodeKey(e) === key)
  if (exactIdx >= 0) return exactIdx
  const targetVer = normalizeEpisodeVersion(target.version)
  return list.findIndex(
    (e) =>
      String(e.number) === String(target.number) &&
      normalizeEpisodeVersion(e.version) === targetVer,
  )
}

export function sanitizeRemotePref(value: string | null | undefined, fallback: string): string {
  const cleaned = (value || '').trim()
  if (!cleaned || LOCAL_PREF_LABELS.has(cleaned)) return fallback
  return cleaned
}

export interface ExternalWatchPromptState {
  animeTitle: string
  animeUrl: string
  source: string
  episodeNumber: string | number
  version: string
  playerName: string
  fallback?: () => Promise<void>
}

export const usePlayerStore = defineStore('player', () => {
  const isOpen = ref(false)
  const animeTitle = ref('')
  const animeUrl = ref('')
  const seriesCoverUrl = ref('')
  const source = ref('')
  const currentEpisode = ref<Episode | null>(null)
  const episodes = ref<Episode[]>([])

  const videoUrl = ref<string | null>(null)
  const audioStreamUrl = ref<string | null>(null)
  const subtitles = ref<SubtitleTrack[]>([])
  const selectedSubtitle = ref<string | null>(null)
  const isDownloaded = ref(false)
  const isHls = ref(false)
  const availableQualities = ref<Record<string, string>>({})
  const availableServers = ref<string[]>([])
  const selectedQuality = ref('HD')
  const selectedServer = ref('auto')
  const serverType = ref('En ligne')
  const isLoading = ref(false)
  const error = ref<string | null>(null)
  const challenges = ref<SourceChallenge[]>([])
  const externalPlayer = ref<ExternalPlayerSettings | null>(null)
  const externalLaunching = ref(false)
  const pendingExternalWatch = ref<ExternalWatchPromptState | null>(null)
  const nativePlayerActive = ref(false)
  const nativePlayerInPip = ref(false)
  const desktopPipActive = ref(false)
  const exactResumeOnRestore = ref(false)
  const canLaunchExternal = computed(() =>
    Boolean(externalPlayer.value?.available && externalPlayer.value?.configured),
  )
  const prefersExternal = computed(() =>
    Boolean(canLaunchExternal.value && externalPlayer.value?.preferExternal),
  )
  const shouldUseNativeAndroidPlayer = computed(
    () => !prefersExternal.value && hasNativeAndroidPlayer(),
  )
  function clearVerification() {
    challenges.value = []
    useVerificationStore().clearPending('player-stream')
  }
  let requestVersion = 0

  const mediaEpoch = ref(0)
  const playback = ref<PlaybackState | null>(null)
  const resumePosition = ref<number | null>(null)
  const progressNotice = ref('')
  const audioTracks = ref<PlaybackTrack[]>([])
  const selectedAudio = ref<string | null>(null)
  const chapters = ref<MediaChapter[]>([])
  const container = ref<string | null>(null)
  const playbackRate = ref(1.0)
  let clock: { positionSeconds: number; durationSeconds: number } | null = null
  let activeResumeKey = ''
  let lastSave = -Infinity,
    sequence = 0,
    lastFingerprint = ''

  function recordTime(position: number, duration: number) {
    if (!Number.isFinite(position) || !Number.isFinite(duration) || duration <= 0 || position < 0)
      return
    clock = {
      positionSeconds: Math.min(position, duration, 604800),
      durationSeconds: Math.min(duration, 604800),
    }
    if (activeResumeKey) {
      writeLocalResumeEntry(activeResumeKey, {
        positionSeconds: clock.positionSeconds,
        durationSeconds: clock.durationSeconds,
        ended: false,
        updatedAt: Date.now(),
      })
    }
  }
  function selection() {
    const subtitle = subtitles.value.find((track) => track.src === selectedSubtitle.value)
    return {
      quality: selectedQuality.value,
      server: selectedServer.value,
      subtitle: subtitle ? playbackTrackKey(subtitle) : null,
      audio: selectedAudio.value,
    }
  }
  function savePlayback(final = false, ended = false): Promise<void> {
    if (clock && activeResumeKey) {
      writeLocalResumeEntry(activeResumeKey, {
        positionSeconds: ended ? 0 : clock.positionSeconds,
        durationSeconds: clock.durationSeconds,
        ended,
        updatedAt: Date.now(),
      })
    }
    const session = playback.value
    if (!session || !clock || !api.savePlaybackCheckpoint) return Promise.resolve()
    const fingerprint = JSON.stringify([session.sessionId, clock, selection(), ended])
    if (fingerprint === lastFingerprint || (!final && Date.now() - lastSave < 5000))
      return Promise.resolve()
    lastSave = Date.now()
    lastFingerprint = fingerprint
    const body: PlaybackCheckpoint = {
      sessionId: session.sessionId,
      sequence: ++sequence,
      ...clock,
      selection: selection(),
      final,
      ended,
    }
    return api
      .savePlaybackCheckpoint(body)
      .then((result) => {
        if (playback.value?.sessionId === session.sessionId)
          progressNotice.value =
            result?.reason === 'superseded'
              ? 'Une autre fenêtre a repris la lecture de cet épisode.'
              : ''
      })
      .catch(() => {
        if (playback.value?.sessionId === session.sessionId) {
          progressNotice.value = 'La progression n’a pas pu être enregistrée.'
          lastFingerprint = ''
        }
      })
  }
  async function loadPlayback(body: PlaybackOpen, request: number) {
    ++mediaEpoch.value
    playback.value = null
    resumePosition.value = null
    clock = null
    sequence = 0
    lastSave = -Infinity
    lastFingerprint = ''
    progressNotice.value = ''
    audioTracks.value = []
    selectedAudio.value = null
    chapters.value = []
    container.value = null
    activeResumeKey = buildResumeCacheKey(body)
    const applyOfflineResumeFallback = () => {
      if (!activeResumeKey) return false
      const cached = readLocalResumeCache()[activeResumeKey]
      if (cached && !cached.ended) {
        const eff = computeEffectiveResumeSeconds(cached.positionSeconds, cached.durationSeconds)
        resumePosition.value = eff
        return true
      }
      return false
    }
    if (!api.openPlaybackSession) {
      applyOfflineResumeFallback()
      return
    }
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 2000)
    try {
      const result = await api.openPlaybackSession(body, controller.signal)
      if (request !== requestVersion) return
      playback.value = result
      // Backend already applies <3min and 15s edge rules; never let stale localStorage override a 0.
      const effectiveBackendPos = computeEffectiveResumeSeconds(
        result.positionSeconds,
        result.durationSeconds,
      )
      resumePosition.value = effectiveBackendPos
      selectedQuality.value = result.selection.quality
      selectedServer.value = result.selection.server
      selectedAudio.value = result.selection.audio
    } catch {
      if (request === requestVersion) {
        if (!applyOfflineResumeFallback()) {
          progressNotice.value = 'La reprise de lecture est momentanément indisponible.'
        }
      }
    } finally {
      clearTimeout(timer)
    }
  }
  function chooseSubtitles() {
    const choice = playback.value?.selection.subtitle
    selectedSubtitle.value =
      choice === null
        ? null
        : choice && choice !== 'auto'
          ? subtitles.value.find((track) => playbackTrackKey(track) === choice)?.src || null
          : subtitles.value[0]?.src || null
  }

  const hasNext = computed(() => {
    const idx = findEpisodeIndex(episodes.value, currentEpisode.value)
    return idx >= 0 && idx < episodes.value.length - 1
  })

  const nextEpisode = computed<Episode | null>(() => {
    const idx = findEpisodeIndex(episodes.value, currentEpisode.value)
    return idx >= 0 && idx < episodes.value.length - 1 ? episodes.value[idx + 1] : null
  })

  const hasPrev = computed(() => {
    const idx = findEpisodeIndex(episodes.value, currentEpisode.value)
    return idx > 0
  })

  function maybeLaunchNativeAndroidPlayer(): boolean {
    if (!shouldUseNativeAndroidPlayer.value) return false
    if (!videoUrl.value || !currentEpisode.value) return false
    const ux = readPlayerUxPreferences()
    const ep = currentEpisode.value
    const exactResume = exactResumeOnRestore.value
    const rawResume = resumePosition.value ?? 0
    const knownDuration = playback.value?.durationSeconds ?? 0
    const effectiveResume = exactResume
      ? Math.max(0, rawResume)
      : computeEffectiveResumeSeconds(rawResume, knownDuration)
    const currentIdx = Math.max(0, findEpisodeIndex(episodes.value, ep))
    const formatEpisodeDisplayTitle = (item: Episode): string =>
      (item.isStandalone || item.preserveTitle) && item.title
        ? item.title
        : item.title
          ? `Épisode ${item.number} - ${item.title}`
          : `Épisode ${item.number}`
    const playlistItems = (episodes.value.length > 0 ? episodes.value : [ep]).map((item, idx) => ({
      index: idx,
      number: String(item.number ?? ''),
      title: formatEpisodeDisplayTitle(item),
      rawTitle: item.title || '',
      version: item.version || '',
      isStandalone: Boolean(item.isStandalone || item.preserveTitle),
      isDownloaded: Boolean(item.isDownloaded || item.downloadTaskId != null),
      isWatched: Boolean(item.isWatched),
      downloadTaskId: item.downloadTaskId != null ? String(item.downloadTaskId) : '',
      thumbnailUrl: item.thumbnailUrl || '',
      durationMinutes:
        typeof item.duration === 'number' && Number.isFinite(item.duration) && item.duration > 0
          ? item.duration
          : 0,
      playerUrl: item.playerUrl || item.downloadPageUrl || '',
    }))
    const payload: Record<string, unknown> = {
      url: videoUrl.value,
      audioStreamUrl: audioStreamUrl.value || '',
      isHls: isHls.value,
      isDownloaded: isDownloaded.value,
      container: container.value || '',
      serverType: serverType.value || '',
      title: animeTitle.value,
      seriesCoverUrl: seriesCoverUrl.value || '',
      episodeTitle: formatEpisodeDisplayTitle(ep),
      episodeNumber: String(ep.number ?? ''),
      currentEpisodeIndex: currentIdx,
      episodes: playlistItems,
      version: ep.version || playback.value?.version || '',
      source: source.value,
      animeUrl: animeUrl.value || playback.value?.animeUrl || '',
      taskId: ep.downloadTaskId != null ? String(ep.downloadTaskId) : '',
      sessionId: playback.value?.sessionId || '',
      resumeSeconds: effectiveResume,
      durationSeconds: knownDuration,
      exactResume,
      skipIntroSeconds: ux.skipIntroSeconds,
      playbackRate: playbackRate.value,
      autoPlayNext: ux.autoPlayNext,
      subtitleScalePercent: ux.subtitleScalePercent,
      subtitleFont: ux.subtitleFont,
      subtitleBgOpacity: ux.subtitleBgOpacity,
      hasPrev: hasPrev.value,
      hasNext: hasNext.value,
      nextEpisodeTitle: nextEpisode.value?.title || '',
      nextEpisodeNumber: nextEpisode.value?.number != null ? String(nextEpisode.value.number) : '',
      canLaunchExternal: canLaunchExternal.value,
      selectedServer: selectedServer.value,
      availableServers: availableServers.value,
      selectedQuality: selectedQuality.value,
      availableQualities: availableQualities.value,
      selectedAudio: selectedAudio.value || '',
      audioTracks: audioTracks.value.map((track) => ({
        key: playbackTrackKey(track),
        label: track.label || track.srclang || '',
        srclang: track.srclang || '',
        src: track.src || '',
        audioIndex: track.audioIndex ?? -1,
        codec: track.codec || '',
        channels: track.channels ?? 0,
        selected: selectedAudio.value === playbackTrackKey(track),
      })),
      subtitles: subtitles.value.map((sub) => ({
        src: sub.src,
        label: sub.label || sub.srclang || '',
        srclang: sub.srclang || '',
        embedded: Boolean(sub.embedded),
        codec: sub.codec || '',
        selected: selectedSubtitle.value === sub.src,
      })),
      chapters: chapters.value.map((ch) => ({
        startSeconds: ch.startSeconds,
        endSeconds: ch.endSeconds,
        title: ch.title || '',
        kind: ch.kind || 'chapter',
      })),
    }
    exactResumeOnRestore.value = false
    const res = openNativeAndroidPlayer(payload)
    if (res?.launched) {
      nativePlayerActive.value = true
      nativePlayerInPip.value = false
      return true
    }
    nativePlayerActive.value = false
    error.value = res?.error || 'Impossible d’ouvrir le lecteur natif Android.'
    return false
  }

  function returnToNativeAndroidPlayer(): boolean {
    if (resumeNativeAndroidPlayer()) {
      nativePlayerInPip.value = false
      nativePlayerActive.value = true
      return true
    }
    return false
  }

  function handleNativePlaybackSync(detail: NativePlaybackSyncDetail | null | undefined) {
    if (!detail || typeof detail !== 'object') return
    const pos = Number(detail.positionSeconds)
    const dur = Number(detail.durationSeconds)
    if (Number.isFinite(pos) && Number.isFinite(dur) && dur > 0 && pos >= 0) {
      recordTime(pos, dur)
      resumePosition.value = detail.ended ? 0 : pos
    }
    if (typeof detail.playbackRate === 'number' && Number.isFinite(detail.playbackRate)) {
      setPlaybackRate(detail.playbackRate)
    }
    if (typeof detail.quality === 'string' && detail.quality.trim()) {
      selectedQuality.value = detail.quality.trim()
    }
    if (detail.selectedSubtitle !== undefined) {
      selectedSubtitle.value = detail.selectedSubtitle || null
    }
    if (detail.selectedAudio !== undefined) {
      selectedAudio.value = detail.selectedAudio || null
    }
    if (
      detail.skipIntroSeconds != null ||
      typeof detail.autoPlayNext === 'boolean' ||
      detail.subtitleScalePercent != null ||
      detail.subtitleFont != null ||
      detail.subtitleBgOpacity != null
    ) {
      const prev = readPlayerUxPreferences()
      writePlayerUxPreferences({
        ...prev,
        skipIntroSeconds:
          typeof detail.skipIntroSeconds === 'number' && Number.isFinite(detail.skipIntroSeconds)
            ? detail.skipIntroSeconds
            : prev.skipIntroSeconds,
        autoPlayNext:
          typeof detail.autoPlayNext === 'boolean' ? detail.autoPlayNext : prev.autoPlayNext,
        subtitleScalePercent:
          typeof detail.subtitleScalePercent === 'number' &&
          Number.isFinite(detail.subtitleScalePercent)
            ? detail.subtitleScalePercent
            : prev.subtitleScalePercent,
        subtitleFont: detail.subtitleFont || prev.subtitleFont,
        subtitleBgOpacity:
          typeof detail.subtitleBgOpacity === 'number' && Number.isFinite(detail.subtitleBgOpacity)
            ? detail.subtitleBgOpacity
            : prev.subtitleBgOpacity,
      })
    }

    switch (detail.action) {
      case 'pip_enter':
        nativePlayerActive.value = true
        nativePlayerInPip.value = true
        break
      case 'pip_exit':
        nativePlayerActive.value = true
        nativePlayerInPip.value = false
        break
      case 'closed':
        nativePlayerActive.value = false
        nativePlayerInPip.value = false
        closePlayer()
        break
      case 'next':
        nativePlayerActive.value = false
        nativePlayerInPip.value = false
        void playNext()
        break
      case 'prev':
        nativePlayerActive.value = false
        nativePlayerInPip.value = false
        void playPrev()
        break
      case 'select_episode':
        nativePlayerActive.value = false
        nativePlayerInPip.value = false
        if (typeof detail.episodeIndex === 'number' && Number.isInteger(detail.episodeIndex)) {
          void selectEpisode(detail.episodeIndex)
        }
        break
      case 'episode_changed': {
        nativePlayerActive.value = true
        const nextIdx =
          typeof detail.episodeIndex === 'number' && Number.isInteger(detail.episodeIndex)
            ? detail.episodeIndex
            : -1
        const nextEp =
          nextIdx >= 0 && nextIdx < episodes.value.length ? episodes.value[nextIdx] : null
        if (nextEp) {
          currentEpisode.value = nextEp
          isDownloaded.value = Boolean(nextEp.isDownloaded || nextEp.downloadTaskId != null)
          if (detail.taskId) {
            nextEp.downloadTaskId = detail.taskId
            nextEp.isDownloaded = true
          }
          if (detail.watched) {
            nextEp.isWatched = true
          }
        }
        if (detail.sessionId && playback.value) {
          playback.value = {
            ...playback.value,
            sessionId: detail.sessionId,
            episodeNumber:
              detail.episodeNumber != null
                ? Number(detail.episodeNumber)
                : playback.value.episodeNumber,
            positionSeconds: Number.isFinite(pos) && pos >= 0 ? pos : 0,
            durationSeconds: Number.isFinite(dur) && dur > 0 ? dur : playback.value.durationSeconds,
          }
        }
        break
      }
      case 'change_server':
        nativePlayerActive.value = false
        nativePlayerInPip.value = false
        if (detail.server && detail.server.trim()) {
          exactResumeOnRestore.value = true
          if (Number.isFinite(pos) && pos > 0) resumePosition.value = pos
          selectedServer.value = detail.server.trim()
          void resolveStream()
        }
        break
      case 'open_external':
        nativePlayerActive.value = false
        nativePlayerInPip.value = false
        void launchCurrentInExternalPlayer().catch((err) => {
          error.value =
            err instanceof Error ? err.message : 'Impossible d’ouvrir le lecteur externe.'
        })
        break
      default:
        break
    }
  }

  function detachToDesktopPip() {
    desktopPipActive.value = true
    isOpen.value = false
  }

  function handleDesktopPipSync(detail: DesktopPipSyncDetail | null | undefined) {
    if (!detail || typeof detail !== 'object') return
    const pos = Number(detail.positionSeconds)
    const dur = Number(detail.durationSeconds)
    if (Number.isFinite(pos) && Number.isFinite(dur) && dur > 0 && pos >= 0) {
      recordTime(pos, dur)
    }
    if (typeof detail.playbackRate === 'number' && Number.isFinite(detail.playbackRate)) {
      setPlaybackRate(detail.playbackRate)
    }
    if (detail.selectedSubtitle !== undefined) {
      selectedSubtitle.value = detail.selectedSubtitle || null
    }
    if (detail.selectedAudio !== undefined) {
      selectedAudio.value = detail.selectedAudio || null
    }
    if (detail.action === 'restore') {
      const handoff = readDesktopPipHandoff(detail.handoffId) || readDesktopPipHandoff()
      desktopPipActive.value = false
      clearDesktopPipHandoff(detail.handoffId)
      if (handoff) {
        animeTitle.value = handoff.animeTitle
        animeUrl.value = handoff.animeUrl
        source.value = handoff.source
        serverType.value = handoff.serverType
        episodes.value = handoff.episodes || []
        currentEpisode.value = handoff.episode
        videoUrl.value = handoff.videoUrl
        audioStreamUrl.value = handoff.audioStreamUrl
        isHls.value = handoff.isHls
        isDownloaded.value = handoff.isDownloaded
        container.value = handoff.container
        subtitles.value = handoff.subtitles || []
        selectedSubtitle.value =
          detail.selectedSubtitle !== undefined ? detail.selectedSubtitle : handoff.selectedSubtitle
        audioTracks.value = handoff.audioTracks || []
        selectedAudio.value =
          detail.selectedAudio !== undefined ? detail.selectedAudio : handoff.selectedAudio
        availableQualities.value = handoff.availableQualities || {}
        availableServers.value = handoff.availableServers || []
        selectedQuality.value = handoff.selectedQuality || 'HD'
        selectedServer.value = handoff.selectedServer || 'auto'
        chapters.value = handoff.chapters || []
      }
      exactResumeOnRestore.value = true
      resumePosition.value =
        Number.isFinite(pos) && pos >= 0 ? pos : (handoff?.positionSeconds ?? 0)
      ++mediaEpoch.value
      isLoading.value = false
      error.value = null
      isOpen.value = true
    } else if (detail.action === 'closed') {
      desktopPipActive.value = false
      clearDesktopPipHandoff(detail.handoffId)
      void savePlayback(true, Boolean(detail.ended))
      if (!isOpen.value) {
        playback.value = null
        resumePosition.value = null
        clock = null
      }
    }
  }

  async function resolveStream() {
    if (!currentEpisode.value) return
    const request = ++requestVersion
    clearVerification()
    const epTaskId = currentEpisode.value.downloadTaskId
    const targetUrl = currentEpisode.value.playerUrl || currentEpisode.value.downloadPageUrl || ''
    if (!targetUrl && epTaskId == null) {
      error.value = 'Aucun lien de streaming disponible pour cet épisode.'
      isLoading.value = false
      return
    }

    const reqServer = sanitizeRemotePref(selectedServer.value, 'auto')
    const reqQuality = sanitizeRemotePref(selectedQuality.value, 'auto')
    selectedServer.value = reqServer
    selectedQuality.value = sanitizeRemotePref(selectedQuality.value, 'HD')

    isLoading.value = true
    error.value = null
    videoUrl.value = null
    audioStreamUrl.value = null
    isHls.value = false

    try {
      const res = await api.resolveVideoStream({
        animeName: animeTitle.value,
        episodeNumber: currentEpisode.value.number,
        episodeUrl: targetUrl,
        animeUrl: animeUrl.value,
        version: currentEpisode.value.version || '',
        source: source.value,
        server: reqServer !== 'auto' ? reqServer : undefined,
        quality: reqQuality !== 'auto' ? reqQuality : undefined,
        taskId: epTaskId ?? undefined,
      })
      if (request !== requestVersion) return

      const finalUrl = res.streamUrl || res.videoUrl
      if (res && finalUrl) {
        container.value = res.container || null
        chapters.value = Array.isArray(res.chapters) ? res.chapters : []
        const downloaded = Boolean(res.isDownloaded)
        const mappedLocalAudio = downloaded ? mapLocalAudioTracks(res.audioTracks) : []
        let resolvedUrl = finalUrl
        if (mappedLocalAudio.length > 0) {
          audioTracks.value = mappedLocalAudio
          const savedAudioKey = playback.value?.selection.audio
          const matchedSaved = savedAudioKey
            ? mappedLocalAudio.find((t) => playbackTrackKey(t) === savedAudioKey)
            : undefined
          const defaultTrack = mappedLocalAudio.find((t) => t.default) || mappedLocalAudio[0]
          const chosen = matchedSaved || defaultTrack
          selectedAudio.value = chosen ? playbackTrackKey(chosen) : null
          if (chosen && chosen.src && (chosen.audioIndex ?? 0) > 0) {
            resolvedUrl = chosen.src
          }
        }
        videoUrl.value = resolvedUrl
        audioStreamUrl.value =
          typeof (res as { audioStreamUrl?: unknown }).audioStreamUrl === 'string'
            ? ((res as { audioStreamUrl?: string }).audioStreamUrl ?? null)
            : null
        subtitles.value = res.subtitles || []
        chooseSubtitles()
        isDownloaded.value = downloaded
        if (downloaded && res.taskId != null && currentEpisode.value) {
          currentEpisode.value.downloadTaskId = res.taskId
          currentEpisode.value.isDownloaded = true
          const listMatch = episodes.value.find(
            (e) =>
              e === currentEpisode.value ||
              (String(e.number) === String(currentEpisode.value?.number) &&
                normalizeEpisodeVersion(e.version) ===
                  normalizeEpisodeVersion(currentEpisode.value?.version)),
          )
          if (listMatch) {
            listMatch.downloadTaskId = res.taskId
            listMatch.isDownloaded = true
          }
        }
        isHls.value = !downloaded && (Boolean(res.isHls) || finalUrl.includes('.m3u8'))

        const qMap = res.qualities || res.videoQualities || {}
        availableQualities.value = qMap

        if (res.availableServers) availableServers.value = res.availableServers
        if (res.selectedQuality) selectedQuality.value = res.selectedQuality
        if (res.serverType) {
          serverType.value = res.serverType
          if (
            !downloaded &&
            selectedServer.value === 'auto' &&
            sanitizeRemotePref(res.serverType, 'auto') !== 'auto'
          ) {
            selectedServer.value = res.serverType
          }
        }
        maybeLaunchNativeAndroidPlayer()
      } else {
        error.value = res.error || "Impossible d'extraire la vidéo directe pour cet hébergeur."
      }
    } catch (e: any) {
      if (request !== requestVersion) return
      const challenge = challengeFromError(e)
      if (challenge) {
        challenges.value = [challenge]
        useVerificationStore().waitForVerification('player-stream', [challenge], async () => {
          if (request === requestVersion && isOpen.value) await resolveStream()
        })
      }
      error.value = e.message || 'Erreur lors de la résolution du flux vidéo.'
    } finally {
      if (request === requestVersion) isLoading.value = false
    }
  }

  async function openPlayer(
    title: string,
    url: string,
    src: string,
    episode: Episode,
    allEps: Episode[] = [],
    coverUrl = '',
  ) {
    void savePlayback(true)
    if (desktopPipActive.value) {
      desktopPipActive.value = false
      void closeDesktopPipWindow()
    }
    ++mediaEpoch.value
    clearVerification()
    nativePlayerActive.value = false
    nativePlayerInPip.value = false
    exactResumeOnRestore.value = false
    videoUrl.value = null
    audioStreamUrl.value = null
    error.value = null
    availableQualities.value = {}
    availableServers.value = []
    isDownloaded.value = false
    isHls.value = false
    isLoading.value = true
    const openRequest = ++requestVersion
    animeTitle.value = title
    animeUrl.value = url
    seriesCoverUrl.value = coverUrl || ''
    source.value = src
    const targetVer = normalizeEpisodeVersion(episode.version)
    const matching = allEps.filter((e) => normalizeEpisodeVersion(e.version) === targetVer)
    if (findEpisodeIndex(matching, episode) < 0) matching.push(episode)
    const sorted = sortEpisodesAscending(matching)
    episodes.value = sorted
    const idx = findEpisodeIndex(sorted, episode)
    currentEpisode.value = idx >= 0 ? sorted[idx] : episode
    isOpen.value = true
    selectedServer.value = 'auto'
    selectedQuality.value = 'HD'
    subtitles.value = []
    selectedSubtitle.value = null
    await loadPlayback(
      {
        source: src,
        animeUrl: url,
        animeName: title,
        episodeNumber: Number(episode.number),
        version: episode.version || '',
      },
      openRequest,
    )
    if (openRequest !== requestVersion) return
    await resolveStream()
  }

  function closePlayer() {
    clearVerification()
    void savePlayback(true)
    ++mediaEpoch.value
    playback.value = null
    resumePosition.value = null
    clock = null
    ++requestVersion
    isOpen.value = false
    nativePlayerActive.value = false
    nativePlayerInPip.value = false
    desktopPipActive.value = false
    exactResumeOnRestore.value = false
    seriesCoverUrl.value = ''
    videoUrl.value = null
    audioStreamUrl.value = null
    currentEpisode.value = null
    error.value = null
    subtitles.value = []
    selectedSubtitle.value = null
    availableQualities.value = {}
    availableServers.value = []
    isDownloaded.value = false
    isHls.value = false
    isLoading.value = false
    container.value = null
    audioTracks.value = []
    selectedAudio.value = null
    chapters.value = []
  }

  async function loadLocalEpisode(episode: Episode, request: number) {
    const taskId = episode.downloadTaskId
    if (taskId == null) return
    clearVerification()
    currentEpisode.value = episode
    isOpen.value = true
    isLoading.value = false
    error.value = null
    isDownloaded.value = true
    isHls.value = false
    videoUrl.value = `/api/media/stream/${encodeURIComponent(taskId)}`
    availableQualities.value = {}
    availableServers.value = []
    serverType.value = 'Local (Disque)'
    selectedServer.value = 'auto'
    selectedQuality.value = 'HD'
    subtitles.value = []
    selectedSubtitle.value = null
    await loadPlayback({ taskId: String(taskId) }, request)
    if (request !== requestVersion) return
    if (playback.value) {
      if (playback.value.animeUrl) animeUrl.value = playback.value.animeUrl
      if (playback.value.source) source.value = playback.value.source
      if (currentEpisode.value && typeof playback.value.version === 'string')
        currentEpisode.value.version = playback.value.version
      const listMatch = episodes.value.find(
        (e) => e.downloadTaskId != null && String(e.downloadTaskId) === String(taskId),
      )
      if (listMatch && typeof playback.value.version === 'string')
        listMatch.version = playback.value.version
    }
    try {
      if (typeof api.getLocalMediaTracks === 'function') {
        const media = await api.getLocalMediaTracks(taskId)
        if (request !== requestVersion) return
        container.value = media.container || null
        subtitles.value = media.subtitles || []
        chapters.value = Array.isArray(media.chapters) ? media.chapters : []
        const mappedAudio = mapLocalAudioTracks(media.audioTracks)
        if (mappedAudio.length > 0) {
          audioTracks.value = mappedAudio
          const savedAudioKey = playback.value?.selection.audio
          const matchedSaved = savedAudioKey
            ? mappedAudio.find((t) => playbackTrackKey(t) === savedAudioKey)
            : undefined
          const defaultTrack = mappedAudio.find((t) => t.default) || mappedAudio[0]
          const chosen = matchedSaved || defaultTrack
          selectedAudio.value = chosen ? playbackTrackKey(chosen) : null
          if (chosen && chosen.src && (chosen.audioIndex ?? 0) > 0) {
            videoUrl.value = chosen.src
          }
        }
        chooseSubtitles()
      } else {
        const tracks = await api.getLocalSubtitles(taskId)
        if (request !== requestVersion) return
        subtitles.value = tracks
        chooseSubtitles()
      }
    } catch {
      try {
        const tracks = await api.getLocalSubtitles(taskId)
        if (request !== requestVersion) return
        subtitles.value = tracks
        chooseSubtitles()
      } catch {
        // Optional captions/tracks must never prevent the local video from playing.
      }
    }
    if (request === requestVersion) {
      maybeLaunchNativeAndroidPlayer()
    }
  }

  async function selectEpisode(targetIdx: number) {
    if (targetIdx < 0 || targetIdx >= episodes.value.length) return
    const target = episodes.value[targetIdx]
    void savePlayback(true)
    ++mediaEpoch.value
    const request = ++requestVersion
    clearVerification()
    error.value = null
    videoUrl.value = null
    subtitles.value = []
    selectedSubtitle.value = null
    availableQualities.value = {}
    availableServers.value = []
    isDownloaded.value = false
    isHls.value = false
    selectedServer.value = 'auto'
    selectedQuality.value = 'HD'

    if (target.downloadTaskId != null && !target.playerUrl && !target.downloadPageUrl) {
      await loadLocalEpisode(target, request)
      return
    }

    isLoading.value = true
    currentEpisode.value = target
    await loadPlayback(
      {
        source: source.value,
        animeUrl: animeUrl.value,
        animeName: animeTitle.value,
        episodeNumber: Number(target.number),
        version: target.version || '',
      },
      request,
    )
    selectedServer.value = sanitizeRemotePref(selectedServer.value, 'auto')
    selectedQuality.value = sanitizeRemotePref(selectedQuality.value, 'HD')
    if (request !== requestVersion) return
    await resolveStream()
  }

  async function stepEpisode(delta: 1 | -1) {
    const idx = findEpisodeIndex(episodes.value, currentEpisode.value)
    const nextIdx = idx + delta
    if (idx < 0 || nextIdx < 0 || nextIdx >= episodes.value.length) return
    await selectEpisode(nextIdx)
  }

  async function playNext() {
    await stepEpisode(1)
  }

  async function playPrev() {
    await stepEpisode(-1)
  }

  async function changeServer(srv: string) {
    void savePlayback(true)
    exactResumeOnRestore.value = true
    resumePosition.value = clock?.positionSeconds ?? null
    selectedServer.value = srv
    await resolveStream()
  }

  async function changeQuality(q: string) {
    void savePlayback(true)
    exactResumeOnRestore.value = true
    resumePosition.value = clock?.positionSeconds ?? null
    selectedQuality.value = q
    if (availableQualities.value && availableQualities.value[q]) {
      videoUrl.value = availableQualities.value[q]
    } else {
      await resolveStream()
    }
  }

  function changeSubtitle(src: string | null) {
    selectedSubtitle.value = src
    if (playback.value) playback.value.selection.subtitle = selection().subtitle
    void savePlayback(true)
  }

  function switchAudioTrack(trackKey: string | null) {
    selectedAudio.value = trackKey
    if (isDownloaded.value && trackKey) {
      const matched = audioTracks.value.find((track) => playbackTrackKey(track) === trackKey)
      if (matched?.src && matched.src !== videoUrl.value) {
        if (clock && Number.isFinite(clock.positionSeconds)) {
          exactResumeOnRestore.value = true
          resumePosition.value = clock.positionSeconds
        }
        videoUrl.value = matched.src
      }
    }
    if (playback.value) playback.value.selection.audio = trackKey
    void savePlayback(true)
  }

  function setPlaybackRate(rate: number) {
    if (!Number.isFinite(rate) || rate < 0.25 || rate > 4) return
    playbackRate.value = rate
  }

  async function playLocalFile(
    taskId: string | number,
    title: string,
    epNum: number | string,
    fileName?: string,
    playlist: Episode[] = [],
    knownAnimeUrl = '',
    coverUrl = '',
  ) {
    void savePlayback(true)
    if (desktopPipActive.value) {
      desktopPipActive.value = false
      void closeDesktopPipWindow()
    }
    ++mediaEpoch.value
    const request = ++requestVersion
    nativePlayerActive.value = false
    nativePlayerInPip.value = false
    exactResumeOnRestore.value = false
    animeTitle.value = title
    animeUrl.value = knownAnimeUrl
    seriesCoverUrl.value = coverUrl || ''
    source.value = 'local'
    const epObj: Episode = {
      number: epNum,
      title: fileName || `Épisode ${epNum}`,
      version: '',
      isDownloaded: true,
      downloadTaskId: taskId,
    }
    if (playlist.length) {
      const combined = playlist.map((item) => ({ ...item }))
      if (findEpisodeIndex(combined, epObj) < 0) combined.push(epObj)
      const sorted = sortEpisodesAscending(combined)
      episodes.value = sorted
      const activeIdx = findEpisodeIndex(sorted, epObj)
      await loadLocalEpisode(activeIdx >= 0 ? sorted[activeIdx] : epObj, request)
    } else {
      episodes.value = []
      await loadLocalEpisode(epObj, request)
    }
  }

  function setExternalPlayerConfig(config: ExternalPlayerSettings | null) {
    externalPlayer.value = config
  }

  async function loadExternalPlayerConfig(force = false) {
    if ((!force && externalPlayer.value) || !api.getExternalPlayerSettings) return
    if (isAndroidEngineBooting()) {
      const engine = await waitForAndroidEngine()
      if (!engine.ready) return
    }
    try {
      externalPlayer.value = await api.getExternalPlayerSettings()
    } catch {
      // Leave null so the built-in player remains available seamlessly.
    }
  }

  function dismissExternalWatch() {
    pendingExternalWatch.value = null
  }

  function triggerAndroidExternalIntent(res: ExternalPlayerLaunchResponse) {
    if (res.mode !== 'android_intent' || !res.androidIntent) return
    if (typeof window === 'undefined') {
      throw new Error('Pont Android indisponible.')
    }
    const bridge = (
      window as Window & { AnimeLabAndroid?: { openExternalPlayer?: (payload: string) => string } }
    ).AnimeLabAndroid
    if (!bridge || typeof bridge.openExternalPlayer !== 'function') {
      throw new Error('Pont Android indisponible.')
    }
    const raw = bridge.openExternalPlayer(JSON.stringify(res.androidIntent))
    const parsed = raw ? (JSON.parse(raw) as { launched?: unknown; error?: string }) : null
    if (!parsed?.launched) {
      throw new Error(parsed?.error || 'Impossible d’ouvrir le lecteur externe.')
    }
  }

  async function launchCurrentInExternalPlayer(): Promise<ExternalPlayerLaunchResponse> {
    if (!currentEpisode.value || !api.launchExternalPlayer) {
      throw new Error('Aucun épisode prêt pour le lecteur externe.')
    }
    const title =
      (currentEpisode.value.isStandalone || currentEpisode.value.preserveTitle) &&
      currentEpisode.value.title
        ? `${animeTitle.value} - ${currentEpisode.value.title}`
        : `${animeTitle.value} - Épisode ${currentEpisode.value.number}`
    const taskId =
      isDownloaded.value && currentEpisode.value.downloadTaskId != null
        ? String(currentEpisode.value.downloadTaskId)
        : null
    const payload = taskId
      ? { taskId, title }
      : videoUrl.value
        ? {
            streamUrl: videoUrl.value,
            isHls: isHls.value,
            title,
            subtitles: subtitles.value,
          }
        : null
    if (!payload) {
      throw new Error('Aucun flux disponible pour le lecteur externe.')
    }

    externalLaunching.value = true
    try {
      const res = await api.launchExternalPlayer(payload)
      triggerAndroidExternalIntent(res)
      pendingExternalWatch.value = {
        animeTitle: animeTitle.value,
        animeUrl: animeUrl.value || playback.value?.animeUrl || '',
        source: source.value,
        episodeNumber: currentEpisode.value.number,
        version: currentEpisode.value.version || playback.value?.version || '',
        playerName: res.player,
      }
      return res
    } finally {
      externalLaunching.value = false
    }
  }

  async function launchEpisodeExternal(params: {
    title: string
    animeUrl: string
    source: string
    episode: Episode
    allEpisodes?: Episode[]
    taskId?: string | number | null
  }): Promise<ExternalPlayerLaunchResponse> {
    if (!api.launchExternalPlayer) {
      throw new Error('Lecteur externe indisponible.')
    }
    const displayTitle =
      (params.episode.isStandalone || params.episode.preserveTitle) && params.episode.title
        ? `${params.title} - ${params.episode.title}`
        : `${params.title} - Épisode ${params.episode.number}`
    externalLaunching.value = true
    try {
      let launchPayload: {
        taskId?: string | null
        streamUrl?: string | null
        isHls?: boolean
        title?: string
        subtitles?: SubtitleTrack[]
      }
      let fallback: () => Promise<void>

      if (params.taskId != null) {
        launchPayload = { taskId: String(params.taskId), title: displayTitle }
        fallback = async () => {
          await playLocalFile(
            params.taskId!,
            params.title,
            params.episode.number,
            params.episode.title,
            params.allEpisodes || [],
          )
        }
      } else {
        const targetUrl = params.episode.playerUrl || params.episode.downloadPageUrl || ''
        if (!targetUrl && params.episode.downloadTaskId == null) {
          throw new Error('Aucun lien de streaming disponible pour cet épisode.')
        }
        const streamRes = await api.resolveVideoStream({
          animeName: params.title,
          episodeNumber: params.episode.number,
          episodeUrl: targetUrl,
          animeUrl: params.animeUrl,
          version: params.episode.version || '',
          source: params.source,
          taskId: params.episode.downloadTaskId ?? undefined,
        })
        const finalUrl = streamRes.streamUrl || streamRes.videoUrl
        if (!finalUrl) {
          throw new Error(
            streamRes.error || "Impossible d'extraire la vidéo directe pour cet hébergeur.",
          )
        }
        const streamTaskId =
          streamRes.isDownloaded && (streamRes as { taskId?: string | number }).taskId != null
            ? String((streamRes as { taskId?: string | number }).taskId)
            : null
        launchPayload = streamTaskId
          ? { taskId: streamTaskId, title: displayTitle }
          : {
              streamUrl: finalUrl,
              isHls: Boolean(streamRes.isHls) || finalUrl.includes('.m3u8'),
              title: displayTitle,
              subtitles: streamRes.subtitles || [],
            }
        fallback = async () => {
          await openPlayer(
            params.title,
            params.animeUrl,
            params.source,
            params.episode,
            params.allEpisodes || [],
          )
        }
      }

      const res = await api.launchExternalPlayer(launchPayload)
      triggerAndroidExternalIntent(res)
      pendingExternalWatch.value = {
        animeTitle: params.title,
        animeUrl: params.animeUrl,
        source: params.source,
        episodeNumber: params.episode.number,
        version: params.episode.version || '',
        playerName: res.player,
        fallback,
      }
      return res
    } finally {
      externalLaunching.value = false
    }
  }

  return {
    mediaEpoch,
    playback,
    resumePosition,
    progressNotice,
    audioTracks,
    selectedAudio,
    chapters,
    container,
    playbackRate,
    recordTime,
    savePlayback,
    isOpen,
    animeTitle,
    animeUrl,
    seriesCoverUrl,
    source,
    currentEpisode,
    episodes,
    videoUrl,
    audioStreamUrl,
    subtitles,
    selectedSubtitle,
    isDownloaded,
    isHls,
    availableQualities,
    availableServers,
    selectedQuality,
    selectedServer,
    serverType,
    isLoading,
    error,
    challenges,
    externalPlayer,
    externalLaunching,
    pendingExternalWatch,
    nativePlayerActive,
    nativePlayerInPip,
    desktopPipActive,
    exactResumeOnRestore,
    shouldUseNativeAndroidPlayer,
    canLaunchExternal,
    prefersExternal,
    hasNext,
    nextEpisode,
    hasPrev,
    openPlayer,
    playLocalFile,
    closePlayer,
    detachToDesktopPip,
    handleDesktopPipSync,
    returnToNativeAndroidPlayer,
    playNext,
    playPrev,
    selectEpisode,
    changeServer,
    changeQuality,
    changeSubtitle,
    switchAudioTrack,
    setPlaybackRate,
    resolveStream,
    handleNativePlaybackSync,
    setExternalPlayerConfig,
    loadExternalPlayerConfig,
    dismissExternalWatch,
    launchCurrentInExternalPlayer,
    launchEpisodeExternal,
  }
})
