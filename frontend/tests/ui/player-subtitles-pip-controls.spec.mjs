import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

// 10s 320x180 16:9 VP8 WebM fixture (royalty-free, works in open-source Playwright Chromium without ffmpeg)
const SAMPLE_VIDEO_BYTES = Buffer.from(
  'GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAAhUEU2bdLpNu4tTq4QVSalmU6yBoU27i1OrhBZUrmtTrIHYTbuMU6uEElTDZ1OsggE1TbuMU6uEHFO7a1OsggfO7AEAAAAAAABZAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAVSalmsirXsYMPQkBNgI1MYXZmNjMuMjIuMTAwV0GNTGF2ZjYzLjIyLjEwMESJiEDDiAAAAAAAFlSua9iuAQAAAAAAAE/XgQFzxYjvZCvJ4HGFjpyBACK1nIN1bmSIgQCGhVZfVlA4g4EBI+ODhB3NZQDgkbCCAUC6gbSagQJVsIRVuYEBVe6BAOwBAAAAAAAAAgAAElTDZ/xzc6BjwIBnyJpFo4dFTkNPREVSRIeNTGF2ZjYzLjIyLjEwMHNz1mPAi2PFiO9kK8ngcYWOZ8ihRaOHRU5DT0RFUkSHlExhdmM2My4zMS4xMDIgbGlidnB4Z8ihRaOIRFVSQVRJT05Eh5MwMDowMDoxMC4wMDAwMDAwMDAAH0O2dULZ54EAo0CbgQAAgFAPAJ0BKkABtAAARwiFhYiFhIgCAgJ1qgIGZmT3BoFkn2vbmyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eycuAP7/FQ9/VeIMz2v/+Fa3s9geToCjnYEB9ACxAgABEBAAGAAYWC/0AAiABDNfrXJPlYAAo52BA+gAsQIAARAQABgAGFgv9AAIgAQzX61yT5WAAKOdgQXcALECAAEQEAAYABhYL/QACIAEM1+tck+VgACjQJuBB9CAUA8AnQEqQAG0AABHCIWFiIWEiAICAnWqAgZmZPcGgWSfa9ubJzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jy4A/v8VD39V4gzPa//4Vrez2B5OgKOdgQnEALECAAEQEAAYABhYL/QACIAEM1+tck+VgACjnYELuACxAgABEBAAGAAYWC/0AAiABDNfrXJPlYAAo52BDawAsQIAARAQABgAGFgv9AAIgAQzX61yT5WAAKNAm4EPoIBQDwCdASpAAbQAAEcIhYWIhYSIAgICdaoCBmZk9waBZJ9r25snOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnLgD+/xUPf1XiDM9r//hWt7PYHk6Ao6GBEZQAMQMAARAQABgAGFgv9Bf6BgYACIAEM1+tck+VgACjnYETiACxAgABEBAAGAAYWC/0AAiABDNfrXJPlYAAH0O2dUMz54IVfKOdgQAAALECAAEQEAAYABhYL/QACIAEM1+tck+VgACjQJuBAfSAUA8AnQEqQAG0AABHCIWFiIWEiAICAnWqAgZmZPcGgWSfa9ubJzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jy4A/v8VD39V4gzPa//4Vrez2B5OgKOkgQPoAJEDAAEQEAAYABhYL/QX+gYGC/0DAAiABDNfrXJPlYAAo0CbgQXcgFAPAJ0BKkABtAAARwiFhYiFhIgCAgJ1qgIGZmT3BoFkn2vbmyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eyc4eycuAP7/FQ9/VeIMz2v/+Fa3s9geToCjpIEH0ACRAwABEBAAGAAYWC/0F/oGBgv9AwAIgAQzX61yT5WAAKNAm4EJxIBQDwCdASpAAbQAAEcIhYWIhYSIAgICdaoCBmZk9waBZJ9r25snOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnOHsnLgD+/xUPf1XiDM9r//hWt7PYHk6Ao6SBC7gAkQMAARAQABgAGFgv9Bf6BgYL/QMACIAEM1+tck+VgACjQJuBDayAUA8AnQEqQAG0AABHCIWFiIWEiAICAnWqAgZmZPcGgWSfa9ubJzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jy4A/v8VD39V4gzPa//4Vrez2B5OgKOkgQ+gAJEDAAEQEAAYABhYL/QX+gYGC/0DAAiABDNfrXJPlYAAHFO7a0CAu4+zgQC3iveBAfGCAbbwgQO7kLOCB9C3iveBAfGCAbbwgf67kbOCD6C3i/eBAfGCAbbwggH5u5Czghdwt4r3gQHxggSV8IEju5CzghtYt4r3gQHxggSV8IHnu5Gzgh9At4v3gQHxggSV8IIBq7uRs4IjKLeL94EB8YIElfCCAm8=',
  'base64',
)

