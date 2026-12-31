import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

async function maybeShot(page, name) {
  const dir = process.env.ANIMELAB_CAPTURE_SCREENSHOTS_DIR
  if (!dir) return
  mkdirSync(dir, { recursive: true })
  await page.screenshot({ path: join(dir, name), fullPage: false })
}

// 1x1 tiny PNG for reliable offline episode still preview in Playwright
const TINY_STILL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAABAAAAAJCAYAAAA7KqwyAAAAGXRFWHRTb2Z0d2FyZQBBZG9iZSBJbWFnZVJlYWR5ccllPAAAACdJREFUeNpi/P//PwMDFGBgYGBgZGBg+A8EjEQpGoVRMApGwYgCAAIMAK53Aw/m046bAAAAAElFTkSuQmCC',
  'base64',
)

test('progressively enriches episodes (titles, summaries, 16:9 stills, duration) on remote sources and supports long summary expansion & universal identify', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 860 })
  await mockApp(page, { theme: 'light', taskList: [] })

  await page.route('**/api/media/image-proxy*', (route) =>
    route.fulfill({ status: 200, contentType: 'image/png', body: TINY_STILL_PNG }),
  )

  const longSummary =
    "Tatsumi quitte son village natal en compagnie de ses deux amis d'enfance pour tenter sa chance dans la capitale impériale et sauver sa communauté de la pauvreté. À son arrivée, il découvre la corruption profonde qui ronge l'Empire et croise la route des assassins du Night Raid."

  await page.route('**/api/anime/detail*', (route) =>
    route.fulfill({
      json: {
        success: true,
        source: 'seanime:demo',
        sourceName: 'Seanime Demo',
        isFavorite: true,
        autoDownload: false,
        downloadedEpisodes: [1],
        watchedEpisodes: [],
        totalEpisodes: 2,
        downloadedCount: 1,
        watchedCount: 0,
        metadataEnrichmentStatus: 'pending',
        metadataLocale: 'fr',
        metadataAntiSpoiler: false,
        anime: {
          title: 'Akame ga Kill!',
          url: 'https://demo.example/anime/akame-ga-kill/',
          imageUrl: '',
          source: 'seanime:demo',
          synopsis: '',
          genres: [],
          episodes: [
            { number: 1, title: 'Episode 1', version: 'VOSTFR', isDownloaded: true },
            { number: 2, title: 'Episode 2', version: 'VOSTFR', isDownloaded: false },
          ],
        },
      },
    }),
  )

  const enrichCalls = []
  await page.route('**/api/anime/metadata/enrich*', (route) => {
    enrichCalls.push(route.request().url())
    return route.fulfill({
      json: {
        success: true,
        status: 'ready',
        locale: 'fr',
        provider: 'anizip',
        canonicalKey: 'anilist:20613',
        antiSpoiler: false,
        series: {
          synopsis:
            "Dans un empire corrompu, un jeune épéiste rejoint un groupe d'assassins rebelles appelé Night Raid.",
          genres: ['Action', 'Fantasy'],
          year: 2014,
        },
        episodes: {
          relative: {
            1: {
              episodeNumber: 1,
              title: 'Mort aux ténèbres',
              synopsis: longSummary,
              thumbnailUrl: 'https://artworks.thetvdb.com/banners/akame-ep1.jpg',
              releaseDate: '2014-07-07',
              duration: 25,
            },
            2: {
              episodeNumber: 2,
              title: 'Mort au pouvoir',
              synopsis: 'Tatsumi est conduit au repaire secret du Night Raid par Leone.',
              thumbnailUrl: 'https://artworks.thetvdb.com/banners/akame-ep2.jpg',
              releaseDate: '2014-07-14',
              duration: 24,
            },
          },
          absolute: {},
        },
      },
    })
  })

  await page.route('**/api/anime/metadata/search*', (route) =>
    route.fulfill({
      json: {
        success: true,
        results: [
          {
            provider: 'anilist',
            providerId: '20613',
            title: 'Akame ga Kill!',
            year: 2014,
            score: 7.2,
            genres: ['Action', 'Fantasy'],
            synopsis: 'Night Raid fights corruption.',
            coverUrl: 'https://s4.anilist.co/akame.jpg',
          },
        ],
      },
    }),
  )

  await page.route('**/api/anime/metadata/override*', (route) =>
    route.fulfill({
      json: {
        success: true,
        status: 'ready',
        locale: 'fr',
        provider: 'anilist',
        series: { synopsis: 'Updated manually via Identify modal.' },
        episodes: {
          relative: {
            1: {
              episodeNumber: 1,
              title: 'Kill the Darkness (Manual)',
              synopsis: 'Updated episode 1 summary.',
              duration: 25,
            },
          },
          absolute: {},
        },
      },
    }),
  )

  await page.goto(
    '/app/anime?url=' +
      encodeURIComponent('https://demo.example/anime/akame-ga-kill/') +
      '&source=seanime:demo',
  )

  // Non-blocking enrichment populates titles, summaries right below episode titles, duration & dates
  await expect(page.locator('.anikku-ep-title').first()).toContainText('Mort aux ténèbres')
  await expect(page.locator('[data-testid="ep-synopsis-text"]').first()).toContainText(
    'Tatsumi quitte son village natal',
  )
  await expect(page.locator('.anikku-ep-duration').first()).toContainText('25 min')
  await expect(page.locator('.anikku-ep-date').first()).toContainText('2014-07-07')
  expect(enrichCalls.length).toBe(1)

  await page.locator('.anikku-episode-list').scrollIntoViewIfNeeded()
  await maybeShot(page, 'episode_metadata_enriched_remote.png')

  // Clicking "Read more" / "Lire plus" expands summary WITHOUT opening the video player
  const expandBtn = page.locator('[data-testid="ep-synopsis-toggle"]').first()
  await expect(expandBtn).toBeVisible()
  await expandBtn.click()
  await expect(page.locator('[data-testid="ep-synopsis-text"]').first()).toHaveClass(/expanded/)
  await expect(page.locator('.player-modal')).toHaveCount(0)

  // Universal "Identify / Edit metadata" is accessible in overflow ⋮ menu even on remote sources!
  await page.locator('[data-testid="detail-overflow-btn"]').click()
  await expect(page.locator('[data-testid="detail-overflow-identify-btn"]')).toBeVisible()
  await page.locator('[data-testid="detail-overflow-identify-btn"]').click()
  await expect(page.locator('[data-testid="local-metadata-modal"]')).toBeVisible()
  await expect(page.locator('[data-testid="local-meta-candidate-0"]')).toContainText(
    'Akame ga Kill!',
  )
  await maybeShot(page, 'remote_identify_modal.png')

  await page.locator('[data-testid="local-meta-candidate-0"]').click()
  await expect(page.locator('.anikku-ep-title').first()).toContainText('Kill the Darkness (Manual)')
})

