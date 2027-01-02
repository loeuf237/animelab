import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import ts from 'typescript'
import { tempModuleUrl } from './_temp-module.mjs'

const prefsCode = ts.transpileModule(
  await readFile(new URL('../src/utils/playerPreferences.ts', import.meta.url), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } },
).outputText
const prefsMod = await import(tempModuleUrl(prefsCode, 'player-prefs'))

test('playerPreferences formats times, clamps seek targets, and guards editable inputs', () => {
  assert.equal(prefsMod.formatPlayerTime(0), '0:00')
  assert.equal(prefsMod.formatPlayerTime(85), '1:25')
  assert.equal(prefsMod.formatPlayerTime(3665), '1:01:05')
  assert.equal(prefsMod.formatPlayerTime(-5), '0:00')

  assert.equal(prefsMod.clampSeekTime(10, 85, 1400), 95)
  assert.equal(prefsMod.clampSeekTime(1390, 85, 1400), 1400)
  assert.equal(prefsMod.clampSeekTime(3, -10, 1400), 0)

  assert.equal(prefsMod.isPlayerShortcutEditableTarget({ tagName: 'INPUT' }), true)
  assert.equal(prefsMod.isPlayerShortcutEditableTarget({ tagName: 'TEXTAREA' }), true)
  assert.equal(prefsMod.isPlayerShortcutEditableTarget({ tagName: 'SELECT' }), true)
  assert.equal(
    prefsMod.isPlayerShortcutEditableTarget({ tagName: 'DIV', isContentEditable: true }),
    true,
  )
  assert.equal(prefsMod.isPlayerShortcutEditableTarget({ tagName: 'BODY' }), false)
  assert.equal(prefsMod.isPlayerShortcutEditableTarget(null), false)
})

test('playerPreferences persists skipIntroSeconds, autoPlayNext, and subtitle appearance', (t) => {
  const store = new Map()
  const prevStorage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: (k) => store.delete(k),
    },
  })
  t.after(() => {
    if (prevStorage) Object.defineProperty(globalThis, 'localStorage', prevStorage)
    else delete globalThis.localStorage
  })

  assert.equal(prefsMod.readPlayerUxPreferences().skipIntroSeconds, 85)
  assert.equal(prefsMod.readPlayerUxPreferences().autoPlayNext, true)
  assert.equal(prefsMod.readPlayerUxPreferences().subtitleFont, 'vlc')
  assert.equal(prefsMod.readPlayerUxPreferences().subtitleScalePercent, 100)
  assert.equal(prefsMod.readPlayerUxPreferences().subtitleBgOpacity, 0)

  // Legacy SM/MD/LG/XL migration
  store.set(
    'animelab_player_ux_v1',
    JSON.stringify({ subtitleScale: 'lg', subtitleBgOpacity: 0.5 }),
  )
  const migrated = prefsMod.readPlayerUxPreferences()
  assert.equal(migrated.subtitleScalePercent, 120)
  assert.equal(migrated.subtitleFont, 'vlc')
  assert.equal(migrated.subtitleBgOpacity, 0.5)

  prefsMod.writePlayerUxPreferences({
    ...prefsMod.DEFAULT_PLAYER_UX_PREFS,
    skipIntroSeconds: 90,
    autoPlayNext: false,
    subtitleScalePercent: 130,
    subtitleFont: 'serif',
    subtitleBgOpacity: 0.5,
  })
  const loaded = prefsMod.readPlayerUxPreferences()
  assert.equal(loaded.skipIntroSeconds, 90)
  assert.equal(loaded.autoPlayNext, false)
  assert.equal(loaded.subtitleScalePercent, 130)
  assert.equal(loaded.subtitleFont, 'serif')
  assert.equal(loaded.subtitleBgOpacity, 0.5)
  assert.equal(prefsMod.clampSubtitleScalePercent(240), 180)
  assert.equal(prefsMod.clampSubtitleScalePercent(25), 60)
  assert.equal(prefsMod.subtitleScaleToEm('lg'), '1.25em')
})