async function setupPlayerFixtures(page, { isDesktop = true } = {}) {
  await mockApp(page, {
    taskList: [],
    externalPlayerSettings: {
      available: true,
      platform: isDesktop ? 'desktop' : 'android',
      clientLocal: true,
      preset: 'none',
      customPath: '',
      preferExternal: false,
      configured: true,
      resolvedPath: isDesktop ? '/usr/bin/xdg-open' : 'android-intent',
      detected: [{ id: 'system', label: 'Lecteur système', path: '/usr/bin/xdg-open' }],
    },
  })

  await page.route('**/api/anime/detail*', (route) =>
    route.fulfill({
      json: {
        success: true,
        source: 'local',
        sourceName: 'Local',
        isFavorite: false,
        autoDownload: false,
        downloadedEpisodes: [14],
        watchedEpisodes: [],
        totalEpisodes: 1,
        downloadedCount: 1,
        watchedCount: 0,
        anime: {
          title: 'Sintel Open Animation',
          url: 'https://demo.example/anime/sintel/',
          imageUrl: '',
          source: 'local',
          version: 'MULTI',
          genres: ['Fantasy'],
          episodes: [
            {
              number: 14,
              title: 'Episode 14',
              version: 'MULTI',
              playerUrl: 'https://demo.example/anime/sintel/ep-14/',
              downloadPageUrl: 'https://demo.example/anime/sintel/ep-14/',
              isDownloaded: true,
              isWatched: false,
              downloadTaskId: 'mp4-14',
            },
          ],
        },
      },
    }),
  )

  await page.route('**/api/playback/session', (route) =>
    route.fulfill({
      json: {
        sessionId: 'e'.repeat(32),
        source: 'local',
        animeUrl: 'https://demo.example/anime/sintel/',
        episodeNumber: 14,
        version: 'MULTI',
        positionSeconds: 0,
        durationSeconds: 10,
        selection: { quality: 'Original (Local)', server: 'auto', subtitle: 'auto', audio: null },
      },
    }),
  )

  await page.route('**/api/media/stream/resolve*', (route) =>
    route.fulfill({
      json: {
        success: true,
        isDownloaded: true,
        isHls: false,
        sourceType: 'local',
        taskId: 'mp4-14',
        container: 'mp4',
        streamUrl: '/api/media/stream/mp4-14',
        title: 'Sintel Open Animation - Épisode 14',
        serverType: 'Disque dur (Local)',
        selectedQuality: 'Original (Local)',
        qualities: {},
        audioTracks: [
          {
            index: 0,
            streamIndex: 1,
            srclang: 'ja',
            label: 'Japonais (VO)',
            codec: 'aac',
            channels: 2,
            default: true,
            src: '/api/media/stream/mp4-14?audioTrack=0',
          },
        ],
        subtitles: [
          {
            kind: 'captions',
            label: 'Français',
            srclang: 'fr',
            src: '/api/media/stream/mp4-14/embedded-subtitle/2',
            default: true,
            embedded: true,
            codec: 'mov_text',
          },
          {
            kind: 'captions',
            label: 'English',
            srclang: 'en',
            src: '/api/media/stream/mp4-14/embedded-subtitle/3',
            default: false,
            embedded: true,
            codec: 'mov_text',
          },
        ],
      },
    }),
  )

  await page.route(/\/api\/media\/stream\/mp4-14/, (route) => {
    if (route.request().url().includes('/embedded-subtitle/')) {
      return route.fulfill({
        status: 200,
        contentType: 'text/vtt; charset=utf-8',
        body: [
          'WEBVTT',
          '',
          '00:00:00.000 --> 00:00:10.000',
          "Tu m'as l'air embêté, jeune homme.",
          'Les sous-titres VLC restent au-dessus de la barre.',
          '',
        ].join('\n'),
      })
    }
    return route.fulfill({
      status: 200,
      contentType: 'video/webm',
      headers: {
        'Accept-Ranges': 'bytes',
        'Content-Length': String(SAMPLE_VIDEO_BYTES.length),
      },
      body: SAMPLE_VIDEO_BYTES,
    })
  })
}

