import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

const SHOT_DIR = process.env.ANIMELAB_VISUAL_SHOT_DIR || ''

test('Anikku theme, compact single-line extensions, 18+/lang filters, directory menu, and settings modal', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => {
    localStorage.setItem('animan_palette', 'anikku')
    localStorage.setItem('animan_theme', 'dark')
    localStorage.setItem('animan_lang', 'fr')
  })

  await mockApp(page)
  await page.route('**/api/extensions/list**', async (route) => {
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({
        active_repo: {
          id: 1,
          name: 'Yuzono Anime Repo',
          url: 'https://example.test/index.min.json',
        },
        repositories: [
          {
            id: 1,
            name: 'Yuzono Anime Repo',
            url: 'https://example.test/index.min.json',
            is_active: true,
          },
        ],
        count: 4,
        updates_count: 1,
        extensions: [
          {
            id: 1,
            pkg: 'fr.animesama',
            name: 'Anime-Sama',
            lang: 'fr',
            version: '16.38',
            installed_version: '16.38',
            available_version: '16.40',
            has_update: true,
            is_installed: true,
            is_enabled: true,
            nsfw: false,
            repo_name: '@Yūzōnō',
            base_url: 'https://anime-sama.pw',
          },
          {
            id: 2,
            pkg: 'en.hanime',
            name: 'hanime.tv',
            lang: 'en',
            version: '16.28',
            installed_version: '16.28',
            has_update: false,
            is_installed: true,
            is_enabled: true,
            nsfw: true,
            repo_name: '@Yūzōnō',
            base_url: 'https://hanime.tv',
          },
          {
            id: 3,
            pkg: 'fr.jetanime',
            name: 'JetAnime',
            lang: 'fr',
            version: '16.27',
            has_update: false,
            is_installed: false,
            is_enabled: false,
            nsfw: false,
            repo_name: '@Yūzōnō',
            base_url: 'https://jetanime.co',
          },
          {
            id: 4,
            pkg: 'all.nyaa18',
            name: 'Nyaa Sukebei',
            lang: 'all',
            version: '16.9',
            has_update: false,
            is_installed: false,
            is_enabled: false,
            nsfw: true,
            repo_name: '@Yūzōnō',
            base_url: 'https://sukebei.nyaa.si',
          },
        ],
      }),
    })
  })
  await page.route('**/api/sources/settings/**', async (route) => {
    if (route.request().method() === 'POST') {
      await route.fulfill({
        contentType: 'application/json',
        body: JSON.stringify({ success: true, settings: {} }),
      })
    } else {
      await route.fulfill({
        contentType: 'application/json',
        body: JSON.stringify({
          success: true,
          settings: { preferred_quality: '1080p', preferred_voice: 'vf', default_server: 'voe' },
        }),
      })
    }
  })

  await page.goto('/extensions')
  await expect(page.locator('[data-testid="ext-row-fr.animesama"]')).toBeVisible()
  await expect(page.locator('[data-testid="ext-row-en.hanime"]')).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-palette', 'anikku')

  // Verify section order: Updates -> Installed -> Available
  const sectionHeadings = await page.locator('.anikku-section-header h2').allTextContents()
  expect(sectionHeadings[0]).toContain('Mises à jour disponibles')
  expect(sectionHeadings[1]).toContain('Installées')

  if (SHOT_DIR) {
    await page.screenshot({ path: `${SHOT_DIR}/01_extensions_anikku_dark.png`, fullPage: false })
  }

  // Toggle 18+ filter off -> hanime.tv and Nyaa Sukebei disappear
  await page.getByTestId('extensions-nsfw-toggle').click()
  await expect(page.locator('[data-testid="ext-row-en.hanime"]')).toHaveCount(0)
  await expect(page.locator('[data-testid="ext-row-all.nyaa18"]')).toHaveCount(0)
  await page.getByTestId('extensions-nsfw-toggle').click()
  await expect(page.locator('[data-testid="ext-row-en.hanime"]')).toBeVisible()

  // Open 3-dot overflow menu -> Répertoire d'extensions
  await page.getByTestId('extensions-overflow-btn').click()
  await expect(page.getByTestId('extensions-menu-directory')).toBeVisible()
  await page.getByTestId('extensions-menu-directory').click()
  await expect(page.getByTestId('extension-directory-modal')).toBeVisible()
  if (SHOT_DIR) {
    await page.screenshot({ path: `${SHOT_DIR}/02_extension_directory_modal.png`, fullPage: false })
  }
  await page.getByRole('button', { name: 'Retour' }).click()

  // Open extension settings gear on installed extension
  await page.getByTestId('ext-settings-fr.animesama').click()
  await expect(page.getByTestId('extension-settings-dialog')).toBeVisible()
  if (SHOT_DIR) {
    await page.screenshot({ path: `${SHOT_DIR}/03_extension_settings_dialog.png`, fullPage: false })
  }
  await page.getByRole('button', { name: 'Annuler' }).click()
})

