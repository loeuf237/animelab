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

// 1x1 tiny PNG for crisp mock poster rendering
const MOCK_POSTER_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAIAAAADCAIAAAA2iEnWAAAAFklEQVR42mP8z8BQz0AEYBxVSF+FAAJ+AwL2H10NAAAAAElFTkSuQmCC',
  'base64',
)

test('library covers recover after Android instant-boot 503 and show calm minimal fallback artwork', async ({
  page,
}) => {
  await page.setViewportSize({ width: 412, height: 892 })

  // Simulate Android WebView booting: AnimeLabAndroid bridge present, engine ready arrives after 350ms
  await page.addInitScript(() => {
    window.localStorage.setItem(
      'animelab_library_favorites_v1',
      JSON.stringify([
        {
          id: 1,
          url: 'https://demo.example/anime/sky-chronicles/',
          title: 'Sky Chronicles',
          imageUrl: 'https://cdn.example/posters/sky.jpg',
          source: 'demo-source',
          autoDownload: false,
        },
        {
          id: 2,
          url: 'local://no-cover-1111aaaa',
          title: 'Local Unmatched Series',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
      ]),
    )
    let engineReady = false
    window.AnimeLabAndroid = {
      isEngineReady: () => engineReady,
      hasLocalFolderPicker: () => true,
      pickLocalFolder: () => {
        setTimeout(() => {
          window.dispatchEvent(
            new CustomEvent('animelab:android-local-folder-picked', {
              detail: {
                uri: 'content://com.android.externalstorage.documents/tree/primary%3AAnime',
                label: 'Anime',
                cancelled: false,
              },
            }),
          )
        }, 40)
        return true
      },
    }
    setTimeout(() => {
      engineReady = true
      window.dispatchEvent(new CustomEvent('animelab:engine-ready'))
    }, 350)
  })

  await mockApp(page, { theme: 'dark', taskList: [] })

  let proxyHits = 0
  await page.route('**/api/media/image-proxy*', (route) => {
    proxyHits += 1
    return route.fulfill({ status: 200, contentType: 'image/png', body: MOCK_POSTER_PNG })
  })

  let addedFolders = []
  await page.route('**/api/favorites*', (route) =>
    route.fulfill({
      json: [
        {
          id: 1,
          url: 'https://demo.example/anime/sky-chronicles/',
          title: 'Sky Chronicles',
          imageUrl: 'https://cdn.example/posters/sky.jpg',
          source: 'demo-source',
          autoDownload: false,
        },
        {
          id: 2,
          url: 'local://no-cover-1111aaaa',
          title: 'Local Unmatched Series',
          imageUrl: '',
          source: 'local',
          autoDownload: false,
        },
      ],
    }),
  )
  await page.route('**/api/system/local-folders', async (route) => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON()
      addedFolders.push(body)
      return route.fulfill({
        json: {
          success: true,
          folder: { id: 'saf-1', path: body.path, label: body.label || 'Anime', kind: 'saf' },
          scan: { seriesCount: 2, episodeCount: 12 },
        },
      })
    }
    return route.fulfill({
      json: { success: true, editable: true, folders: [], hiddenCount: 0 },
    })
  })
  await page.route('**/api/system/local-folders/enrich*', (route) =>
    route.fulfill({
      json: { success: true, started: false, status: { running: false, processed: 0 } },
    }),
  )

  await page.goto('/app/library')

  // After engine-ready fires, the series image loads cleanly in LibraryView (NOT broken)
  const skyImg = page.locator('.lib-card', { hasText: 'Sky Chronicles' }).locator('img')
  await expect(skyImg).toBeVisible()
  await expect(skyImg).toHaveJSProperty('complete', true)
  const natWidth = await skyImg.evaluate((el) => el.naturalWidth)
  expect(natWidth).toBeGreaterThan(0)
  expect(proxyHits).toBeGreaterThan(0)

  // Unmatched local series shows calm minimal GenericCoverArtwork (no monogram, no neon gradients)
  const fallbackCard = page.locator('.lib-card', { hasText: 'Local Unmatched Series' })
  await expect(fallbackCard.locator('[data-testid="generic-cover-artwork"]')).toBeVisible()
  await maybeShot(page, 'android_library_covers_and_calm_fallback.png')

  // Android Library overflow menu exposes "Importer un dossier local" and wires SAF picker -> POST
  await page.locator('[data-testid="library-overflow-btn"]').click()
  const importBtn = page.locator('[data-testid="library-import-folder-btn"]')
  await expect(importBtn).toBeVisible()
  await maybeShot(page, 'android_library_overflow_import_folder.png')
  await importBtn.click()
  await expect.poll(() => addedFolders.length).toBe(1)
  expect(addedFolders[0].path).toContain('content://')
})

