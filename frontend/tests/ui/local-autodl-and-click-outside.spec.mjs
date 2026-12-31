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

test('hides Auto-DL controls on locally imported series while preserving them on remote favorites', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await mockApp(page, { theme: 'light', taskList: [] })

  await page.route('**/api/favorites*', (route) =>
    route.fulfill({
      json: [
        {
          id: 1,
          url: 'local://orb-1111aaaa',
          title: 'Orb: On the Movements of the Earth',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
        {
          id: 2,
          url: 'https://demo.example/anime/frieren/',
          title: 'Frieren',
          imageUrl: '',
          source: 'demo-source',
          autoDownload: false,
        },
      ],
    }),
  )

  await page.route('**/api/system/local-folders*', (route) =>
    route.fulfill({
      json: {
        success: true,
        editable: true,
        folders: [],
        started: false,
        running: false,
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

  await page.route('**/api/anime/detail*', (route) => {
    const reqUrl = route.request().url()
    if (reqUrl.includes('local%3A%2F%2Forb') || reqUrl.includes('local://orb')) {
      return route.fulfill({
        json: {
          success: true,
          source: 'local',
          sourceName: 'Local',
          isFavorite: true,
          autoDownload: false,
          downloadedEpisodes: [1, 2],
          watchedEpisodes: [],
          totalEpisodes: 2,
          downloadedCount: 2,
          watchedCount: 0,
          anime: {
            title: 'Orb: On the Movements of the Earth',
            originalTitle: 'Orb Du mouvement de la Terre - Saison 1',
            url: 'local://orb-1111aaaa',
            imageUrl: '',
            source: 'local',
            synopsis: '15th-century Poland.',
            genres: ['Drama', 'Historical'],
            episodes: [
              { number: 1, title: 'Épisode 1', version: 'VOSTFR', isDownloaded: true },
              { number: 2, title: 'Épisode 2', version: 'VOSTFR', isDownloaded: true },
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
        isFavorite: true,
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
          episodes: [{ number: 1, title: 'Épisode 1', version: 'VOSTFR', isDownloaded: false }],
        },
      },
    })
  })

  // 1) Library Comfortable Grid mode: local card hides Auto-DL switch, remote card shows it
  await page.addInitScript(() => {
    window.localStorage.setItem('animelab_lib_display_mode', 'comfortable')
  })
  await page.goto('/app/library')

  const localCard = page.locator('.lib-card', { hasText: 'Orb: On the Movements of the Earth' })
  const remoteCard = page.locator('.lib-card', { hasText: 'Frieren' })
  await expect(localCard).toBeVisible()
  await expect(remoteCard).toBeVisible()
  await expect(localCard.locator('.lib-mini-switch')).toHaveCount(0)
  await expect(remoteCard.locator('.lib-mini-switch')).toHaveCount(1)
  await maybeShot(page, 'library_comfortable_no_local_autodl.png')

  // 2) Switch to List View via Filter/Display sheet: local row hides Auto-DL switch, remote row shows it
  await page.locator('[data-testid="library-filter-sheet-btn"]').click()
  await page.getByRole('tab').nth(2).click()
  await page.locator('.anikku-mode-chip').nth(2).click()
  await page.keyboard.press('Escape')

  const localRow = page.locator('.lib-list-row', { hasText: 'Orb: On the Movements of the Earth' })
  const remoteRow = page.locator('.lib-list-row', { hasText: 'Frieren' })
  await expect(localRow).toBeVisible()
  await expect(remoteRow).toBeVisible()
  await expect(localRow.locator('.lib-mini-switch')).toHaveCount(0)
  await expect(remoteRow.locator('.lib-mini-switch')).toHaveCount(1)
  await maybeShot(page, 'library_list_no_local_autodl.png')

  // 3) Local AnimeDetailView: Auto-DL button is NOT rendered (and Identify button IS visible)
  await localRow.locator('.lib-list-link').click()
  await expect(page.locator('.anikku-main-title')).toContainText(
    'Orb: On the Movements of the Earth',
  )
  await expect(page.locator('[data-testid="detail-auto-dl-btn"]')).toHaveCount(0)
  await expect(page.locator('[data-testid="detail-identify-local-btn"]')).toBeVisible()
  await expect(page.locator('.anikku-actions-strip > *')).toHaveCount(3)
  await maybeShot(page, 'detail_local_no_autodl.png')

  // 4) Remote AnimeDetailView: Auto-DL button IS rendered
  await page.goto(
    '/app/anime?url=' +
      encodeURIComponent('https://demo.example/anime/frieren/') +
      '&source=demo-source',
  )
  await expect(page.locator('.anikku-main-title')).toContainText('Frieren')
  await expect(page.locator('[data-testid="detail-auto-dl-btn"]')).toBeVisible()
})

test('dismisses Library, Detail, Extensions, and Sources overflow/popup menus on outside click and Escape', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await mockApp(page, { theme: 'light', taskList: [] })

  await page.route('**/api/favorites*', (route) =>
    route.fulfill({
      json: [
        {
          id: 1,
          url: 'local://steins-gate-movie',
          title: 'Steins;Gate The Movie',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
      ],
    }),
  )
  await page.route('**/api/system/local-folders*', (route) =>
    route.fulfill({
      json: {
        success: true,
        editable: true,
        folders: [],
        started: false,
        running: false,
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
          title: 'Steins;Gate The Movie',
          url: 'local://steins-gate-movie',
          imageUrl: '',
          source: 'local',
          episodes: [{ number: 1, title: 'Film', version: 'VOSTFR', isDownloaded: true }],
        },
      },
    }),
  )

  // 1) Library top-right 3-dots menu
  await page.goto('/app/library')
  await page.locator('[data-testid="library-overflow-btn"]').click()
  const libMenu = page.locator('[data-testid="library-overflow-menu"]')
  await expect(libMenu).toBeVisible()
  await maybeShot(page, 'library_overflow_open.png')

  // Clicking anywhere outside the menu (title area) immediately dismisses it
  await page.locator('.anikku-lib-title').click()
  await expect(libMenu).toBeHidden()
  await maybeShot(page, 'library_overflow_closed_outside.png')

  // Escape also dismisses it
  await page.locator('[data-testid="library-overflow-btn"]').click()
  await expect(libMenu).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(libMenu).toBeHidden()

  // 2) AnimeDetailView batch & overflow menus
  await page.goto(
    '/app/anime?url=' + encodeURIComponent('local://steins-gate-movie') + '&source=local',
  )
  await expect(page.locator('.anikku-main-title')).toContainText('Steins;Gate The Movie')

  await page.locator('[data-testid="detail-overflow-btn"]').click()
  const detailOverflowMenu = page.locator('[data-testid="detail-overflow-menu"]')
  await expect(detailOverflowMenu).toBeVisible()
  await maybeShot(page, 'detail_overflow_open.png')

  // Click outside on the hero title -> closes overflow menu
  await page.locator('.anikku-main-title').click()
  await expect(detailOverflowMenu).toBeHidden()

  // Open batch menu, then clicking overflow button closes batch and opens overflow
  await page.locator('[data-testid="detail-batch-btn"]').click()
  const detailBatchMenu = page.locator('[data-testid="detail-batch-menu"]')
  await expect(detailBatchMenu).toBeVisible()
  await page.locator('[data-testid="detail-overflow-btn"]').click()
  await expect(detailBatchMenu).toBeHidden()
  await expect(detailOverflowMenu).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(detailOverflowMenu).toBeHidden()

  // 3) ExtensionsView top-right 3-dots menu -> click outside on heading closes it
  await page.goto('/app/extensions')
  await page.locator('[data-testid="extensions-overflow-btn"]').click()
  const extMenu = page.locator('[data-testid="extensions-overflow-menu"]')
  await expect(extMenu).toBeVisible()
  await page.locator('.page-title').click()
  await expect(extMenu).toBeHidden()

  // 4) SourcesView top-right 3-dots menu -> click outside on heading closes it
  await page.goto('/app/sources')
  await page.locator('[data-testid="sources-overflow-btn"]').click()
  const srcMenu = page.locator('[data-testid="sources-overflow-menu"]')
  await expect(srcMenu).toBeVisible()
  await page.locator('.page-title').click()
  await expect(srcMenu).toBeHidden()
})