test('AnimeDetail renders Anikku suggestions and related seasons, and Downloads renders ⋮ reorder menu', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => {
    localStorage.setItem('animan_palette', 'anikku')
    localStorage.setItem('animan_theme', 'dark')
    localStorage.setItem('animan_lang', 'fr')
  })

  const reorderCalls = []
  await mockApp(page)
  await page.route('**/api/anime/detail**', async (route) => {
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({
        success: true,
        source: 'aniyomi:123',
        sourceName: 'FRAnime',
        isFavorite: true,
        autoDownload: false,
        downloadedEpisodes: [],
        watchedEpisodes: [],
        totalEpisodes: 2,
        downloadedCount: 0,
        watchedCount: 0,
        anime: {
          title: 'Chitose Is in the Ramune Bottle',
          url: 'https://example.test/chitose',
          imageUrl: '',
          source: 'aniyomi:123',
          synopsis: 'Une histoire au lycée Fuji autour de Saku Chitose.',
          genres: ['Romance', 'Comédie'],
          status: 'En cours',
          episodes: [
            {
              number: 1,
              title: 'Épisode 1',
              playerUrl: 'https://example.test/chitose/1',
              version: 'VOSTFR',
            },
            {
              number: 2,
              title: 'Épisode 2',
              playerUrl: 'https://example.test/chitose/2',
              version: 'VOSTFR',
            },
          ],
          relatedAnime: [
            {
              id: 'r1',
              title: 'Grand Blue Dreaming',
              url: 'https://example.test/gb',
              imageUrl: '',
              source: 'aniyomi:123',
            },
            {
              id: 'r2',
              title: 'Detective Conan',
              url: 'https://example.test/dc',
              imageUrl: '',
              source: 'aniyomi:123',
            },
          ],
          relatedSeasons: [
            {
              id: 's1',
              title: 'Chitose Saison 1',
              url: 'https://example.test/chitose',
              imageUrl: '',
              source: 'aniyomi:123',
              episodeInfo: '24 ép.',
            },
            {
              id: 's2',
              title: 'Chitose OAV',
              url: 'https://example.test/chitose-oav',
              imageUrl: '',
              source: 'aniyomi:123',
              episodeInfo: '2 ép.',
            },
          ],
        },
      }),
    })
  })
  await page.route('**/api/download/move-series-to-top', async (route) => {
    reorderCalls.push(route.request().postDataJSON())
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ success: true, count: 1 }),
    })
  })

  await page.goto('/anime?url=https://example.test/chitose&source=aniyomi:123')
  await expect(page.getByTestId('detail-suggestions-section')).toBeVisible()
  await expect(page.getByTestId('detail-seasons-section')).toBeVisible()
  if (SHOT_DIR) {
    await page.getByTestId('detail-suggestions-section').scrollIntoViewIfNeeded()
    await page.screenshot({
      path: `${SHOT_DIR}/04_anime_detail_suggestions_seasons.png`,
      fullPage: false,
    })
  }

  // Navigate to Downloads and open the ⋮ menu on queued task (id 2 in fixtures)
  await page.goto('/downloads')
  await expect(page.getByTestId('task-overflow-2')).toBeVisible()
  await page.getByTestId('task-overflow-2').click()
  await expect(page.getByTestId('task-overflow-menu-2')).toBeVisible()
  if (SHOT_DIR) {
    await page.screenshot({
      path: `${SHOT_DIR}/05_downloads_queue_overflow_menu.png`,
      fullPage: false,
    })
  }
  await page.getByRole('menuitem', { name: 'Déplacer la série vers le haut' }).click()
  expect(reorderCalls.length).toBe(1)
})
