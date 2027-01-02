export type SubtitleScale = 'sm' | 'md' | 'lg' | 'xl'
export type SubtitleFont = 'vlc' | 'clean' | 'serif'
export type AspectMode = 'contain' | 'cover'

export const SHORT_VIDEO_NO_RESUME_SECONDS = 180
export const RESUME_EDGE_RESET_SECONDS = 15

/**
 * Compute effective resume timestamp when reopening a closed video:
 * - Videos shorter than 3 minutes (< 180s) never auto-resume (restart from 0).
 * - Videos closed within the first 15s (<= 15s) or within 15s of the end restart from 0.
 */
export function computeEffectiveResumeSeconds(
  positionSeconds: number | null | undefined,
  durationSeconds?: number | null,
): number {
  const pos = Number(positionSeconds)
  const dur = Number(durationSeconds)
  if (!Number.isFinite(pos) || pos <= 0) return 0
  if (Number.isFinite(dur) && dur > 0 && dur < SHORT_VIDEO_NO_RESUME_SECONDS) return 0
  if (pos <= RESUME_EDGE_RESET_SECONDS) return 0
  if (Number.isFinite(dur) && dur > 0 && dur - pos <= RESUME_EDGE_RESET_SECONDS) return 0
  return pos
}

export interface PlayerUxPreferences {
  skipIntroSeconds: number
  autoPlayNext: boolean
  subtitleScalePercent: number
  subtitleFont: SubtitleFont
  subtitleBgOpacity: number
  aspectMode: AspectMode
  showRemainingTime: boolean
  /** @deprecated Migrated automatically to subtitleScalePercent */
  subtitleScale?: SubtitleScale
}

export interface MediaChapter {
  startSeconds: number
  endSeconds: number
  title: string
  kind?: 'intro' | 'outro' | 'recap' | 'preview' | 'chapter'
}

export interface ResponsiveSubtitleMetrics {
  fontSizePx: number
  strokePx: number
  shadowPx: number
  bottomMarginPx: number
  maxWidthCss: string
  activeVideoHeightPx: number
  isCompactViewport: boolean
}

const PLAYER_UX_PREFS_KEY = 'animelab_player_ux_v1'

export const SKIP_INTRO_PRESETS = [60, 85, 90, 120] as const
export const SUBTITLE_SCALES: SubtitleScale[] = ['sm', 'md', 'lg', 'xl']
export const SUBTITLE_FONTS: SubtitleFont[] = ['vlc', 'clean', 'serif']
export const SUBTITLE_SCALE_MIN = 60
export const SUBTITLE_SCALE_MAX = 180
export const SUBTITLE_SCALE_STEP = 10
export const SUBTITLE_BG_OPACITIES = [0, 0.5, 0.75] as const
export const PLAYBACK_SPEED_STEPS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2] as const

export const DEFAULT_PLAYER_UX_PREFS: PlayerUxPreferences = {
  skipIntroSeconds: 85,
  autoPlayNext: true,
  subtitleScalePercent: 100,
  subtitleFont: 'vlc',
  subtitleBgOpacity: 0,
  aspectMode: 'contain',
  showRemainingTime: false,
}

function legacyScaleToPercent(scale?: SubtitleScale): number {
  switch (scale) {
    case 'sm':
      return 80
    case 'lg':
      return 120
    case 'xl':
      return 145
    default:
      return 100
  }
}

export function clampSubtitleScalePercent(percent: number): number {
  if (!Number.isFinite(percent)) return DEFAULT_PLAYER_UX_PREFS.subtitleScalePercent
  const rounded = Math.round(percent / SUBTITLE_SCALE_STEP) * SUBTITLE_SCALE_STEP
  return Math.max(SUBTITLE_SCALE_MIN, Math.min(SUBTITLE_SCALE_MAX, rounded))
}

