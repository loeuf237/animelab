import type { Episode, SubtitleTrack } from '@/types'
import type { PlaybackTrack } from '@/types/api'
import type { MediaChapter } from '@/utils/playerPreferences'

export const DESKTOP_PIP_STORAGE_KEY = 'animelab_desktop_pip_handoff_v1'
export const DESKTOP_PIP_CHANNEL_NAME = 'animelab-desktop-pip'

export interface DesktopPipHandoff {
  id: string
  createdAt: number
  animeTitle: string
  animeUrl: string
  source: string
  serverType: string
  episode: Episode
  episodes: Episode[]
  videoUrl: string
  audioStreamUrl: string | null
  isHls: boolean
  isDownloaded: boolean
  container: string | null
  subtitles: SubtitleTrack[]
  selectedSubtitle: string | null
  audioTracks: PlaybackTrack[]
  selectedAudio: string | null
  availableQualities: Record<string, string>
  availableServers: string[]
  selectedQuality: string
  selectedServer: string
  chapters: MediaChapter[]
  sessionId: string
  positionSeconds: number
  durationSeconds: number
  playbackRate: number
  volume: number
  muted: boolean
  paused: boolean
}

export interface DesktopPipSyncDetail {
  action: 'restore' | 'closed' | 'sync'
  handoffId?: string
  positionSeconds?: number
  durationSeconds?: number
  playbackRate?: number
  volume?: number
  muted?: boolean
  paused?: boolean
  ended?: boolean
  watched?: boolean
  selectedSubtitle?: string | null
  selectedAudio?: string | null
  animeUrl?: string
  animeTitle?: string
  episodeNumber?: string | number
  version?: string
}

export function createDesktopPipHandoffId(): string {
  return `pip-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function saveDesktopPipHandoff(handoff: DesktopPipHandoff): void {
  try {
    globalThis.localStorage?.setItem(DESKTOP_PIP_STORAGE_KEY, JSON.stringify(handoff))
  } catch {
    /* ignore storage quota errors */
  }
}

export function readDesktopPipHandoff(expectedId?: string | null): DesktopPipHandoff | null {
  try {
    const raw = globalThis.localStorage?.getItem(DESKTOP_PIP_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as DesktopPipHandoff
    if (!parsed || typeof parsed !== 'object' || !parsed.videoUrl) return null
    if (expectedId && parsed.id && parsed.id !== expectedId) return null
    return parsed
  } catch {
    return null
  }
}

export function clearDesktopPipHandoff(expectedId?: string | null): void {
  try {
    if (expectedId) {
      const current = readDesktopPipHandoff()
      if (current && current.id !== expectedId) return
    }
    globalThis.localStorage?.removeItem(DESKTOP_PIP_STORAGE_KEY)
  } catch {
    /* ignore storage errors */
  }
}

export function postDesktopPipChannel(detail: DesktopPipSyncDetail): void {
  try {
    if (typeof BroadcastChannel === 'function') {
      const ch = new BroadcastChannel(DESKTOP_PIP_CHANNEL_NAME)
      ch.postMessage(detail)
      ch.close()
    }
  } catch {
    /* ignore unavailable BroadcastChannel */
  }
}
