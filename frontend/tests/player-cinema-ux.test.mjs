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

  prefsMod.writePlayerUxPreferences({
    ...prefsMod.DEFAULT_PLAYER_UX_PREFS,
    skipIntroSeconds: 90,
    autoPlayNext: false,
    subtitleScale: 'lg',
    subtitleBgOpacity: 0.5,
  })
  const loaded = prefsMod.readPlayerUxPreferences()
  assert.equal(loaded.skipIntroSeconds, 90)
  assert.equal(loaded.autoPlayNext, false)
  assert.equal(loaded.subtitleScale, 'lg')
  assert.equal(loaded.subtitleBgOpacity, 0.5)
  assert.equal(prefsMod.subtitleScaleToEm('lg'), '1.25em')
})

test('VideoPlayerModal wires #50 Skip Intro / Auto-Play and #51 shortcuts / PiP', async () => {
  const [modalSrc, controlsSrc, nextSrc, helpSrc] = await Promise.all([
    readFile(new URL('../src/components/VideoPlayerModal.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerControlsBar.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerNextOverlay.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/player/PlayerShortcutsHelp.vue', import.meta.url), 'utf8'),
  ])

  assert.match(modalSrc, /isPlayerShortcutEditableTarget/)
  assert.match(modalSrc, /togglePictureInPicture/)
  assert.match(modalSrc, /startNextCountdown/)
  assert.match(modalSrc, /skipIntro/)
  assert.match(controlsSrc, /data-testid="player-skip-intro-btn"/)
  assert.match(controlsSrc, /data-testid="player-pip-btn"/)
  assert.match(controlsSrc, /data-testid="player-fullscreen-btn"/)
  assert.match(nextSrc, /data-testid="player-next-overlay"/)
  assert.match(helpSrc, /data-testid="player-shortcuts-modal"/)
})

test('android player mode preference defaults to native and persists web fallback', (t) => {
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

  assert.equal(prefsMod.readAndroidPlayerMode(), 'native')
  prefsMod.writeAndroidPlayerMode('web')
  assert.equal(prefsMod.readAndroidPlayerMode(), 'web')
  prefsMod.writeAndroidPlayerMode('native')
  assert.equal(prefsMod.readAndroidPlayerMode(), 'native')
})

test('player store and App.vue wire native Android Media3 player bridge and sync event', async () => {
  const [playerSrc, appSrc, settingsSrc] = await Promise.all([
    readFile(new URL('../src/stores/player.ts', import.meta.url), 'utf8'),
    readFile(new URL('../src/App.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/ExternalPlayerSettings.vue', import.meta.url), 'utf8'),
  ])

  assert.match(playerSrc, /openNativeAndroidPlayer/)
  assert.match(playerSrc, /handleNativePlaybackSync/)
  assert.match(playerSrc, /nativePlayerActive/)
  assert.match(appSrc, /animelab:native-playback-sync/)
  assert.match(appSrc, /!playerStore\.nativePlayerActive/)
  assert.match(settingsSrc, /data-testid="android-player-mode-select"/)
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
