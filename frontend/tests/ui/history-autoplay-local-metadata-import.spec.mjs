import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

// 10s 320x180 VP8 WebM fixture (royalty-free, works in Playwright Chromium without ffmpeg)
const SAMPLE_WEBM_BYTES = Buffer.from(
  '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',
  'base64',
)

async function maybeShot(page, name) {
  const dir = process.env.ANIMELAB_CAPTURE_SCREENSHOTS_DIR
  if (!dir) return
  mkdirSync(dir, { recursive: true })
  await page.screenshot({ path: join(dir, name), fullPage: false })
}

test('clicking a history item opens AnimeDetailView in background and immediately launches video playback', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await mockApp(page, { taskList: [] })

  await page.route('**/api/history*', (route) =>
    route.fulfill({
      json: [
        {
          id: 'watch:77',
          animeUrl: 'local://fool-night-1234abcd',
          animeName: 'Fool Night - Saison 1',
          animeTitle: 'Fool Night - Saison 1',
          source: 'local',
          version: 'VOSTFR',
          downloadTaskId: 'local-ep2',
          episodeNumber: 2,
          episodeTitle: 'Épisode 2',
          lastPosition: 820,
          duration: 1420,
          updatedAt: new Date().toISOString(),
          status: 'watched',
          entryKind: 'watched',
        },
        {
          id: 'watch:78',
          animeUrl: 'https://demo.example/anime/frieren/',
          animeName: 'Frieren',
          animeTitle: 'Frieren',
          source: 'demo-source',
          version: 'VOSTFR',
          episodeNumber: 5,
          episodeTitle: 'Épisode 5',
          lastPosition: 120,
          duration: 1440,
          updatedAt: new Date(Date.now() - 60000).toISOString(),
          status: 'watched',
          entryKind: 'watched',
        },
      ],
    }),
  )

  await page.route('**/api/anime/detail*', (route) => {
    const url = route.request().url()
    if (url.includes('fool-night')) {
      return route.fulfill({
        json: {
          success: true,
          source: 'local',
          sourceName: 'Local',
          isFavorite: true,
          autoDownload: false,
          downloadedEpisodes: [1, 2],
          watchedEpisodes: [1],
          totalEpisodes: 2,
          downloadedCount: 2,
          watchedCount: 1,
          anime: {
            title: 'Fool Night',
            originalTitle: 'Fool Night - Saison 1',
            url: 'local://fool-night-1234abcd',
            imageUrl: '',
            source: 'local',
            synopsis:
              'Dans un monde plongé dans une nuit éternelle où les plantes ne poussent plus...',
            genres: ['Drama', 'Sci-Fi'],
            episodes: [
              {
                number: 1,
                title: 'Épisode 1',
                version: 'VOSTFR',
                playerUrl: '/api/media/stream/local-ep1',
                downloadTaskId: 'local-ep1',
                isDownloaded: true,
                isWatched: true,
              },
              {
                number: 2,
                title: 'Épisode 2',
                version: 'VOSTFR',
                playerUrl: '/api/media/stream/local-ep2',
                downloadTaskId: 'local-ep2',
                isDownloaded: true,
                isWatched: false,
              },
            ],
          },
        },
      })
    }
    return route.fulfill({
      json: {
        success: true,
        source: 'demo-source',
        sourceName: 'Demo',
        isFavorite: false,
        autoDownload: false,
        downloadedEpisodes: [],
        watchedEpisodes: [],
        totalEpisodes: 1,
        downloadedCount: 0,
        watchedCount: 0,
        anime: {
          title: 'Frieren',
          url: 'https://demo.example/anime/frieren/',
          imageUrl: '',
          source: 'demo-source',
          episodes: [
            {
              number: 5,
              title: 'Épisode 5',
              version: 'VOSTFR',
              playerUrl: 'https://demo.example/anime/frieren/ep-5/',
              isDownloaded: false,
              isWatched: false,
            },
          ],
        },
      },
    })
  })

  await page.route('**/api/playback/session', (route) =>
    route.fulfill({
      json: {
        sessionId: 'c'.repeat(32),
        source: 'local',
        animeUrl: 'local://fool-night-1234abcd',
        episodeNumber: 2,
        version: 'VOSTFR',
        positionSeconds: 0,
        durationSeconds: 10,
        selection: { quality: 'HD', server: 'auto', subtitle: null, audio: null },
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
        taskId: 'local-ep2',
        container: 'webm',
        streamUrl: '/api/media/stream/local-ep2',
        title: 'Fool Night - Épisode 2',
        serverType: 'Disque dur (Local)',
        selectedQuality: 'Original (Local)',
        qualities: {},
        audioTracks: [],
        subtitles: [],
      },
    }),
  )

  await page.route(/\/api\/media\/stream\/local-ep2/, (route) =>
    route.fulfill({
      status: 200,
      contentType: 'video/webm',
      body: SAMPLE_WEBM_BYTES,
    }),
  )

  await page.goto('/app/history')
  await expect(page.locator('.history-row').first()).toContainText('Fool Night - Saison 1')

  // Click the history item -> navigates to /anime in background AND opens player modal immediately!
  await page.locator('.history-row-link').first().click()
  await expect(page).toHaveURL(/\/app\/anime\?/)
  const modal = page.locator('.player-modal')
  await expect(modal).toBeVisible()
  await expect(modal.locator('.anime-title')).toContainText('Fool Night')
  await expect(modal.locator('.episode-title')).toContainText('2')

  // Detail page is rendered right behind the modal
  await expect(page.locator('.anikku-main-title')).toContainText('Fool Night')
  // Query autoplay params are cleaned so refresh won't auto-replay
  await expect(page).not.toHaveURL(/autoplayEpisode=/)

  await maybeShot(page, 'history_autoplay_over_detail.png')

  // Closing the player leaves the user cleanly on the anime detail page
  await modal.locator('.player-close-btn').click()
  await expect(modal).toBeHidden()
  await expect(page.locator('.anikku-main-title')).toContainText('Fool Night')
})