test('computeResponsiveSubtitleMetrics scales proportionally for desktop, PiP, and compact mobile', () => {
  const desktop1080 = prefsMod.computeResponsiveSubtitleMetrics(1920, 1080, 100, 16 / 9)
  const modal960 = prefsMod.computeResponsiveSubtitleMetrics(960, 540, 100, 16 / 9)
  const pip480 = prefsMod.computeResponsiveSubtitleMetrics(480, 270, 100, 16 / 9)
  const mobilePortrait = prefsMod.computeResponsiveSubtitleMetrics(390, 220, 100, 16 / 9)
  const boosted = prefsMod.computeResponsiveSubtitleMetrics(960, 540, 130, 16 / 9)
  const reduced = prefsMod.computeResponsiveSubtitleMetrics(960, 540, 70, 16 / 9)

  // VLC ~5.4% height calibration on desktop/landscape
  assert.ok(
    desktop1080.fontSizePx >= 54 && desktop1080.fontSizePx <= 62,
    `desktop1080=${desktop1080.fontSizePx}`,
  )
  assert.ok(
    modal960.fontSizePx >= 27 && modal960.fontSizePx <= 31,
    `modal960=${modal960.fontSizePx}`,
  )
  assert.ok(desktop1080.fontSizePx > modal960.fontSizePx)
  assert.ok(modal960.fontSizePx > pip480.fontSizePx)
  assert.equal(mobilePortrait.isCompactViewport, true)
  assert.ok(
    mobilePortrait.fontSizePx >= 13 && mobilePortrait.fontSizePx <= 16,
    `mobile=${mobilePortrait.fontSizePx}`,
  )
  assert.ok(pip480.fontSizePx >= 14 && pip480.fontSizePx <= 17, `pip480=${pip480.fontSizePx}`)
  assert.ok(boosted.fontSizePx > modal960.fontSizePx)
  assert.ok(reduced.fontSizePx < modal960.fontSizePx)
  assert.ok(modal960.strokePx >= 1.5 && modal960.bottomMarginPx >= 24)
})

test('VideoPlayerModal wires responsive VLC subtitles, controls pointer isolation, and desktop PiP', async () => {
  const [modalSrc, controlsSrc, nextSrc, helpSrc, subsSrc] = await Promise.all([
    readFile(new URL('../src/components/VideoPlayerModal.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerControlsBar.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerNextOverlay.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerShortcutsHelp.vue', import.meta.url), 'utf8'),
    readFile(
      new URL('../src/components/player/PlayerSubtitlesOverlay.vue', import.meta.url),
      'utf8',
    ),
  ])

  assert.match(modalSrc, /isPlayerShortcutEditableTarget/)
  assert.match(modalSrc, /togglePictureInPicture/)
  assert.match(modalSrc, /openDesktopPipWindow/)
  assert.match(modalSrc, /computeEffectiveResumeSeconds/)
  assert.match(modalSrc, /isInteractiveStageTarget/)
  assert.match(modalSrc, /stagePointerActive/)
  assert.match(modalSrc, /PlayerSubtitlesOverlay/)
  assert.match(modalSrc, /data-testid="player-sub-size-dec"/)
  assert.match(modalSrc, /data-testid="player-sub-size-inc"/)
  assert.match(modalSrc, /player-sub-font-/)
  assert.match(modalSrc, /startNextCountdown/)
  assert.match(modalSrc, /skipIntro/)
  assert.match(controlsSrc, /@pointerdown\.stop/)
  assert.match(controlsSrc, /@pointerup\.stop/)
  assert.match(controlsSrc, /data-testid="player-skip-intro-btn"/)
  assert.match(controlsSrc, /data-testid="player-pip-btn"/)
  assert.match(controlsSrc, /data-testid="player-fullscreen-btn"/)
  assert.match(nextSrc, /data-testid="player-next-overlay"/)
  assert.match(nextSrc, /@pointerdown\.stop/)
  assert.match(helpSrc, /data-testid="player-shortcuts-modal"/)
  assert.match(subsSrc, /data-testid="player-subtitles-overlay"/)
  assert.match(subsSrc, /DejaVu Sans/)
})