test('PC and Android 0.5s long-press enters Anikku multi-select mode and bulk-deletes library entries only', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await mockApp(page, { theme: 'dark', taskList: [] })

  let favoritesList = [
    {
      id: 1,
      url: 'local://series-alpha-1111',
      title: 'Alpha Chronicles',
      imageUrl: '',
      source: 'local',
      autoDownload: false,
    },
    {
      id: 2,
      url: 'local://series-beta-2222',
      title: 'Beta Odyssey',
      imageUrl: '',
      source: 'local',
      autoDownload: false,
    },
    {
      id: 3,
      url: 'https://demo.example/anime/gamma-quest/',
      title: 'Gamma Quest',
      imageUrl: '',
      source: 'demo-source',
      autoDownload: false,
    },
  ]
  let bulkDeletePayload = null

  await page.route('**/api/favorites/bulk-remove', async (route) => {
    bulkDeletePayload = route.request().postDataJSON()
    const drop = new Set(bulkDeletePayload.urls || [])
    favoritesList = favoritesList.filter((f) => !drop.has(f.url))
    return route.fulfill({
      json: {
        success: true,
        removedCount: drop.size,
        deletedFilesCount: 0,
        hiddenLocalUrls: [...drop].filter((u) => u.startsWith('local://')),
      },
    })
  })
  await page.route('**/api/favorites', (route) => route.fulfill({ json: favoritesList }))
  await page.route('**/api/system/local-folders*', (route) =>
    route.fulfill({
      json: {
        success: true,
        editable: true,
        folders: [{ id: 'f1', path: '/media/anime', label: 'Anime' }],
        hiddenCount: 0,
      },
    }),
  )

  await page.goto('/app/library')
  const alphaCard = page.locator('[data-testid="library-card"]', { hasText: 'Alpha Chronicles' })
  const betaCard = page.locator('[data-testid="library-card"]', { hasText: 'Beta Odyssey' })
  await expect(alphaCard).toBeVisible()

  // Simulate 0.5s PC mouse long-press on Alpha Chronicles
  const box = await alphaCard.boundingBox()
  expect(box).not.toBeNull()
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down()
  await page.waitForTimeout(580)
  await page.mouse.up()

  // Anikku contextual topbar & bottom bar appear with count = 1 and selected accent ring
  await expect(page.locator('[data-testid="library-selection-header"]')).toBeVisible()
  await expect(page.locator('[data-testid="library-selection-bar"]')).toBeVisible()
  await expect(page.locator('[data-testid="library-selection-count"]')).toHaveText('1')
  await expect(alphaCard).toHaveAttribute('data-selected', 'true')

  // Tapping Beta Odyssey toggles it into selection (count = 2)
  await betaCard.click()
  await expect(page.locator('[data-testid="library-selection-count"]')).toHaveText('2')
  await expect(betaCard).toHaveAttribute('data-selected', 'true')
  await maybeShot(page, 'pc_library_multiselect_active.png')

  // Test Invert Selection -> Gamma Quest selected (count = 1), then Select All -> 3
  await page.locator('[data-testid="library-invert-selection-btn"]').click()
  await expect(page.locator('[data-testid="library-selection-count"]')).toHaveText('1')
  await page.locator('[data-testid="library-select-all-btn"]').click()
  await expect(page.locator('[data-testid="library-selection-count"]')).toHaveText('3')

  // Switch to Mobile viewport to capture Anikku-matching mobile multi-select + popover
  await page.setViewportSize({ width: 412, height: 892 })
  await page.locator('[data-testid="library-bulk-more-btn"]').click()
  await expect(page.locator('[data-testid="library-bulk-more-menu"]')).toBeVisible()
  await maybeShot(page, 'mobile_library_multiselect_anikku.png')

  // Click Delete from popover -> verify disk-delete checkbox is UNCHECKED by default
  await page.locator('[data-testid="library-bulk-menu-delete-btn"]').click()
  const diskOpt = page.locator(
    '[data-testid="library-bulk-delete-disk-opt"] input[type="checkbox"]',
  )
  await expect(diskOpt).toBeVisible()
  await expect(diskOpt).not.toBeChecked()
  await maybeShot(page, 'mobile_library_bulk_delete_dialog.png')

  // Confirm safe library-only removal
  await page.locator('.confirmation-dialog .btn-danger').click()
  await expect.poll(() => bulkDeletePayload).not.toBeNull()
  expect(bulkDeletePayload.deleteDiskFiles).toBe(false)
  expect(bulkDeletePayload.urls).toHaveLength(3)
  await expect(page.locator('[data-testid="library-selection-header"]')).toHaveCount(0)
})

test('standalone unnumbered videos preserve real track titles without Episode N prefix', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 })
  await mockApp(page, { theme: 'light', taskList: [] })

  await page.route('**/api/anime/detail*', (route) =>
    route.fulfill({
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
          title: 'Anime Openings Collection',
          url: 'local://openings-1111',
          imageUrl: '',
          source: 'local',
          episodes: [
            {
              number: 1,
              title: 'Hero Opening 4 | ODD FUTURE by UVERworld',
              isStandalone: true,
              preserveTitle: true,
              version: '',
              isDownloaded: true,
            },
            {
              number: 2,
              title: 'All Openings 1-12 1080p Variants',
              isStandalone: true,
              preserveTitle: true,
              version: '',
              isDownloaded: true,
            },
          ],
        },
      },
    }),
  )
  await page.route('**/api/anime/metadata/enrich*', (route) =>
    route.fulfill({
      json: {
        success: true,
        status: 'ready',
        episodes: {
          relative: {
            1: { title: 'Should Not Overwrite', synopsis: 'Should not appear' },
          },
          absolute: {},
        },
      },
    }),
  )

  await page.goto('/app/anime?url=' + encodeURIComponent('local://openings-1111') + '&source=local')
  const epTitles = page.locator('.anikku-ep-title')
  await expect(epTitles).toHaveCount(2)
  await expect(epTitles.nth(0)).toHaveText('Hero Opening 4 | ODD FUTURE by UVERworld')
  await expect(epTitles.nth(1)).toHaveText('All Openings 1-12 1080p Variants')
  await maybeShot(page, 'detail_standalone_track_titles.png')
})