export function readPlayerUxPreferences(): PlayerUxPreferences {
  try {
    const raw = globalThis.localStorage?.getItem(PLAYER_UX_PREFS_KEY)
    if (!raw) return { ...DEFAULT_PLAYER_UX_PREFS }
    const parsed = JSON.parse(raw) as Partial<PlayerUxPreferences>
    const skip = Number(parsed.skipIntroSeconds)
    const bg = Number(parsed.subtitleBgOpacity)
    const rawPercent = Number(parsed.subtitleScalePercent)
    const scalePercent = Number.isFinite(rawPercent)
      ? clampSubtitleScalePercent(rawPercent)
      : parsed.subtitleScale && SUBTITLE_SCALES.includes(parsed.subtitleScale)
        ? legacyScaleToPercent(parsed.subtitleScale)
        : DEFAULT_PLAYER_UX_PREFS.subtitleScalePercent
    const font: SubtitleFont =
      parsed.subtitleFont && SUBTITLE_FONTS.includes(parsed.subtitleFont)
        ? parsed.subtitleFont
        : DEFAULT_PLAYER_UX_PREFS.subtitleFont
    return {
      skipIntroSeconds:
        Number.isFinite(skip) && skip >= 15 && skip <= 300
          ? Math.round(skip)
          : DEFAULT_PLAYER_UX_PREFS.skipIntroSeconds,
      autoPlayNext:
        typeof parsed.autoPlayNext === 'boolean'
          ? parsed.autoPlayNext
          : DEFAULT_PLAYER_UX_PREFS.autoPlayNext,
      subtitleScalePercent: scalePercent,
      subtitleFont: font,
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
    const clean: PlayerUxPreferences = {
      skipIntroSeconds: prefs.skipIntroSeconds,
      autoPlayNext: prefs.autoPlayNext,
      subtitleScalePercent: clampSubtitleScalePercent(prefs.subtitleScalePercent),
      subtitleFont: SUBTITLE_FONTS.includes(prefs.subtitleFont)
        ? prefs.subtitleFont
        : DEFAULT_PLAYER_UX_PREFS.subtitleFont,
      subtitleBgOpacity: prefs.subtitleBgOpacity,
      aspectMode: prefs.aspectMode,
      showRemainingTime: prefs.showRemainingTime,
    }
    globalThis.localStorage?.setItem(PLAYER_UX_PREFS_KEY, JSON.stringify(clean))
  } catch {
    /* ignore storage quota errors */
  }
}

/**
 * Compute responsive subtitle proportions relative to the active video frame.
 *
 * Calibrated to VLC's Freetype default (`freetype-rel-fontsize = 16`, ~5.4% of
 * active video height on 16:9 desktop/landscape) and BBC/Netflix mobile
 * proximity guidelines (slightly higher relative minimum on compact portrait
 * phone frames so 1-2 lines remain crisp at arm's length without crowding).
 */
export function computeResponsiveSubtitleMetrics(
  stageWidth: number,
  stageHeight: number,
  scalePercent = 100,
  videoAspect = 16 / 9,
): ResponsiveSubtitleMetrics {
  const safeW = Number.isFinite(stageWidth) && stageWidth > 0 ? stageWidth : 960
  const safeH = Number.isFinite(stageHeight) && stageHeight > 0 ? stageHeight : 540
  const ratio = Number.isFinite(videoAspect) && videoAspect > 0.2 ? videoAspect : 16 / 9

  // Actual rendered video box height inside `object-fit: contain`.
  const activeVideoHeightPx = Math.min(safeH, safeW / ratio)
  const activeVideoWidthPx = Math.min(safeW, safeH * ratio)
  const isCompactViewport = safeW <= 540
  const multiplier = clampSubtitleScalePercent(scalePercent) / 100

  let baseFontPx: number
  if (isCompactViewport) {
    // Compact mobile portrait or Desktop PiP mini-window (<= 540px wide):
    // Keep VLC ~5.6% video height ratio with a crisp 13px floor so 2 lines stay clean
    // without wrapping onto 3 lines or colliding with center HUD overlays.
    baseFontPx = Math.max(13, Math.min(22, activeVideoHeightPx * 0.056))
  } else {
    // Desktop / tablet / mobile landscape: VLC default ~5.4% of rendered video height.
    baseFontPx = Math.max(16, Math.min(64, activeVideoHeightPx * 0.054))
  }

  const fontSizePx = Math.round(Math.max(11, Math.min(88, baseFontPx * multiplier)) * 10) / 10
  const strokePx = Math.round(Math.max(1.2, Math.min(5.5, fontSizePx * 0.072)) * 10) / 10
  const shadowPx = Math.round(Math.max(1.4, Math.min(6, fontSizePx * 0.058)) * 10) / 10
  // VLC/Netflix cinema bottom safe margin (~5.2% of rendered video height).
  const letterboxBottom = Math.max(0, (safeH - activeVideoHeightPx) / 2)
  const bottomMarginPx = Math.round(
    letterboxBottom + Math.max(10, Math.min(56, activeVideoHeightPx * 0.052)),
  )
  const maxWidthPx = Math.round(activeVideoWidthPx * (isCompactViewport ? 0.92 : 0.88))

  return {
    fontSizePx,
    strokePx,
    shadowPx,
    bottomMarginPx,
    maxWidthCss: `min(${maxWidthPx}px, ${isCompactViewport ? '92%' : '88%'})`,
    activeVideoHeightPx: Math.round(activeVideoHeightPx),
    isCompactViewport,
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