test('computeEffectiveResumeSeconds enforces <3min no-resume and 15s start/end auto-replay rules', () => {
  // Short videos (< 180s) never auto-resume
  assert.equal(prefsMod.computeEffectiveResumeSeconds(45, 90), 0)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(90, 179), 0)
  // Videos >= 180s closed at <= 15s or within 15s of end restart from 0
  assert.equal(prefsMod.computeEffectiveResumeSeconds(15, 1440), 0)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(10, 1440), 0)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(1425, 1440), 0)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(1432, 1440), 0)
  // Videos >= 180s strictly inside (15s, duration - 15s) resume normally
  assert.equal(prefsMod.computeEffectiveResumeSeconds(16, 1440), 16)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(600, 1440), 600)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(1424, 1440), 1424)
  assert.equal(prefsMod.computeEffectiveResumeSeconds(90, 180), 90)
})

test('player store, App.vue and Settings enforce native Android Media3 player exclusively (no legacy WebView fallback)', async () => {
  const [playerSrc, appSrc, settingsSrc, androidOverlaySrc, pipViewSrc] = await Promise.all([
    readFile(new URL('../src/stores/player.ts', import.meta.url), 'utf8'),
    readFile(new URL('../src/App.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/ExternalPlayerSettings.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/AndroidPlayerOverlay.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/views/DesktopPipPlayerView.vue', import.meta.url), 'utf8'),
  ])

  assert.match(playerSrc, /openNativeAndroidPlayer/)
  assert.match(playerSrc, /resumeNativeAndroidPlayer/)
  assert.match(playerSrc, /handleNativePlaybackSync/)
  assert.match(playerSrc, /nativePlayerActive/)
  assert.match(playerSrc, /nativePlayerInPip/)
  assert.match(playerSrc, /seriesCoverUrl/)
  assert.match(playerSrc, /currentEpisodeIndex/)
  assert.match(playerSrc, /case 'select_episode'/)
  assert.match(playerSrc, /case 'episode_changed'/)
  assert.match(playerSrc, /handleDesktopPipSync/)
  assert.doesNotMatch(playerSrc, /fallback_web/)
  assert.doesNotMatch(playerSrc, /readAndroidPlayerMode/)
  assert.match(appSrc, /animelab:native-playback-sync/)
  assert.match(appSrc, /animelab:desktop-pip-sync/)
  assert.match(appSrc, /!isAndroidNativeApp/)
  assert.match(appSrc, /AndroidPlayerOverlay/)
  assert.doesNotMatch(settingsSrc, /android-player-mode-select/)
  assert.match(androidOverlaySrc, /data-testid="android-pip-return-pill"/)
  assert.match(pipViewSrc, /data-testid="desktop-pip-restore-btn"/)
})

test('MKV chapter helpers detect active intro/outro/recap windows and UI wires contextual skip', async () => {
  const chapters = [
    { startSeconds: 0, endSeconds: 30, title: 'Prologue', kind: 'chapter' },
    { startSeconds: 30, endSeconds: 120, title: 'Opening', kind: 'intro' },
    { startSeconds: 120, endSeconds: 1320, title: 'Episode', kind: 'chapter' },
    { startSeconds: 1320, endSeconds: 1410, title: 'Ending', kind: 'outro' },
  ]

  assert.equal(prefsMod.findChapterAtTime(chapters, 10)?.title, 'Prologue')
  assert.equal(prefsMod.findActiveSkipChapter(chapters, 10), null)
  assert.equal(prefsMod.findActiveSkipChapter(chapters, 45)?.kind, 'intro')
  assert.equal(prefsMod.findActiveSkipChapter(chapters, 119.5), null)
  assert.equal(prefsMod.findActiveSkipChapter(chapters, 1350)?.kind, 'outro')

  const [modalSrc, controlsSrc, playerSrc] = await Promise.all([
    readFile(new URL('../src/components/VideoPlayerModal.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerControlsBar.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/stores/player.ts', import.meta.url), 'utf8'),
  ])

  assert.match(modalSrc, /data-testid="player-contextual-skip-btn"/)
  assert.match(modalSrc, /findActiveSkipChapter/)
  assert.match(controlsSrc, /data-testid="player-chapter-band"/)
  assert.match(playerSrc, /chapters\.value/)
})