test('anti-spoiler mode blurs unwatched episode summaries until revealed and Settings exposes Metadata & TMDB controls', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 860 })
  await mockApp(page, { theme: 'light', taskList: [] })

  await page.route('**/api/media/image-proxy*', (route) =>
    route.fulfill({ status: 200, contentType: 'image/png', body: TINY_STILL_PNG }),
  )

  await page.route('**/api/anime/detail*', (route) =>
    route.fulfill({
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
        metadataEnrichmentStatus: 'ready',
        metadataLocale: 'fr',
        metadataAntiSpoiler: true,
        anime: {
          title: 'Steins;Gate',
          url: 'local://steins-gate-1111',
          imageUrl: '',
          source: 'local',
          synopsis: 'Rintaro Okabe découvre le voyage temporel.',
          genres: ['Sci-Fi'],
          episodes: [
            {
              number: 1,
              title: 'Turning Point',
              synopsis: 'Okabe assiste à une conférence à Akihabara.',
              thumbnailUrl: 'https://artworks.thetvdb.com/banners/sg1.jpg',
              releaseDate: '2011-04-06',
              duration: 24,
              isDownloaded: true,
              isWatched: true,
            },
            {
              number: 2,
              title: 'Time Travel Paranoia',
              synopsis: 'Révélation majeure sur Kurisu Makise et le PhoneWave.',
              thumbnailUrl: 'https://artworks.thetvdb.com/banners/sg2.jpg',
              releaseDate: '2011-04-13',
              duration: 24,
              isDownloaded: true,
              isWatched: false,
            },
          ],
        },
      },
    }),
  )

  await page.goto(
    '/app/anime?url=' + encodeURIComponent('local://steins-gate-1111') + '&source=local',
  )

  // Episode 1 (watched) shows clear synopsis; Episode 2 (unwatched) is guarded by anti-spoiler
  await expect(page.locator('[data-testid="ep-synopsis-text"]')).toHaveCount(1)
  await expect(page.locator('[data-testid="ep-spoiler-guard"]')).toHaveCount(1)
  await page.locator('.anikku-episode-list').scrollIntoViewIfNeeded()
  await maybeShot(page, 'episode_antispoiler_guard.png')

  // Clicking reveal pill reveals Episode 2's summary without opening video player
  await page.locator('[data-testid="ep-reveal-spoiler-btn"]').click()
  await expect(page.locator('[data-testid="ep-spoiler-guard"]')).toHaveCount(0)
  await expect(page.locator('[data-testid="ep-synopsis-text"]')).toHaveCount(2)
  await expect(page.locator('.player-modal')).toHaveCount(0)

  // Verify Settings Metadata & TMDB configuration card
  let savedSettings = {
    success: true,
    enabled: true,
    hasTmdbApiKey: false,
    tmdbKeyPreview: '',
    tmdbFromEnv: false,
    preferredLanguage: 'auto',
    antiSpoiler: false,
  }
  await page.route('**/api/system/metadata-settings', (route) => {
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON()
      if (typeof body.enabled === 'boolean') savedSettings.enabled = body.enabled
      if (typeof body.antiSpoiler === 'boolean') savedSettings.antiSpoiler = body.antiSpoiler
      if (typeof body.preferredLanguage === 'string') {
        savedSettings.preferredLanguage = body.preferredLanguage
      }
      if (typeof body.tmdbApiKey === 'string') {
        savedSettings.hasTmdbApiKey = Boolean(body.tmdbApiKey)
        savedSettings.tmdbKeyPreview = body.tmdbApiKey ? '••••' + body.tmdbApiKey.slice(-4) : ''
      }
    }
    return route.fulfill({ json: savedSettings })
  })

  await page.goto('/app/settings?tab=general')
  const card = page.locator('[data-testid="metadata-settings-card"]')
  await expect(card).toBeVisible()
  await card.scrollIntoViewIfNeeded()

  // Save a TMDB key and toggle anti-spoiler
  await page.locator('[data-testid="metadata-tmdb-key-input"]').fill('tmdb_demo_key_4321')
  await page.locator('[data-testid="metadata-tmdb-save-btn"]').click()
  await expect(page.locator('[data-testid="metadata-tmdb-status"]')).toContainText('4321')
  await page.locator('label[for="metadata-antispoiler-toggle"]').click()
  await expect(page.locator('[data-testid="metadata-antispoiler-toggle"]')).toBeChecked()
  await card.scrollIntoViewIfNeeded()
  await maybeShot(page, 'settings_metadata_card.png')
})
