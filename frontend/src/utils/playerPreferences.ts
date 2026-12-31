export type SubtitleScale = 'sm' | 'md' | 'lg' | 'xl'
export type AspectMode = 'contain' | 'cover'
export type AndroidPlayerMode = 'native' | 'web'

export interface PlayerUxPreferences {
  skipIntroSeconds: number
  autoPlayNext: boolean
  subtitleScale: SubtitleScale
  subtitleBgOpacity: number
  aspectMode: AspectMode
  showRemainingTime: boolean
}

export interface MediaChapter {
  startSeconds: number
  endSeconds: number
  title: string
  kind?: 'intro' | 'outro' | 'recap' | 'preview' | 'chapter'
}

const PLAYER_UX_PREFS_KEY = 'animelab_player_ux_v1'
const ANDROID_PLAYER_MODE_KEY = 'animelab_android_player_mode_v1'

export function readAndroidPlayerMode(): AndroidPlayerMode {
  try {
    const raw = globalThis.localStorage?.getItem(ANDROID_PLAYER_MODE_KEY)
    return raw === 'web' ? 'web' : 'native'
  } catch {
    return 'native'
  }
}

export function writeAndroidPlayerMode(mode: AndroidPlayerMode): void {
  try {
    globalThis.localStorage?.setItem(ANDROID_PLAYER_MODE_KEY, mode === 'web' ? 'web' : 'native')
  } catch {
    /* ignore storage quota errors */
  }
}

export const SKIP_INTRO_PRESETS = [60, 85, 90, 120] as const
export const SUBTITLE_SCALES: SubtitleScale[] = ['sm', 'md', 'lg', 'xl']
export const SUBTITLE_BG_OPACITIES = [0, 0.5, 0.75] as const
export const PLAYBACK_SPEED_STEPS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2] as const

export const DEFAULT_PLAYER_UX_PREFS: PlayerUxPreferences = {
  skipIntroSeconds: 85,
  autoPlayNext: true,
  subtitleScale: 'md',
  subtitleBgOpacity: 0.75,
  aspectMode: 'contain',
  showRemainingTime: false,
}

export function readPlayerUxPreferences(): PlayerUxPreferences {
  try {
    const raw = globalThis.localStorage?.getItem(PLAYER_UX_PREFS_KEY)
    if (!raw) return { ...DEFAULT_PLAYER_UX_PREFS }
    const parsed = JSON.parse(raw) as Partial<PlayerUxPreferences>
    const skip = Number(parsed.skipIntroSeconds)
    const bg = Number(parsed.subtitleBgOpacity)
    return {
      skipIntroSeconds:
        Number.isFinite(skip) && skip >= 15 && skip <= 300
          ? Math.round(skip)
          : DEFAULT_PLAYER_UX_PREFS.skipIntroSeconds,
      autoPlayNext:
        typeof parsed.autoPlayNext === 'boolean'
          ? parsed.autoPlayNext
          : DEFAULT_PLAYER_UX_PREFS.autoPlayNext,
      subtitleScale:
        parsed.subtitleScale && SUBTITLE_SCALES.includes(parsed.subtitleScale)
          ? parsed.subtitleScale
          : DEFAULT_PLAYER_UX_PREFS.subtitleScale,
      subtitleBgOpacity:
        Number.isFinite(bg) && bg >= 0 && bg <= 1 ? bg : DEFAULT_PLAYER_UX_PREFS.subtitleBgOpacity,
      aspectMode: parsed.aspectMode === 'cover' ? 'cover' : 'contain',
      showRemainingTime: Boolean(parsed.showRemainingTime),
    }
  } catch {
    return { ...DEFAULT_PLAYER_UX_PREFS }
  }
}

export function writePlayerUxPreferences(prefs: PlayerUxPreferences): void {
  try {
    globalThis.localStorage?.setItem(PLAYER_UX_PREFS_KEY, JSON.stringify(prefs))
  } catch {
    /* ignore storage quota errors */
  }
}

export function formatPlayerTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00'
  const whole = Math.floor(seconds)
  const hrs = Math.floor(whole / 3600)
  const mins = Math.floor((whole % 3600) / 60)
  const secs = whole % 60
  const pad2 = (n: number) => String(n).padStart(2, '0')
  if (hrs > 0) return `${hrs}:${pad2(mins)}:${pad2(secs)}`
  return `${mins}:${pad2(secs)}`
}

export function clampSeekTime(current: number, delta: number, duration: number): number {
  const safeCurrent = Number.isFinite(current) && current >= 0 ? current : 0
  const target = safeCurrent + delta
  if (Number.isFinite(duration) && duration > 0) {
    return Math.max(0, Math.min(duration, target))
  }
  return Math.max(0, target)
}

export function isPlayerShortcutEditableTarget(target: EventTarget | null): boolean {
  if (!target || typeof target !== 'object') return false
  const el = target as { tagName?: unknown; isContentEditable?: unknown }
  const tag = typeof el.tagName === 'string' ? el.tagName.toUpperCase() : ''
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || Boolean(el.isContentEditable)
}

export function subtitleScaleToEm(scale: SubtitleScale): string {
  switch (scale) {
    case 'sm':
      return '0.9em'
    case 'lg':
      return '1.25em'
    case 'xl':
      return '1.48em'
    default:
      return '1.05em'
  }
}

export function findChapterAtTime(
  chapters: readonly MediaChapter[] | null | undefined,
  currentTime: number,
): MediaChapter | null {
  if (!Array.isArray(chapters) || !chapters.length || !Number.isFinite(currentTime)) return null
  return (
    chapters.find(
      (ch) =>
        Number.isFinite(ch.startSeconds) &&
        Number.isFinite(ch.endSeconds) &&
        currentTime >= ch.startSeconds &&
        currentTime < ch.endSeconds,
    ) ?? null
  )
}

export function findActiveSkipChapter(
  chapters: readonly MediaChapter[] | null | undefined,
  currentTime: number,
): MediaChapter | null {
  if (!Array.isArray(chapters) || !chapters.length || !Number.isFinite(currentTime)) return null
  return (
    chapters.find(
      (ch) =>
        (ch.kind === 'intro' || ch.kind === 'outro' || ch.kind === 'recap') &&
        Number.isFinite(ch.startSeconds) &&
        Number.isFinite(ch.endSeconds) &&
        currentTime >= ch.startSeconds &&
        currentTime < ch.endSeconds - 1,
    ) ?? null
  )
}