async function maybeShot(page, name) {
  const dir = process.env.ANIMELAB_CAPTURE_SCREENSHOTS_DIR
  if (!dir) return
  mkdirSync(dir, { recursive: true })
  await page.screenshot({ path: join(dir, name), fullPage: false })
}

test('desktop player lifts subtitles above progress bar, isolates controls clicks, scales VLC subtitles, and opens a detached PiP window without shrinking the main app', async ({
  page,
  context,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.addInitScript(() => {
    window.__pipOpened = []
    window.__pipClosed = 0
    window.pywebview = {
      api: {
        open_pip: async (url, title) => {
          window.__pipOpened.push({ url, title })
          return true
        },
        close_pip: async () => {
          window.__pipClosed += 1
          return true
        },
      },
    }
  })
  await setupPlayerFixtures(page, { isDesktop: true })

  await page.goto(
    '/app/anime?url=' + encodeURIComponent('https://demo.example/anime/sintel/') + '&source=local',
  )
  await page.locator('.anikku-ep-item').first().click()

  const modal = page.locator('.player-modal')
  await expect(modal).toBeVisible()

  // Wait for real video metadata and active subtitle cue rendering
  await expect
    .poll(() =>
      page.evaluate(() => {
        const v = document.querySelector('video.video-element')
        return v ? v.readyState : 0
      }),
    )
    .toBeGreaterThanOrEqual(2)

  // Ensure video is playing (muted to avoid headless autoplay policy restrictions)
  await page.evaluate(async () => {
    const v = document.querySelector('video.video-element')
    if (v) {
      v.muted = true
      v.currentTime = 1.5
      await v.play()
    }
  })

  const subOverlay = modal.getByTestId('player-subtitles-overlay')
  await expect(subOverlay).toBeVisible()
  await expect(subOverlay).toContainText("Tu m'as l'air embêté")

  // Bug #2: Clicking empty area in controls bar, time readout, or volume slider MUST NOT pause playback
  const controlsBar = modal.locator('.cinema-controls')
  await expect(controlsBar).toBeVisible()
  const barBox = await controlsBar.boundingBox()
  expect(barBox).not.toBeNull()
  await page.mouse.click(barBox.x + barBox.width * 0.52, barBox.y + barBox.height - 20)
  await modal.getByTestId('player-time-readout').click()
  const stillPlayingAfterControls = await page.evaluate(() => {
    const v = document.querySelector('video.video-element')
    return Boolean(v && !v.paused)
  })
  expect(stillPlayingAfterControls).toBe(true)

  // Clicking the video stage center DOES pause
  const stageBox = await modal.locator('.player-body').boundingBox()
  expect(stageBox).not.toBeNull()
  await page.mouse.click(stageBox.x + stageBox.width / 2, stageBox.y + stageBox.height * 0.35)
  await expect
    .poll(() => page.evaluate(() => document.querySelector('video.video-element')?.paused))
    .toBe(true)

  // Bug #1: When paused, subtitles sit cleanly ABOVE the progress bar track (zero overlap)
  await page.waitForTimeout(260)
  const subBox = await subOverlay.boundingBox()
  const timelineBox = await modal.getByTestId('player-timeline').boundingBox()
  expect(subBox).not.toBeNull()
  expect(timelineBox).not.toBeNull()
  expect(subBox.y + subBox.height).toBeLessThanOrEqual(timelineBox.y + 1)

  // Bug #4: Default VLC bold font styling
  const vlcStyle = await subOverlay.evaluate((el) => {
    const cs = getComputedStyle(el)
    return {
      fontFamily: cs.fontFamily,
      fontWeight: cs.fontWeight,
      fontSize: parseFloat(cs.fontSize),
    }
  })
  expect(vlcStyle.fontFamily).toContain('DejaVu Sans')
  expect(Number(vlcStyle.fontWeight)).toBeGreaterThanOrEqual(700)
  expect(vlcStyle.fontSize).toBeGreaterThanOrEqual(24)

  await maybeShot(page, 'desktop_paused_subtitles.png')

  // Tracks sheet shows MP4 • MOV_TEXT, VLC active, and - / 100% / + stepper
  await modal.getByTestId('player-tracks-btn').click()
  const sheet = modal.getByTestId('player-tracks-sheet')
  await expect(sheet).toBeVisible()
  await expect(sheet.getByTestId('subtitle-track-option-0')).toContainText('MP4 • MOV_TEXT')
  await expect(sheet.getByTestId('player-sub-font-vlc')).toHaveClass(/active/)
  await expect(sheet.getByTestId('player-sub-size-val')).toHaveText('100%')
  await sheet.getByTestId('player-sub-font-vlc').scrollIntoViewIfNeeded()

  // Increase size via + button -> computed font size grows proportionally
  await sheet.getByTestId('player-sub-size-inc').click()
  await sheet.getByTestId('player-sub-size-inc').click()
  await expect(sheet.getByTestId('player-sub-size-val')).toHaveText('120%')
  const largerFontPx = await subOverlay.evaluate((el) => parseFloat(getComputedStyle(el).fontSize))
  expect(largerFontPx).toBeGreaterThan(vlcStyle.fontSize + 2)

  // Reset back to 100%
  await sheet.getByTestId('player-sub-size-val').click()
  await expect(sheet.getByTestId('player-sub-size-val')).toHaveText('100%')
  await modal.locator('.tracks-sheet-close').click()

  // Detached Desktop PiP: opens separate floating PiP window, closes modal, leaves main app full-size & interactive!
  const pipBtn = modal.getByTestId('player-pip-btn')
  await expect(pipBtn).toBeVisible()
  await pipBtn.click()
  await expect(modal).toBeHidden()
  await expect(page.locator('.anikku-ep-item').first()).toBeVisible()
  const openedList = await page.evaluate(() => window.__pipOpened)
  expect(openedList).toHaveLength(1)
  expect(openedList[0].url).toContain('/pip-player?handoff=')

  await maybeShot(page, 'desktop_main_unshrunk_during_pip.png')

  // Open the real detached floating PiP window route at 480x270 in a second page
  const pipPage = await context.newPage()
  await pipPage.setViewportSize({ width: 480, height: 270 })
  await pipPage.addInitScript(() => {
    window.__pipRestoredPayload = null
    window.pywebview = {
      api: {
        restore_pip: async (payload) => {
          window.__pipRestoredPayload = payload
          return true
        },
        close_pip: async () => true,
      },
    }
  })
  await setupPlayerFixtures(pipPage, { isDesktop: true })
  await pipPage.goto(openedList[0].url)

  const pipShell = pipPage.getByTestId('desktop-pip-player')
  await expect(pipShell).toBeVisible()
  // No app sidebar or topbar inside the floating PiP window!
  await expect(pipPage.locator('.app-shell')).toHaveCount(0)

  await expect
    .poll(() =>
      pipPage.evaluate(() => {
        const v = document.querySelector('video.pip-video')
        return v ? v.readyState : 0
      }),
    )
    .toBeGreaterThanOrEqual(2)
  await pipPage.evaluate(() => {
    const v = document.querySelector('video.pip-video')
    if (v) {
      v.muted = true
      v.currentTime = 3.2
      v.pause()
    }
  })
  await pipPage.waitForTimeout(260)

  const pipSubOverlay = pipShell.getByTestId('player-subtitles-overlay')
  await expect(pipSubOverlay).toBeVisible()
  const pipFontPx = await pipSubOverlay.evaluate((el) => parseFloat(getComputedStyle(el).fontSize))
  expect(pipFontPx).toBeLessThanOrEqual(17)
  expect(pipFontPx).toBeGreaterThanOrEqual(13)
  const pipSubBox = await pipSubOverlay.boundingBox()
  const pipTimelineBox = await pipShell.getByTestId('player-timeline').boundingBox()
  expect(pipSubBox.y + pipSubBox.height).toBeLessThanOrEqual(pipTimelineBox.y + 1)

  await maybeShot(pipPage, 'desktop_detached_pip_window.png')

  // Clicking Restore in the floating PiP window sends restore sync via BroadcastChannel & reopens modal in main app!
  await pipShell.getByTestId('desktop-pip-restore-btn').click()
  const restoredPayload = await pipPage.evaluate(() => window.__pipRestoredPayload)
  expect(restoredPayload?.action).toBe('restore')
  await expect(modal).toBeVisible()
  await pipPage.close()
})

test('android native mode hides legacy player completely and displays non-blocking PiP return pill', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => {
    window.__nativeLaunches = []
    window.__nativeResumes = 0
    window.AnimeLabAndroid = {
      hasNativePlayer: () => true,
      openNativePlayer: (raw) => {
        window.__nativeLaunches.push(JSON.parse(raw))
        return JSON.stringify({ launched: true })
      },
      resumeNativePlayer: () => {
        window.__nativeResumes += 1
        return JSON.stringify({ resumed: true })
      },
      isNativePlayerActive: () => true,
      getPlatformInfo: () => JSON.stringify({ os: 'android', runtime: 'android', sdk: 34 }),
      getEngineState: () => JSON.stringify({ ready: true, fullyReady: true, error: null }),
    }
  })
  await setupPlayerFixtures(page, { isDesktop: false })

  // 1. Settings must NOT expose any legacy WebView player selector
  await page.goto('/app/settings?tab=player')
  await expect(page.getByTestId('android-player-mode-select')).toHaveCount(0)

  // 2. Playing an episode launches native Media3 directly (NEVER mounts legacy VideoPlayerModal!)
  await page.goto(
    '/app/anime?url=' + encodeURIComponent('https://demo.example/anime/sintel/') + '&source=local',
  )
  await page.locator('.anikku-ep-item').first().click()
  await expect.poll(() => page.evaluate(() => window.__nativeLaunches.length)).toBe(1)
  await expect(page.locator('.player-modal')).toHaveCount(0)

  const launchPayload = await page.evaluate(() => window.__nativeLaunches[0])
  expect(launchPayload.container).toBe('mp4')
  expect(launchPayload.audioTracks).toHaveLength(1)
  expect(launchPayload.subtitles).toHaveLength(2)
  // < 3 min video (10s) must launch with resumeSeconds === 0
  expect(launchPayload.resumeSeconds).toBe(0)

  // 3. Entering PiP reveals the non-blocking Return-to-video pill while the Anime page remains interactive!
  await page.evaluate(() => {
    window.dispatchEvent(
      new CustomEvent('animelab:native-playback-sync', {
        detail: { action: 'pip_enter', positionSeconds: 4, durationSeconds: 10 },
      }),
    )
  })
  const returnPill = page.getByTestId('android-pip-return-pill')
  await expect(returnPill).toBeVisible()
  await maybeShot(page, 'android_pip_return_pill.png')

  await returnPill.click()
  expect(await page.evaluate(() => window.__nativeResumes)).toBe(1)
  await expect(returnPill).toBeHidden()
})