test('library displays generic illustrated covers, overflow import button opens OS picker & local detail supports manual identify', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.addInitScript(() => {
    window.__pickedFolderCalled = 0
    window.pywebview = {
      api: {
        choose_local_folder: async () => {
          window.__pickedFolderCalled += 1
          return '/home/user/Videos/Anime'
        },
      },
    }
  })

  await mockApp(page, {
    theme: 'light',
    taskList: [],
  })

  await page.route('**/api/favorites*', (route) =>
    route.fulfill({
      json: [
        {
          id: 1,
          url: 'local://berserk-1111aaaa',
          title: 'Bersek',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
        {
          id: 2,
          url: 'local://grand-blue-2222bbbb',
          title: 'Grand Blue',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
        {
          id: 3,
          url: 'local://fate-zero-3333cccc',
          title: 'Fate Zero',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
      ],
    }),
  )

  const addedFolders = []
  await page.route('**/api/system/local-folders', (route) => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON()
      addedFolders.push(body.path)
      return route.fulfill({
        json: {
          success: true,
          enrichmentStarted: true,
          folder: { id: 'f1', path: body.path, label: 'Anime', seriesCount: 3, episodeCount: 36 },
          scan: { seriesCount: 3, episodeCount: 36 },
        },
      })
    }
    return route.fulfill({
      json: { success: true, editable: true, folders: [] },
    })
  })

  await page.route('**/api/system/local-folders/enrich*', (route) =>
    route.fulfill({
      json: {
        success: true,
        started: false,
        running: false,
        processed: 0,
        total: 0,
        matched: 0,
        unmatched: 0,
        offline: false,
        status: {
          running: false,
          processed: 0,
          total: 0,
          matched: 0,
          unmatched: 0,
          offline: false,
        },
      },
    }),
  )

  await page.goto('/app/library')

  // Feature 2: Generic illustrated covers render instead of blank grey film boxes
  await expect(page.getByTestId('generic-cover-artwork')).toHaveCount(3)

  // Feature 3: Open the 3-dots overflow menu and verify "Importer un dossier local"
  await page.getByTestId('library-overflow-btn').click()
  const importBtn = page.getByTestId('library-import-folder-btn')
  await expect(importBtn).toBeVisible()
  await expect(importBtn).toContainText('Importer un dossier local')

  await maybeShot(page, 'library_overflow_and_generic_covers.png')

  // Clicking it invokes the OS native folder explorer and registers the folder
  await importBtn.click()
  await expect.poll(() => page.evaluate(() => window.__pickedFolderCalled)).toBe(1)
  await expect.poll(() => addedFolders.length).toBe(1)
  expect(addedFolders[0]).toBe('/home/user/Videos/Anime')

  // Feature 2 manual identify flow on local detail page
  await page.route('**/api/anime/detail*', (route) =>
    route.fulfill({
      json: {
        success: true,
        source: 'local',
        sourceName: 'Local',
        isFavorite: true,
        autoDownload: false,
        downloadedEpisodes: [1],
        watchedEpisodes: [],
        totalEpisodes: 1,
        downloadedCount: 1,
        watchedCount: 0,
        anime: {
          title: 'Bersek',
          originalTitle: 'Bersek',
          url: 'local://berserk-1111aaaa',
          imageUrl: '',
          source: 'local',
          synopsis: '',
          genres: [],
          metadataStatus: 'pending',
          episodes: [
            {
              number: 1,
              title: 'Episode 1',
              version: 'VOSTFR',
              playerUrl: '/api/media/stream/local-b1',
              downloadTaskId: 'local-b1',
              isDownloaded: true,
              isWatched: false,
            },
          ],
        },
      },
    }),
  )

  await page.route('**/api/system/local-metadata/search*', (route) =>
    route.fulfill({
      json: {
        success: true,
        results: [
          {
            provider: 'anilist',
            providerId: '33',
            title: 'Berserk',
            year: 1997,
            score: 8.4,
            genres: ['Action', 'Adventure', 'Dark Fantasy'],
            synopsis: 'Guts, un mercenaire solitaire, rejoint la Troupe du Faucon...',
            coverUrl: '',
          },
        ],
      },
    }),
  )

  await page.route('**/api/system/local-metadata', (route) =>
    route.fulfill({
      json: {
        success: true,
        metadata: { canonicalTitle: 'Berserk', matchStatus: 'manual' },
        detail: {
          success: true,
          source: 'local',
          sourceName: 'Local',
          isFavorite: true,
          autoDownload: false,
          downloadedEpisodes: [1],
          watchedEpisodes: [],
          totalEpisodes: 1,
          downloadedCount: 1,
          watchedCount: 0,
          anime: {
            title: 'Berserk',
            originalTitle: 'Bersek',
            url: 'local://berserk-1111aaaa',
            imageUrl: '',
            source: 'local',
            synopsis: 'Guts, un mercenaire solitaire, rejoint la Troupe du Faucon...',
            genres: ['Action', 'Adventure', 'Dark Fantasy'],
            metadataStatus: 'manual',
            episodes: [
              {
                number: 1,
                title: 'Episode 1',
                version: 'VOSTFR',
                playerUrl: '/api/media/stream/local-b1',
                downloadTaskId: 'local-b1',
                isDownloaded: true,
                isWatched: false,
              },
            ],
          },
        },
      },
    }),
  )

  await page.goto(
    '/app/anime?url=' + encodeURIComponent('local://berserk-1111aaaa') + '&source=local',
  )
  await expect(page.getByTestId('detail-identify-local-btn')).toBeVisible()
  await page.getByTestId('detail-identify-local-btn').click()

  const metaModal = page.getByTestId('local-metadata-modal')
  await expect(metaModal).toBeVisible()
  await expect(metaModal.getByTestId('local-meta-candidate-0')).toContainText('Berserk')

  await maybeShot(page, 'detail_local_identify_modal.png')

  await metaModal.getByTestId('local-meta-candidate-0').click()
  await expect(metaModal).toBeHidden()
  await expect(page.locator('.anikku-main-title')).toHaveText('Berserk')
  await expect(page.locator('.anikku-synopsis-text')).toContainText('Troupe du Faucon')
})
