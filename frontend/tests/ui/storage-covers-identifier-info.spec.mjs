import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

// 10s 320x180 16:9 VP8 WebM fixture (royalty-free)
const SAMPLE_VIDEO_BYTES = Buffer.from(
  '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',
  'base64',
)

// Vivid 40x60 3-band poster PNG (coral / amber / teal) for crisp custom cover preview
const CUSTOM_PNG_BYTES = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAACgAAAA8CAIAAACb22+3AAAARklEQVR42u3NIREAIBAAsPcIGhCHOEji0IsgeGK8+N3NL+4cKUIsFovFYrG4UPxOSyEWi8VisVhcKe57pRCLxWKxWCwuFH/uXeRmaGZNMwAAAABJRU5ErkJggg==',
  'base64',
)

// Clean inline SVG poster for identifier & custom cover verification
const IDENTIFIED_POSTER_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="480" viewBox="0 0 320 480">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#1e3a8a"/>
      <stop offset="100%" stop-color="#0f766e"/>
    </linearGradient>
  </defs>
  <rect width="320" height="480" fill="url(#bg)"/>
  <circle cx="160" cy="180" r="76" fill="rgba(255,255,255,0.16)"/>
  <text x="160" y="340" text-anchor="middle" fill="#ffffff" font-family="sans-serif" font-size="24" font-weight="700">STARLIGHT SAGA</text>
  <text x="160" y="376" text-anchor="middle" fill="#bfdbfe" font-family="sans-serif" font-size="14">IDENTIFIED COVER</text>
</svg>`

const CUSTOM_COVER_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="480" viewBox="0 0 320 480">
  <defs>
    <linearGradient id="cbg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#7c2d12"/>
      <stop offset="100%" stop-color="#c2410c"/>
    </linearGradient>
  </defs>
  <rect width="320" height="480" fill="url(#cbg)"/>
  <text x="160" y="240" text-anchor="middle" fill="#fff7ed" font-family="sans-serif" font-size="22" font-weight="700">CUSTOM COVER</text>
</svg>`

async function maybeShot(page, name) {
  const dir = process.env.ANIMELAB_CAPTURE_SCREENSHOTS_DIR
  if (!dir) return
  mkdirSync(dir, { recursive: true })
  await page.screenshot({ path: join(dir, name), fullPage: false })
}