test('mobile portrait player auto-scales subtitles, lifts them above controls, and avoids controls bar overflow', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await setupPlayerFixtures(page, { isDesktop: false })

  await page.goto(
    '/app/anime?url=' + encodeURIComponent('https://demo.example/anime/sintel/') + '&source=local',
  )
  await page.locator('.anikku-ep-item').first().click()

  const modal = page.locator('.player-modal')
  await expect(modal).toBeVisible()

  await expect
    .poll(() =>
      page.evaluate(() => {
        const v = document.querySelector('video.video-element')
        return v ? v.readyState : 0
      }),
    )
    .toBeGreaterThanOrEqual(2)

  await page.evaluate(async () => {
    const v = document.querySelector('video.video-element')
    if (v) {
      v.muted = true
      v.currentTime = 1.5
      await v.play()
      v.pause()
    }
  })

  const subOverlay = modal.getByTestId('player-subtitles-overlay')
  await expect(subOverlay).toBeVisible()
  await page.waitForTimeout(260)

  // Verify subtitles sit ABOVE the timeline track on mobile too
  const subBox = await subOverlay.boundingBox()
  const timelineBox = await modal.getByTestId('player-timeline').boundingBox()
  expect(subBox).not.toBeNull()
  expect(timelineBox).not.toBeNull()
  expect(subBox.y + subBox.height).toBeLessThanOrEqual(timelineBox.y + 1)

  // Verify compact mobile font proportions (~13-16px so 2 crisp lines never crowd center)
  const mobileFontPx = await subOverlay.evaluate((el) => parseFloat(getComputedStyle(el).fontSize))
  expect(mobileFontPx).toBeGreaterThanOrEqual(13)
  expect(mobileFontPx).toBeLessThanOrEqual(17)

  // Verify ZERO horizontal overflow on 390px and 360px phones
  for (const w of [390, 360]) {
    await page.setViewportSize({ width: w, height: 800 })
    await page.waitForTimeout(150)
    const overflow = await page.evaluate(() => {
      const row = document.querySelector('.controls-row')
      return {
        docOverflow: document.documentElement.scrollWidth - innerWidth,
        rowOverflow: row ? row.scrollWidth - row.clientWidth : 0,
      }
    })
    expect(overflow.docOverflow).toBeLessThanOrEqual(1)
    expect(overflow.rowOverflow).toBeLessThanOrEqual(1)
  }

  await page.setViewportSize({ width: 390, height: 844 })
  await page.waitForTimeout(200)
  await maybeShot(page, 'mobile_paused_subtitles.png')
})
