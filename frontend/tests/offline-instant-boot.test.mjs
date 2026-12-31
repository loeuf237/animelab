import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

test('instant boot & offline caches: startup, library watched queue, downloads snapshot & GPU CSS profile', async () => {
  const [startupSrc, appSrc, librarySrc, downloadsSrc, playerSrc, nativeCssSrc] = await Promise.all(
    [
      readFile(new URL('../src/stores/startup.ts', import.meta.url), 'utf8'),
      readFile(new URL('../src/App.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/stores/library.ts', import.meta.url), 'utf8'),
      readFile(new URL('../src/stores/downloads.ts', import.meta.url), 'utf8'),
      readFile(new URL('../src/stores/player.ts', import.meta.url), 'utf8'),
      readFile(new URL('../src/styles/native-os.css', import.meta.url), 'utf8'),
    ],
  )

  // Returning users enter 'app' immediately even while Android engine is booting
  assert.match(startupSrc, /if\s*\(hasCompletedBefore\)\s*\{\s*screen\.value\s*=\s*'app'/)
  assert.match(appSrc, /data-testid="engine-boot-banner"/)
  assert.match(appSrc, /data-testid="engine-boot-error"/)

  // Library store persists watchedMap + offline pendingWatched queue & engine-ready flush
  assert.match(librarySrc, /animelab_library_watched_v1/)
  assert.match(librarySrc, /animelab_library_pending_watched_v1/)
  assert.match(librarySrc, /flushPendingWatched/)

  // Downloads store hydrates snapshot immediately & guards cold-boot engine wait
  assert.match(downloadsSrc, /animelab_downloads_snapshot_v1/)
  assert.match(downloadsSrc, /isAndroidEngineBooting\(\)/)

  // Player store caches local resume position for offline fallback
  assert.match(playerSrc, /animelab_local_resume_v1/)

  // Android WebView GPU profile & long-list content-visibility containment
  assert.match(
    nativeCssSrc,
    /html\[data-runtime='android'\][\s\S]*backdrop-filter:\s*none\s*!important/,
  )
  assert.match(nativeCssSrc, /\.anikku-ep-item\s*\{[\s\S]*content-visibility:\s*auto/)
  assert.match(nativeCssSrc, /\.task-row-card\s*\{[\s\S]*content-visibility:\s*auto/)
})