test('custom cover upload/reset on detail & library multi-select, instant identifier auto-close, and discreet player media info on desktop & mobile', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.addInitScript(() => {
    localStorage.setItem('animan_lang', 'fr')
  })

  const localUrl = 'local://series/starlight-local-1'
  const remoteUrl = 'https://catalog.example/anime/ocean-song/'
  let currentCover = ''
  let hasCustomCover = false
  let currentTitle = 'Starlight Raw Folder'
  let currentSynopsis = ''

  await mockApp(page, {
    theme: 'light',
    taskList: [],
    favorites: [
      {
        url: localUrl,
        title: currentTitle,
        imageUrl: '',
        source: 'local',
        autoDownload: false,
        hasCustomCover: false,
      },
      {
        url: remoteUrl,
        title: 'Ocean Song',
        imageUrl: '/api/media/test-identified-poster',
        source: 'demo',
        autoDownload: false,
        hasCustomCover: false,
      },
    ],
  })

  await page.route('**/api/media/test-identified-poster', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'image/svg+xml',
      body: IDENTIFIED_POSTER_SVG,
    }),
  )

  await page.route('**/api/media/custom-cover/**', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'image/svg+xml',
      body: CUSTOM_COVER_SVG,
    }),
  )

  await page.route('**/api/favorites', (route) => {
    if (route.request().method() === 'GET') {
      return route.fulfill({
        json: [
          {
            url: localUrl,
            title: currentTitle,
            imageUrl: currentCover,
            source: 'local',
            autoDownload: false,
            hasCustomCover,
          },
          {
            url: remoteUrl,
            title: 'Ocean Song',
            imageUrl: '/api/media/test-identified-poster',
            source: 'demo',
            autoDownload: false,
            hasCustomCover: false,
          },
        ],
      })
    }
    return route.continue()
  })

  await page.route('**/api/favorites/cover*', (route) => {
    const method = route.request().method()
    if (method === 'POST') {
      currentCover = '/api/media/custom-cover/abcdef1234567890?v=1'
      hasCustomCover = true
      return route.fulfill({
        json: {
          success: true,
          coverUrl: currentCover,
          hasCustomCover: true,
        },
      })
    }
    if (method === 'DELETE') {
      currentCover = '/api/media/test-identified-poster'
      hasCustomCover = false
      return route.fulfill({
        json: {
          success: true,
          coverUrl: currentCover,
          hasCustomCover: false,
        },
      })
    }
    return route.continue()
  })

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
          title: currentTitle,
          originalTitle: 'Starlight Raw Folder',
          url: localUrl,
          imageUrl: currentCover,
          hasCustomCover,
          synopsis: currentSynopsis,
          source: 'local',
          version: 'VOSTFR',
          genres: ['Sci-Fi'],
          episodes: [
            {
              number: 1,
              title: 'Episode 1',
              version: 'VOSTFR',
              playerUrl: localUrl,
              downloadPageUrl: localUrl,
              isDownloaded: true,
              isWatched: false,
              downloadTaskId: 'local-ep-1',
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
            providerId: '99100',
            title: 'Starlight Saga',
            synopsis:
              'Un voyage interstellaire épique où un équipage découvre des archives oubliées aux confins de la galaxie.',
            coverUrl: '/api/media/test-identified-poster',
            bannerUrl: '',
            genres: ['Sci-Fi', 'Aventure'],
            year: 2026,
            score: 8.7,
          },
        ],
      },
    }),
  )

  await page.route('**/api/system/local-metadata', (route) => {
    if (route.request().method() === 'PUT') {
      currentTitle = 'Starlight Saga'
      currentCover = '/api/media/test-identified-poster'
      currentSynopsis =
        'Un voyage interstellaire épique où un équipage découvre des archives oubliées aux confins de la galaxie.'
      return route.fulfill({
        json: {
          success: true,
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
              title: currentTitle,
              originalTitle: 'Starlight Raw Folder',
              url: localUrl,
              imageUrl: currentCover,
              hasCustomCover: false,
              synopsis: currentSynopsis,
              source: 'local',
              version: 'VOSTFR',
              genres: ['Sci-Fi', 'Aventure'],
              releaseDate: '2026',
              score: 8.7,
              episodes: [
                {
                  number: 1,
                  title: 'Episode 1',
                  version: 'VOSTFR',
                  playerUrl: localUrl,
                  downloadPageUrl: localUrl,
                  isDownloaded: true,
                  isWatched: false,
                  downloadTaskId: 'local-ep-1',
                },
              ],
            },
          },
        },
      })
    }
    return route.continue()
  })

  // Deliberately delay universal episode-summary override to prove modal closes & updates INSTANTLY without waiting
  await page.route('**/api/anime/metadata/override', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 6000))
    await route.fulfill({
      json: {
        success: true,
        status: 'ready',
        provider: 'anilist',
        series: {
          title: 'Starlight Saga',
          synopsis: currentSynopsis,
          coverUrl: '/api/media/test-identified-poster',
        },
        episodes: { relative: {}, absolute: {} },
      },
    })
  })

  await page.route('**/api/playback/session', (route) =>
    route.fulfill({
      json: {
        sessionId: 'f'.repeat(32),
        source: 'local',
        animeUrl: localUrl,
        episodeNumber: 1,
        version: 'VOSTFR',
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
        taskId: 'local-ep-1',
        container: 'mkv',
        streamUrl: '/api/media/stream/local-ep-1',
        title: 'Starlight Saga - Épisode 1',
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
            src: '/api/media/stream/local-ep-1?audioTrack=0',
          },
        ],
        subtitles: [],
      },
    }),
  )

  await page.route('**/api/media/info/local-ep-1', (route) =>
    route.fulfill({
      json: {
        taskId: 'local-ep-1',
        fileName: 'Starlight Saga - Episode 01 [VOSTFR].mkv',
        location: '/home/user/Videos/Anime/Starlight Saga/Starlight Saga - Episode 01 [VOSTFR].mkv',
        sizeBytes: 428_496_729,
        createdAt: '2027-01-02T09:15:00Z',
        modifiedAt: '2027-01-02T09:15:00Z',
        container: 'MKV',
        durationSeconds: 1452,
        width: 1920,
        height: 1080,
        resolution: '1920×1080',
        fps: 23.98,
        videoCodec: 'H.264 (AVC)',
        audioCodec: 'AAC',
        audioChannels: 2,
        audioTracksCount: 2,
        subtitlesCount: 1,
      },
    }),
  )

  await page.route('**/api/media/stream/local-ep-1*', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'video/webm',
      headers: {
        'Accept-Ranges': 'bytes',
        'Content-Length': String(SAMPLE_VIDEO_BYTES.length),
      },
      body: SAMPLE_VIDEO_BYTES,
    }),
  )

  // -------------------------------------------------------------------------
  // 1. Instant "Identifier" update & immediate modal auto-close (Desktop Light)
  // -------------------------------------------------------------------------
  await page.goto('/app/anime?url=' + encodeURIComponent(localUrl) + '&source=local')
  await expect(page.locator('.anikku-main-title')).toHaveText('Starlight Raw Folder')

  await page.getByTestId('detail-overflow-btn').click()
  await page.getByTestId('detail-overflow-identify-btn').click()
  await expect(page.getByTestId('local-metadata-modal')).toBeVisible()
  await expect(page.getByTestId('local-meta-candidate-0')).toBeVisible()

  const t0 = Date.now()
  await page.getByTestId('local-meta-candidate-0').click()
  // Modal MUST close immediately (way before the 6s override delay!)
  await expect(page.getByTestId('local-metadata-modal')).toBeHidden({ timeout: 2500 })
  expect(Date.now() - t0).toBeLessThan(3000)

  // Title, cover, and synopsis MUST be visibly updated instantaneously
  await expect(page.locator('.anikku-main-title')).toHaveText('Starlight Saga')
  await expect(page.locator('img.anikku-cover')).toHaveAttribute('src', /test-identified-poster/)
  await expect(page.locator('.anikku-synopsis-text')).toContainText('voyage interstellaire')
  await maybeShot(page, '01-identifier-instant-updated-detail-light.png')

  // -------------------------------------------------------------------------
  // 2. Custom Cover upload & reset on Detail view (Desktop Light)
  // -------------------------------------------------------------------------
  await page.getByTestId('detail-edit-cover-btn').click()
  const coverModal = page.getByTestId('custom-cover-modal')
  await expect(coverModal).toBeVisible()

  await page.getByTestId('custom-cover-file-input').setInputFiles({
    name: 'my-poster.png',
    mimeType: 'image/png',
    buffer: CUSTOM_PNG_BYTES,
  })
  await expect(page.getByTestId('custom-cover-save-btn')).toBeEnabled()
  await maybeShot(page, '02-custom-cover-modal-desktop-light.png')

  await page.getByTestId('custom-cover-save-btn').click()
  await expect(coverModal).toBeHidden()
  await expect(page.locator('img.anikku-cover')).toHaveAttribute(
    'src',
    /\/api\/media\/custom-cover\/abcdef1234567890/,
  )
  await maybeShot(page, '03-detail-custom-cover-applied-light.png')

  // Reopen & verify Reset button restores original cover
  await page.getByTestId('detail-overflow-btn').click()
  await page.getByTestId('detail-overflow-cover-btn').click()
  await expect(page.getByTestId('custom-cover-reset-btn')).toBeVisible()
  await page.getByTestId('custom-cover-reset-btn').click()
  await expect(coverModal).toBeHidden()
  await expect(page.locator('img.anikku-cover')).toHaveAttribute('src', /test-identified-poster/)

  // -------------------------------------------------------------------------
  // 3. Discreet Media "Infos" popover in PC VideoPlayerModal (Desktop Dark)
  // -------------------------------------------------------------------------
  await page.evaluate(() => {
    document.documentElement.setAttribute('data-theme', 'dark')
    localStorage.setItem('animan_theme', 'dark')
    localStorage.setItem('animelab_theme', 'dark')
  })
  await page.locator('.anikku-ep-item').first().click()
  await expect(page.locator('.player-modal')).toBeVisible()

  const infoBtn = page.getByTestId('player-info-btn')
  await expect(infoBtn).toBeVisible()
  await infoBtn.click()

  const infoPanel = page.getByTestId('player-info-panel')
  await expect(infoPanel).toBeVisible()
  await expect(page.getByTestId('player-info-name')).toContainText(
    'Starlight Saga - Episode 01 [VOSTFR].mkv',
  )
  await expect(page.getByTestId('player-info-location')).toContainText(
    '/home/user/Videos/Anime/Starlight Saga/',
  )
  await expect(page.getByTestId('player-info-resolution')).toContainText('1920×1080')
  await expect(page.getByTestId('player-info-size')).toContainText('Mo')
  await expect(page.getByTestId('player-info-duration')).toContainText('24:12')
  await expect(page.getByTestId('player-info-codecs')).toContainText('H.264 (AVC)')
  await expect(page.getByTestId('player-info-codecs')).toContainText('AAC')
  await maybeShot(page, '04-player-media-info-desktop-dark.png')

  // Escape closes ONLY the info panel, leaving the player open
  await page.keyboard.press('Escape')
  await expect(infoPanel).toBeHidden()
  await expect(page.locator('.player-modal')).toBeVisible()

  // -------------------------------------------------------------------------
  // 4. Mobile 390x844 Dark: Player Media Info + Library multi-select Cover menu
  // -------------------------------------------------------------------------
  await page.setViewportSize({ width: 390, height: 844 })
  await infoBtn.click()
  await expect(infoPanel).toBeVisible()
  await maybeShot(page, '05-player-media-info-mobile-dark.png')
  await page.keyboard.press('Escape')
  await expect(infoPanel).toBeHidden()
  await page.locator('.player-close-btn').click()
  await expect(page.locator('.player-modal')).toBeHidden()

  // Library multi-select (1 item selected) -> ⋮ menu exposes "Modifier la couverture"
  await page.goto('/app/library')
  const firstCard = page.locator('.lib-card').first()
  await expect(firstCard).toBeVisible()

  // Hold 0.55s to enter Anikku multi-select mode
  const box = await firstCard.boundingBox()
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down()
  await page.waitForTimeout(600)
  await page.mouse.up()

  await expect(page.getByTestId('library-selection-bar')).toBeVisible()
  await page.getByTestId('library-bulk-more-btn').click()
  const editCoverMenuBtn = page.getByTestId('library-bulk-edit-cover-btn')
  await expect(editCoverMenuBtn).toBeVisible()
  await maybeShot(page, '06-library-multiselect-cover-mobile-dark.png')

  await editCoverMenuBtn.click()
  await expect(coverModal).toBeVisible()
  await maybeShot(page, '07-custom-cover-modal-mobile-dark.png')
})
